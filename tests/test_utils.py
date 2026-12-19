import os
import pytest
from src.utils import open_target

def test_open_target_empty():
    assert open_target("") is False
    assert open_target(None) is False

def test_open_target_path_resolution(monkeypatch):
    opened_urls = []
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda url: opened_urls.append(url) or True)

    # Relative map target
    success = open_target("/map/index.html")
    assert success is True
    assert len(opened_urls) == 1
    assert "file:///" in opened_urls[0]
    assert opened_urls[0].endswith("assets/map/index.html")

def test_open_target_external_url(monkeypatch):
    opened_urls = []
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda url: opened_urls.append(url) or True)

    url = "https://example.com/audio.mp3"
    success = open_target(url)
    assert success is True
    assert len(opened_urls) == 1
    assert opened_urls[0] == url


def test_storage_helpers_and_web_desktop_guard(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from src.utils import (
        get_app_data_dir,
        resolve_writable_db_path,
        is_native_desktop,
        load_image_src,
    )

    # При заданном FLET_APP_STORAGE_DATA БД копируется в доступную папку данных (сценарий Android APK)
    storage_dir = tmp_path / "android_data"
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(storage_dir))
    assert get_app_data_dir() == str(storage_dir)

    resolved_db = resolve_writable_db_path()
    assert resolved_db == str(storage_dir / "redbook.db")
    assert os.path.exists(resolved_db)

    # Проверка защиты от серверного tkinter в Web и на Android
    assert is_native_desktop(None) is False
    assert is_native_desktop(SimpleNamespace(web=True, platform="windows")) is False
    assert is_native_desktop(SimpleNamespace(web=False, platform="android")) is False
    assert is_native_desktop(SimpleNamespace(web=False, platform="windows")) is True

    # Проверка чтения локального изображения в bytes вне папки assets/
    sample_img = tmp_path / "obs.jpg"
    sample_img.write_bytes(b"\xff\xd8\xff\xe0testjpeg")
    assert isinstance(load_image_src(str(sample_img)), bytes)
    assert load_image_src("/images/species/bison-bonasus.jpg") == "/images/species/bison-bonasus.jpg"


def test_diary_view_coords_photo_and_csv(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from PIL import Image
    from src.database.db import DatabaseManager
    from src.ui.views import diary_view as diary_mod
    from src.ui.views.diary_view import DiaryView

    # Полная изоляция от рабочей redbook.db и папки observation_photos
    storage_dir = tmp_path / "diary_storage"
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(storage_dir))
    isolated_db = DatabaseManager(db_path=str(tmp_path / "isolated_diary.db"))
    monkeypatch.setattr(diary_mod, "db_manager", isolated_db)

    view = DiaryView(get_language=lambda: "ru", initial_width=390)
    # Проверка валидации некорректных координат
    view.lat_text = "не_число"
    view.lng_text = "27.5"
    assert view._parse_and_validate_coords("ru") is None
    assert view.form_feedback[0] == "error"

    # Проверка координат внутри Беларуси
    view.lat_text = "52.5724"
    view.lng_text = "23.8016"
    parsed = view._parse_and_validate_coords("ru")
    assert parsed is not None
    lat, lng, warn = parsed
    assert warn is None
    assert abs(lat - 52.5724) < 1e-4

    # Прикрепление фото через Android FilePicker (приоритет локального path) + очистка при замене черновика
    src_photo_1 = tmp_path / "draft_1.png"
    src_photo_2 = tmp_path / "draft_2.png"
    Image.new("RGB", (300, 200), color=(40, 90, 50)).save(src_photo_1)
    Image.new("RGB", (320, 220), color=(60, 110, 70)).save(src_photo_2)

    view._handle_picked_photo(SimpleNamespace(path=str(src_photo_1), bytes=None, name="draft_1.png"))
    first_saved = view.attached_photo_path
    assert first_saved and os.path.exists(first_saved)

    # Замена чернового фото до сохранения должна удалить старый временный файл
    view._handle_picked_photo(SimpleNamespace(path=str(src_photo_2), bytes=None, name="draft_2.png"))
    saved_photo_path = view.attached_photo_path
    assert saved_photo_path and os.path.exists(saved_photo_path)
    if saved_photo_path != first_saved:
        assert not os.path.exists(first_saved)

    # Ошибочные байты (например, битый файл) должны выставить понятный баннер ошибки, не роняя UI
    view._handle_picked_photo(SimpleNamespace(path=None, bytes=b"not-an-image", name="bad.heic"))
    assert view.form_feedback is not None and view.form_feedback[0] == "error"

    # Повторно прикрепляем валидное фото и проверяем автосопоставление species_id без клика по подсказке
    view._store_observation_photo_from_path(str(src_photo_2))
    saved_photo_path = view.attached_photo_path
    view.species_field.value = "Европейский зубр"
    view.selected_species_id = None
    view.name_field.value = "Лесничий Пётр"
    view.notes_field.value = "=1+1; Стадо из 7 особей (-5C)"
    view._save_observation(None)

    obs_list = isolated_db.get_observations()
    created = next((o for o in obs_list if o["user_name"] == "Лесничий Пётр"), None)
    assert created is not None
    assert created["species_id"] == "bison-bonasus"
    assert abs(created["latitude"] - 52.5724) < 1e-4
    assert created["photo_path"] == saved_photo_path

    csv_bytes, count = view.build_csv_bytes()
    assert count == 1
    csv_text = csv_bytes.decode("utf-8-sig")
    assert "Лесничий Пётр" in csv_text
    # Формульная строка экранирована апострофом, а координаты остались чистыми числами
    assert "'=1+1" in csv_text
    assert "52.5724;23.8016" in csv_text

    view._delete_observation(created["id"], created["photo_path"])
    assert not os.path.exists(saved_photo_path)


def test_all_views_render_and_preserve_state():
    """Проверяет создание всех 7 экранов в Light/Dark и RU/BE, а также сохранение фильтров/стейта."""
    from src.ui.views.catalog_view import CatalogView
    from src.ui.views.map_view import MapView
    from src.ui.views.ai_scanner_view import AIScannerView
    from src.ui.views.quiz_view import QuizView
    from src.ui.views.calendar_view import CalendarView
    from src.ui.views.diary_view import DiaryView
    from src.ui.views.species_detail_view import SpeciesDetailView

    for lang in ("ru", "be"):
        for dark in (False, True):
            cat = CatalogView(on_select_species=lambda _: None, get_language=lambda l=lang: l, is_dark_mode=lambda d=dark: d)
            mp = MapView(on_select_species=lambda _: None, get_language=lambda l=lang: l, is_dark_mode=lambda d=dark: d)
            scn = AIScannerView(on_select_species=lambda _: None, get_language=lambda l=lang: l, is_dark_mode=lambda d=dark: d)
            qz = QuizView(get_language=lambda l=lang: l, on_select_species=lambda _: None, is_dark_mode=lambda d=dark: d)
            cal = CalendarView(on_select_species=lambda _: None, get_language=lambda l=lang: l, is_dark_mode=lambda d=dark: d)
            dry = DiaryView(get_language=lambda l=lang: l, is_dark_mode=lambda d=dark: d)
            det = SpeciesDetailView(
                species_id="bison-bonasus",
                on_back=lambda: None,
                get_language=lambda l=lang: l,
                is_dark_mode=lambda d=dark: d,
                back_label_ru="Назад к викторине",
                back_label_be="Назад да віктарыны",
            )
            for v in (cat, mp, scn, qz, cal, dry, det):
                assert v.content is not None

    # Проверка сохранения фильтров Каталога при перерисовке темы/языка
    is_dark_state = [False]
    lang_state = ["ru"]
    cat_view = CatalogView(
        on_select_species=lambda _: None,
        get_language=lambda: lang_state[0],
        is_dark_mode=lambda: is_dark_state[0],
    )
    cat_view.selected_category = "I"
    cat_view.selected_region = "Брестская"
    cat_view.search_query = "зубр"
    is_dark_state[0] = True
    lang_state[0] = "be"
    cat_view._build_ui()
    assert cat_view.selected_category == "I"
    assert cat_view.selected_region == "Брестская"
    assert cat_view.search_query == "зубр"


def test_v21_design_system_compliance_in_views():
    """Проверяет отсутствие устаревших Material-классов и эмодзи во всех 6 экранах UI и run.py."""
    import pathlib
    import re

    forbidden_tokens = [
        "ft.Card(",
        "SURFACE_CONTAINER_",
        "AMBER_100",
        "AMBER_900",
        "GREEN_950",
        "RED_600",
        "AppColors.",
        "\u2194",
    ]
    emoji_re = re.compile(r"[\U0001F300-\U0001FAFF]")

    view_files = list(pathlib.Path("src/ui/views").glob("*.py")) + [
        pathlib.Path("src/main.py"),
        pathlib.Path("src/ui/base_view.py"),
        pathlib.Path("run.py"),
    ]
    for path in view_files:
        text = path.read_text(encoding="utf-8")
        for tok in forbidden_tokens:
            assert tok not in text, f"Forbidden token {tok!r} found in {path}"
        assert not emoji_re.search(text), f"Emoji found in {path}"


def test_map_view_exact_radius_without_multiplier():
    """Проверяет честный геодезический радиус в MapView без скрытого множителя * 2.5."""
    from src.ui.views.map_view import MapView, haversine_km
    import json

    mp = MapView(on_select_species=lambda _: None, get_language=lambda: "ru")
    assert mp.selected_radius_km == 25
    mp._change_radius(10)
    assert mp.selected_radius_km == 10

    center_lat, center_lon = mp.selected_location["coords"]
    from src.database.db import db_manager
    for sp in db_manager.get_species():
        coords = json.loads(sp["coordinates_json"] or "[]")
        if not coords:
            continue
        min_d = min(haversine_km(center_lat, center_lon, c[0], c[1]) for c in coords)
        assert min_d >= 0.0
    src_text = open("src/ui/views/map_view.py", encoding="utf-8").read()
    assert "* 2.5" not in src_text


def test_catalog_filter_block_responsive_and_state():
    """Проверяет рендер и сохранение логики фильтров CatalogView на 1920/1280/768/390 в Light/Dark и RU/BE."""
    from src.ui.views.catalog_view import CatalogView

    is_dark = [False]
    lang = ["ru"]
    cat = CatalogView(
        on_select_species=lambda _: None,
        get_language=lambda: lang[0],
        is_dark_mode=lambda: is_dark[0],
    )
    assert "515" in cat.count_text.value

    for width, expected_tier in [(1920, "desktop"), (1280, "desktop"), (768, "tablet"), (390, "mobile_xs")]:
        cat.on_viewport_resize(width)
        assert cat._get_tier() == expected_tier

    cat._select_kingdom("animals")
    cat._select_category("I")
    cat._select_taxon_value("mammals")
    cat._toggle_filters_panel(None)
    assert cat.selected_kingdom == "animals"
    assert cat.selected_category == "I"
    assert cat.selected_taxon == "mammals"
    assert cat.reset_all_btn.visible is True

    is_dark[0] = True
    lang[0] = "be"
    cat.on_viewport_resize(1280)
    cat._build_ui()
    assert "Знойдзена" in cat.count_text.value

    cat._reset_all_filters(None)
    assert cat.selected_kingdom is None
    assert cat.selected_category is None
    assert cat.selected_taxon is None
    assert cat.reset_all_btn.visible is False


def test_ai_scanner_has_no_chat_tab():
    from src.ui.views.ai_scanner_view import AIScannerView

    view = AIScannerView(on_select_species=lambda _: None, get_language=lambda: "ru")
    assert view.content is not None
    assert not hasattr(view, "chat_messages")
    src_text = open("src/ui/views/ai_scanner_view.py", encoding="utf-8").read()
    assert "_build_chat_tab" not in src_text


def test_calendar_view_interactions():
    import datetime
    from src.ui.views.calendar_view import CalendarView
    from src.services import phenology_service as ps

    is_dark = [False]
    lang = ["ru"]
    cal = CalendarView(
        on_select_species=lambda _: None,
        get_language=lambda: lang[0],
        is_dark_mode=lambda: is_dark[0],
        today=datetime.date(2026, 12, 11),
    )
    assert cal.selected_month == 12

    cal._select_month(5)
    assert cal.selected_month == 5
    cal._go_today()
    assert cal.selected_month == 12

    cal._shift_month(1)
    assert cal.selected_month == 1
    cal._shift_month(-1)
    assert cal.selected_month == 12

    cal._select_month(5)
    cal._select_kingdom("plants")
    all_sp = cal._get_all_species("ru")
    plant_list = ps.filter_species(all_sp, month=5, kingdom="plants", lang="ru")
    assert len(plant_list) > 0
    assert all(sp["kingdom"] == "plants" for sp in plant_list)

    cal._select_kingdom(None)
    month_ids = {sp["id"] for sp in ps.filter_species(all_sp, month=5, lang="ru")}
    ev = ps.EVENTS[5][0]
    cal._apply_event(ev["id"])
    ev_ids = {sp["id"] for sp in ps.filter_species(all_sp, month=5, event=ev, lang="ru")}
    assert ev_ids.issubset(month_ids)

    for l in ("ru", "be"):
        for d in (False, True):
            lang[0] = l
            is_dark[0] = d
            cal._build_ui()
            assert cal.content is not None

    cal.on_viewport_resize(390)
    assert cal._get_tier() == "mobile"
    cal.on_viewport_resize(1920)
    assert cal._get_tier() == "desktop"


def test_scroll_position_preserved_across_views():
    """Проверяет сохранение и восстановление позиции прокрутки на всех 6 вкладках."""
    import asyncio
    from types import SimpleNamespace
    from src.ui.views.catalog_view import CatalogView
    from src.ui.views.map_view import MapView
    from src.ui.views.ai_scanner_view import AIScannerView
    from src.ui.views.quiz_view import QuizView
    from src.ui.views.calendar_view import CalendarView
    from src.ui.views.diary_view import DiaryView

    views = [
        CatalogView(on_select_species=lambda _: None, get_language=lambda: "ru"),
        MapView(on_select_species=lambda _: None, get_language=lambda: "ru"),
        AIScannerView(on_select_species=lambda _: None, get_language=lambda: "ru"),
        QuizView(get_language=lambda: "ru", on_select_species=lambda _: None),
        CalendarView(on_select_species=lambda _: None, get_language=lambda: "ru"),
        DiaryView(get_language=lambda: "ru"),
    ]

    for view in views:
        assert view._tracked_scroll_view is not None
        assert view._tracked_scroll_view.build_controls_on_demand is False
        assert view._tracked_scroll_view.on_scroll is not None

        view._on_view_scroll(SimpleNamespace(pixels=742.5))
        assert view._scroll_offset == 742.5

        # Защита от перезаписи при восстановлении
        view._restoring_scroll = True
        view._on_view_scroll(SimpleNamespace(pixels=0.0))
        assert view._scroll_offset == 742.5
        view._restoring_scroll = False

        # Перерисовка (например, смена темы/языка) не сбрасывает сохранённую позицию
        view._build_ui()
        assert view._scroll_offset == 742.5

        # Проверка асинхронного восстановления позиции через _restore_scroll_async
        recorded = []

        async def _fake_scroll_to(*, offset=None, **kwargs):
            recorded.append(offset)

        view._tracked_scroll_view.scroll_to = _fake_scroll_to
        asyncio.run(view._restore_scroll_async(view._tracked_scroll_view, view._scroll_offset))
        assert recorded == [742.5]
        assert view._restoring_scroll is False


def test_interactive_map_has_topo_and_labels():
    """Проверяет исправление перекрытия тайлов и наличие подписей областей, городов, рек и ООПТ на ГИС-карте."""
    html = open("assets/map/index.html", encoding="utf-8").read()
    assert "opentopomap.org" in html
    assert "World_Topo_Map" in html
    assert "OBLAST_INFO" in html
    assert "BELARUS_CITIES" in html
    assert "BELARUS_RIVERS" in html
    assert "BELARUS_LAKES" in html
    assert "oblastLabelsOverlay" in html
    assert "citiesOverlay" in html
    assert "waterOverlay" in html
    assert "ooptLabelsLayer" in html
    # Онлайн-тайлы не должны перекрываться сплошной непрозрачной заливкой
    assert "isOffline ? 0.92 : (isSat ? 0.03 : 0.05)" in html
    # Все 6 областей используют корректные ключи поиска видов (Гродненская -> 'Гродн')
    for k in ("Брест", "Витебск", "Гомель", "Гродн", "Минск", "Могил"):
        assert f"key: '{k}'" in html
    assert "offlineNoticeBanner" in html
    assert "enterOfflineMode" in html


def test_map_view_offline_detection(monkeypatch):
    """Проверяет предупреждение при отсутствии интернета на экране Карта РБ и передачу ?offline=1."""
    from src.ui.views import map_view as mv_mod

    opened = []
    monkeypatch.setattr(mv_mod, "open_target", lambda target, page=None: opened.append(target))

    online_state = [False]
    lang_state = ["ru"]
    mp = mv_mod.MapView(
        on_select_species=lambda _: None,
        get_language=lambda: lang_state[0],
        check_online_fn=lambda: online_state[0],
    )
    assert mp.is_offline is None
    mp._on_open_gis_map()
    assert mp.is_offline is True
    assert len(opened) == 1 and "offline=1" in opened[0]

    # Переключение на BE и возврат интернета
    lang_state[0] = "be"
    online_state[0] = True
    mp._on_open_gis_map()
    assert mp.is_offline is False
    assert "offline=1" not in opened[1]


def test_local_asset_server_serves_map():
    import urllib.request
    from src.services.local_asset_server import local_asset_server

    port = local_asset_server.ensure_started()
    assert isinstance(port, int) and port > 0
    url = local_asset_server.asset_url("/map/index.html")
    with urllib.request.urlopen(url, timeout=3) as resp:
        assert resp.status == 200
        body = resp.read().decode("utf-8", errors="ignore")
    assert "leaflet.js" in body


def test_map_view_uses_open_map_callback():
    from src.ui.views.map_view import MapView

    calls = []
    mp = MapView(
        on_select_species=lambda _: None,
        get_language=lambda: "ru",
        check_online_fn=lambda: True,
        on_open_map=calls.append,
    )
    mp._on_open_gis_map()
    assert len(calls) == 1
    assert calls[0].startswith("/map/index.html")


def test_db_migration_preserves_user_data(tmp_path):
    from contextlib import closing
    import shutil
    import sqlite3
    from src.utils import resolve_writable_db_path

    bundled = tmp_path / "bundle_redbook.db"
    shutil.copy2("redbook.db", bundled)
    target_dir = tmp_path / "app_data"

    writable = resolve_writable_db_path(str(bundled), str(target_dir))
    assert os.path.exists(writable)
    marker_file = target_dir / "redbook.db.bundle_version"
    assert marker_file.exists()
    old_marker = marker_file.read_text(encoding="utf-8")

    # Добавляем пользовательские данные в рабочую БД
    with closing(sqlite3.connect(writable)) as conn:
        conn.execute(
            "INSERT INTO observations (species_id, species_guess, user_name, notes, latitude, longitude, date_created) "
            "VALUES ('bison-bonasus', 'Зубр', 'Тестер', 'Заметка', 52.5, 23.8, '2026-12-12')"
        )
        conn.execute("INSERT OR IGNORE INTO bookmarks (species_id) VALUES ('bison-bonasus')")
        conn.commit()

    # Имитируем обновление эталонной БД в новом APK
    with closing(sqlite3.connect(bundled)) as conn:
        conn.execute(
            "INSERT INTO quizzes (id, quiz_type, question_ru, question_be, options_ru, options_be, correct_index, explanation_ru, explanation_be) "
            "VALUES (99999, 'animals', 'Q', 'Q', '[\"a\",\"b\"]', '[\"a\",\"b\"]', 0, 'E', 'E')"
        )
        conn.commit()

    writable2 = resolve_writable_db_path(str(bundled), str(target_dir))
    assert writable2 == writable
    new_marker = marker_file.read_text(encoding="utf-8")
    assert new_marker != old_marker

    with closing(sqlite3.connect(writable2)) as conn:
        obs_cnt = conn.execute("SELECT COUNT(*) FROM observations WHERE user_name = 'Тестер'").fetchone()[0]
        bm_cnt = conn.execute("SELECT COUNT(*) FROM bookmarks WHERE species_id = 'bison-bonasus'").fetchone()[0]
        q_cnt = conn.execute("SELECT COUNT(*) FROM quizzes WHERE id = 99999").fetchone()[0]
    assert obs_cnt == 1
    assert bm_cnt == 1
    assert q_cnt == 1


def test_android_build_config():
    import tomllib
    from PIL import Image

    with open("pyproject.toml", "rb") as f:
        cfg = tomllib.load(f)

    deps = cfg["project"]["dependencies"]
    assert any(d.startswith("flet-webview") for d in deps)
    assert any(d.startswith("onnxruntime") for d in deps)

    arch = cfg["tool"]["flet"]["android"]["target_arch"]
    assert "armeabi-v7a" not in arch
    assert "arm64-v8a" in arch and "x86_64" in arch
    assert cfg["tool"]["flet"]["android"]["manifest_application"]["usesCleartextTraffic"] == "true"

    assert os.path.exists("main.py")
    assert os.path.exists("assets/icon.png")
    assert os.path.exists("assets/icon.ico")
    with Image.open("assets/icon.png") as im:
        assert im.size == (1024, 1024)


def test_frozen_exe_paths_use_persistent_storage(monkeypatch, tmp_path):
    """В режиме frozen EXE ресурсы читаются из _MEIPASS, а БД/наблюдения сохраняются в LOCALAPPDATA."""
    import shutil
    import sys
    from src.utils import get_app_data_dir, get_assets_dir, get_project_root, resolve_writable_db_path

    meipass_dir = tmp_path / "mei_bundle"
    (meipass_dir / "assets").mkdir(parents=True)
    shutil.copy2("redbook.db", meipass_dir / "redbook.db")
    local_app_data = tmp_path / "local_app_data"
    local_app_data.mkdir()

    monkeypatch.delenv("FLET_APP_STORAGE_DATA", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass_dir), raising=False)

    assert get_project_root() == str(meipass_dir)
    assert get_assets_dir() == str(meipass_dir / "assets")
    assert get_app_data_dir() == str(local_app_data / "RedBookBelarus")

    writable = resolve_writable_db_path()
    assert writable == str(local_app_data / "RedBookBelarus" / "redbook.db")
    assert os.path.exists(writable)











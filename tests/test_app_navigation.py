from types import SimpleNamespace
import flet as ft

from src.main import RedBookApp
from src.ui.views.map_webview_view import EmbeddedMapView


class _FakeRootView:
    def __init__(self):
        self.can_pop = True
        self.on_confirm_pop = None
        self.confirmed_pops = []

    def confirm_pop(self, should_pop: bool):
        self.confirmed_pops.append(should_pop)


class _FakePage:
    def __init__(self, width: float = 390.0, platform=ft.PagePlatform.ANDROID):
        self.width = width
        self.web = False
        self.platform = platform
        self.title = ""
        self.theme_mode = ft.ThemeMode.LIGHT
        self.padding = 0
        self.spacing = 0
        self.bgcolor = None
        self.fonts = {}
        self.theme = None
        self.dark_theme = None
        self.navigation_bar = None
        self.on_keyboard_event = None
        self.on_resize = None
        self.services = []
        self.controls = []
        self.views = [_FakeRootView()]

    def add(self, *controls):
        self.controls.extend(controls)

    def update(self):
        pass


def test_mobile_lazy_tabs_receive_initial_width():
    """Новые лениво открытые вкладки на смартфоне (390px) сразу строятся в мобильном брейкпоинте."""
    page = _FakePage(width=390.0)
    app = RedBookApp(page)

    cat_view = app._tab_views[0]
    assert cat_view._get_tier() == "mobile_xs"
    assert app._narrow_title is True

    app._select_nav_index(4)
    cal_view = app._tab_views[4]
    assert cal_view._get_tier() == "mobile"


def test_embedded_map_persists_across_theme_and_language():
    """На Android переключение темы и языка внутри встроенной ГИС-карты не выбрасывает пользователя с карты."""
    page = _FakePage(width=390.0, platform=ft.PagePlatform.ANDROID)
    app = RedBookApp(page)

    app._select_nav_index(1)
    app._open_map("/map/index.html?theme=light&lang=ru")
    assert isinstance(app.current_view_instance, EmbeddedMapView)
    assert "embedded=1" in app.current_view_instance.url
    assert "theme=light" in app.current_view_instance.url
    assert "lang=ru" in app.current_view_instance.url

    app._set_language("be")
    assert isinstance(app.current_view_instance, EmbeddedMapView)
    assert "lang=be" in app.current_view_instance.url

    app._toggle_theme(None)
    assert isinstance(app.current_view_instance, EmbeddedMapView)
    assert "theme=dark" in app.current_view_instance.url


def test_hierarchical_android_back_navigation():
    """Иерархия кнопки 'Назад' на Android: Карта -> Паспорт вида -> Активный тест -> Каталог -> Выход."""
    page = _FakePage(width=390.0, platform=ft.PagePlatform.ANDROID)
    app = RedBookApp(page)

    # Переходим в Викторины и запускаем тему
    app._select_nav_index(3)
    quiz_view = app._tab_views[3]
    quiz_view._start_category("animals")
    assert quiz_view.view_state == "question"

    # Открываем паспорт вида поверх викторины, затем встроенную ГИС-карту
    app._select_species("bison-bonasus")
    assert app.active_species_id == "bison-bonasus"
    app._open_map("/map/index.html?species=bison-bonasus")
    assert app._embedded_map_path is not None

    # 1-й Back: закрывает встроенную карту -> остаёмся в Викторинах (или возвращаемся из карты)
    assert app.handle_back_action() is True
    assert app._embedded_map_path is None

    # Открываем паспорт вида и проверяем возврат из него
    app._select_species("bison-bonasus")
    assert app.handle_back_action() is True
    assert app.active_species_id is None
    assert app.current_nav_index == 3
    assert quiz_view.view_state == "question"

    # Следующий Back: возвращает из активного вопроса к списку тестов
    assert app.handle_back_action() is True
    assert quiz_view.view_state == "categories"
    assert app.current_nav_index == 3

    # Следующий Back: возвращает с вкладки Викторины на главный Каталог (вкладка 0)
    assert app.handle_back_action() is True
    assert app.current_nav_index == 0

    # На главном экране Каталога без оверлеев Back разрешает системный выход (False)
    assert app.handle_back_action() is False


def test_bookmark_sync_between_detail_and_catalog(monkeypatch, tmp_path):
    """Снятие/добавление закладки в SpeciesDetailView мгновенно обновляет фильтр 'Избранное' в CatalogView."""
    from src.database.db import DatabaseManager
    from src.ui.views import catalog_view as cat_mod
    from src.ui.views import species_detail_view as det_mod

    isolated_db = DatabaseManager(db_path=str(tmp_path / "bm_sync.db"))
    monkeypatch.setattr(cat_mod, "db_manager", isolated_db)
    monkeypatch.setattr(det_mod, "db_manager", isolated_db)

    page = _FakePage(width=1280.0, platform=ft.PagePlatform.WINDOWS)
    app = RedBookApp(page)
    cat_view = app._tab_views[0]

    # Включаем фильтр 'Избранное' — изначально 0 видов
    cat_view._toggle_bookmarks_filter(SimpleNamespace())
    assert cat_view.bookmarks_only is True
    assert "Найдено 0" in cat_view.count_text.value

    # Открываем паспорт зубра и нажимаем закладку
    app._select_species("bison-bonasus")
    det_view = app._active_detail_view
    assert det_view is not None
    det_view._toggle_bookmark(None)

    # Закэшированный CatalogView уже синхронизирован!
    assert "Найдено 1" in cat_view.count_text.value


def test_windows_desktop_uses_embedded_map_without_browser(monkeypatch):
    """На Windows Desktop ГИС-карта открывается внутри приложения (WebView2), без запуска браузера."""
    from src import main as main_mod
    from src.services import desktop_map_host as dmh_mod

    hide_calls = []
    show_calls = []
    browser_calls = []

    monkeypatch.setattr(main_mod.sys, "platform", "win32")
    monkeypatch.setattr(dmh_mod.sys, "platform", "win32")
    monkeypatch.setattr(dmh_mod.desktop_map_host, "is_available", lambda: True)
    monkeypatch.setattr(
        dmh_mod.desktop_map_host,
        "show",
        lambda url, top_inset_dp=110.0, bottom_inset_dp=72.0, on_escape=None: show_calls.append(
            (url, top_inset_dp, bottom_inset_dp)
        )
        or True,
    )
    monkeypatch.setattr(dmh_mod.desktop_map_host, "hide", lambda: hide_calls.append(True))
    monkeypatch.setattr(main_mod, "open_target", lambda *args, **kwargs: browser_calls.append(args))

    page = _FakePage(width=1280.0, platform=ft.PagePlatform.WINDOWS)
    app = RedBookApp(page)

    app._select_nav_index(1)
    app._open_map("/map/index.html?theme=light&lang=ru")

    assert browser_calls == []
    assert isinstance(app.current_view_instance, EmbeddedMapView)
    assert app.current_view_instance.use_desktop_host is True
    assert "embedded=1" in app.current_view_instance.url

    # Переключение языка и темы сохраняет встроенную карту и мгновенно обновляет состояние
    first_view = app.current_view_instance
    app._set_language("be")
    assert app.current_view_instance is first_view
    assert "lang=be" in first_view.url
    assert any("lang=be" in c[0] for c in show_calls)

    app._toggle_theme(None)
    assert app.current_view_instance is first_view
    assert "theme=dark" in first_view.url

    # Нажатие 'Назад' / Escape скрывает хост WebView2
    assert app.handle_back_action() is True
    assert app._embedded_map_path is None
    assert len(hide_calls) >= 1


def test_compute_docked_rect_dpi_scaling():
    """Проверяет расчёт прямоугольника встроенной карты при масштабировании Windows 100%/125%/150%."""
    from src.services.desktop_map_host import compute_docked_rect

    # 100% DPI (96)
    assert compute_docked_rect(100, 50, 1280, 720, 110, 72, dpi=96) == (100, 160, 1280, 538)
    # 125% DPI (120)
    assert compute_docked_rect(0, 0, 1600, 900, 110, 72, dpi=120) == (0, 138, 1600, 672)
    # 150% DPI (144)
    assert compute_docked_rect(20, 10, 1920, 1080, 110, 72, dpi=144) == (20, 175, 1920, 807)


def test_macos_routes_to_native_webview_and_linux_to_desktop_host(monkeypatch):
    """macOS открывает нативный flet_webview (WKWebView), а Linux — DesktopMapHost (WebKit2GTK)."""
    from src import main as main_mod
    from src.services import desktop_map_host as dmh_mod

    # macOS
    monkeypatch.setattr(main_mod.sys, "platform", "darwin")
    mac_page = _FakePage(width=1280.0, platform=ft.PagePlatform.MACOS)
    mac_app = RedBookApp(mac_page)
    assert mac_app._uses_embedded_map() is True
    assert mac_app._uses_desktop_map_host() is False
    mac_app._select_nav_index(1)
    mac_app._open_map("/map/index.html?theme=light&lang=ru")
    assert isinstance(mac_app.current_view_instance, EmbeddedMapView)
    assert mac_app.current_view_instance.use_desktop_host is False

    # Linux
    show_calls = []
    monkeypatch.setattr(main_mod.sys, "platform", "linux")
    monkeypatch.setattr(dmh_mod.sys, "platform", "linux")
    monkeypatch.setattr(dmh_mod.desktop_map_host, "is_available", lambda: True)
    monkeypatch.setattr(
        dmh_mod.desktop_map_host,
        "show",
        lambda url, top_inset_dp=110.0, bottom_inset_dp=72.0, on_escape=None: show_calls.append(url) or True,
    )
    monkeypatch.setattr(dmh_mod.desktop_map_host, "hide", lambda: None)

    lin_page = _FakePage(width=1280.0, platform=ft.PagePlatform.LINUX)
    lin_app = RedBookApp(lin_page)
    assert lin_app._uses_embedded_map() is True
    assert lin_app._uses_desktop_map_host() is True
    lin_app._select_nav_index(1)
    lin_app._open_map("/map/index.html?theme=light&lang=ru")
    assert isinstance(lin_app.current_view_instance, EmbeddedMapView)
    assert lin_app.current_view_instance.use_desktop_host is True
    lin_app._set_language("be")
    assert len(show_calls) >= 1


def test_linux_desktop_map_host_ipc_lifecycle(monkeypatch):
    """Проверяет отправку команд URL/SHOW/HIDE/QUIT в дочерний WebKit2GTK-процесс на Linux."""
    import io
    from src.services import desktop_map_host as dmh_mod

    written = []

    class _FakeStdin(io.BytesIO):
        def write(self, b):
            written.append(b.decode("utf-8"))
            return super().write(b)

        def flush(self):
            pass

    class _FakeProc:
        def __init__(self, args, **kwargs):
            self.args = args
            self.stdin = _FakeStdin()
            self._alive = True

        def poll(self):
            return None if self._alive else 0

        def wait(self, timeout=None):
            self._alive = False
            return 0

        def terminate(self):
            self._alive = False

        def kill(self):
            self._alive = False

    host = dmh_mod.DesktopMapHost()
    monkeypatch.setattr(dmh_mod.sys, "platform", "linux")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(dmh_mod, "_find_linux_map_helper", lambda: "/tmp/redbook_map_view")
    monkeypatch.setattr(dmh_mod, "_prepare_linux_helper", lambda p: p)
    monkeypatch.setattr(dmh_mod.subprocess, "Popen", lambda args, **kw: _FakeProc(args, **kw))

    assert host.is_available() is True
    assert host.show("http://127.0.0.1:8550/map/index.html?theme=light") is True
    assert host.show("http://127.0.0.1:8550/map/index.html?theme=dark") is True
    host.hide()
    host.shutdown()

    assert any("URL http://127.0.0.1:8550/map/index.html?theme=dark" in w for w in written)
    assert any(w.strip() == "SHOW" for w in written)
    assert any(w.strip() == "HIDE" for w in written)
    assert any(w.strip() == "QUIT" for w in written)


def _collect_texts(control):
    texts = []
    if isinstance(control, ft.Text) and control.value:
        texts.append(str(control.value))
    content = getattr(control, "content", None)
    if content is not None:
        if isinstance(content, str):
            texts.append(content)
        else:
            texts.extend(_collect_texts(content))
    for child in getattr(control, "controls", None) or []:
        texts.extend(_collect_texts(child))
    return texts


def test_embedded_map_view_linux_fallback_ui(monkeypatch):
    """На Linux без WebKit2GTK показывается понятная подсказка про libwebkit2gtk-4.1-0 (не WebView2)."""
    from src.ui.views import map_webview_view as mwv_mod
    from src.services import desktop_map_host as dmh_mod

    monkeypatch.setattr(mwv_mod.sys, "platform", "linux")
    monkeypatch.setattr(dmh_mod.desktop_map_host, "is_available", lambda: False)
    view_unavail = EmbeddedMapView(
        url="http://127.0.0.1:8550/map/index.html",
        on_back=lambda: None,
        get_language=lambda: "ru",
        use_desktop_host=True,
    )
    txt_unavail = " ".join(_collect_texts(view_unavail.content))
    assert "libwebkit2gtk-4.1-0" in txt_unavail
    assert "WebView2" not in txt_unavail

    monkeypatch.setattr(dmh_mod.desktop_map_host, "is_available", lambda: True)
    view_avail = EmbeddedMapView(
        url="http://127.0.0.1:8550/map/index.html",
        on_back=lambda: None,
        get_language=lambda: "ru",
        use_desktop_host=True,
    )
    txt_avail = " ".join(_collect_texts(view_avail.content))
    assert "WebKitGTK" in txt_avail
    assert "Показать окно карты" in txt_avail

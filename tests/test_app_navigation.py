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

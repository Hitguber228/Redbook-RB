import inspect
import sys
from typing import Dict, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlsplit
import flet as ft

from .services.desktop_map_host import desktop_map_host
from .services.local_asset_server import local_asset_server
from .ui.theme import DARK_TOKENS, LIGHT_TOKENS, Fonts, Radius, get_tokens
from .ui.views.ai_scanner_view import AIScannerView
from .ui.views.calendar_view import CalendarView
from .ui.views.catalog_view import CatalogView
from .ui.views.diary_view import DiaryView
from .ui.views.map_view import MapView
from .ui.views.map_webview_view import EmbeddedMapView
from .ui.views.quiz_view import QuizView
from .ui.views.species_detail_view import SpeciesDetailView
from .utils import is_mobile_native, is_native_desktop, open_target


BACK_LABELS = {
    0: ("Назад в каталог", "Назад у каталог"),
    1: ("Назад к карте", "Назад да карты"),
    2: ("Назад в ИИ-сканер", "Назад у ШІ-сканер"),
    3: ("Назад к викторине", "Назад да віктарыны"),
    4: ("Назад в календарь", "Назад у каляндар"),
    5: ("Назад в дневник", "Назад у дзённік"),
}


class RedBookApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.language = "ru"  # "ru" | "be"
        self.current_nav_index = 0
        self.active_species_id: Optional[str] = None
        self._embedded_map_path: Optional[str] = None
        self._active_embedded_map_view: Optional[EmbeddedMapView] = None
        self._tab_views: Dict[int, ft.Control] = {}
        self._active_detail_view: Optional[SpeciesDetailView] = None
        self._header_signature: Optional[Tuple[str, bool, bool, bool]] = None

        init_w = float(getattr(self.page, "width", None) or 1280.0)
        self._nav_compact: bool = init_w < 480
        self._narrow_title: bool = init_w < 400

        self.file_picker = ft.FilePicker()
        self.diary_file_picker = ft.FilePicker()
        services = getattr(self.page, "services", None)
        if isinstance(services, list):
            for picker in (self.file_picker, self.diary_file_picker):
                if picker not in services:
                    try:
                        services.append(picker)
                    except Exception:
                        pass

        self._configure_page()

        self.view_switcher = ft.AnimatedSwitcher(
            content=ft.Container(),
            expand=True,
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=160,
            reverse_duration=120,
            switch_in_curve=ft.AnimationCurve.EASE_OUT,
            switch_out_curve=ft.AnimationCurve.EASE_OUT,
        )
        self.header_slot = ft.Container()
        self.centered_shell = ft.Container(
            expand=True,
            alignment=ft.Alignment.TOP_CENTER,
            content=ft.Container(
                expand=True,
                max_width=1200,
                content=self.view_switcher,
            ),
        )
        self.page.add(
            ft.Column(
                expand=True,
                spacing=0,
                controls=[
                    self.header_slot,
                    self.centered_shell,
                ],
            )
        )

        self._configure_back_navigation()
        self._build_layout()

    def _configure_page(self) -> None:
        self.page.title = "Красная книга Республики Беларусь"
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.padding = 0
        self.page.spacing = 0
        self.page.on_keyboard_event = self._on_keyboard_event
        self.page.on_resize = self._on_page_resize
        self.page.on_disconnect = self._on_disconnect
        self.page.fonts = {
            "Literata": "/fonts/Literata-Regular.ttf",
            "Literata-Italic": "/fonts/Literata-Italic.ttf",
            "Golos Text": "/fonts/GolosText-400.ttf",
            "Golos Text Medium": "/fonts/GolosText-500.ttf",
            "Golos Text SemiBold": "/fonts/GolosText-600.ttf",
        }

        self.page.theme = ft.Theme(
            color_scheme_seed=LIGHT_TOKENS["primary"],
            font_family=Fonts.SANS,
        )
        self.page.dark_theme = ft.Theme(
            color_scheme_seed=DARK_TOKENS["primary"],
            font_family=Fonts.SANS,
        )

    def _configure_back_navigation(self) -> None:
        """Перехватывает системный жест / кнопку 'Назад' на Android для иерархического возврата."""
        views = getattr(self.page, "views", None)
        if isinstance(views, list) and views:
            root_view = views[0]
            try:
                root_view.can_pop = False
                root_view.on_confirm_pop = self._on_confirm_pop
            except Exception:
                pass

    def handle_back_action(self) -> bool:
        """
        Выполняет один шаг возврата внутри приложения.
        Возвращает True, если переход обработан внутри приложения, и False — если можно закрыть приложение.
        """
        if self._embedded_map_path is not None:
            self._close_embedded_map()
            return True

        if self.active_species_id is not None:
            self._back_from_species()
            return True

        if self.current_nav_index == 3 and 3 in self._tab_views:
            qv = self._tab_views[3]
            if (
                getattr(qv, "active_mode_tab", "tests") == "tests"
                and getattr(qv, "view_state", "categories") != "categories"
                and hasattr(qv, "_return_to_categories")
            ):
                qv._return_to_categories(None)
                return True

        if self.current_nav_index != 0:
            self._select_nav_index(0)
            return True

        return False

    async def _on_confirm_pop(self, e) -> None:
        handled = self.handle_back_action()
        views = getattr(self.page, "views", None)
        if isinstance(views, list) and views:
            root_view = views[0]
            confirm_fn = getattr(root_view, "confirm_pop", None)
            if callable(confirm_fn):
                res = confirm_fn(not handled)
                if inspect.isawaitable(res):
                    await res

    def _current_width(self) -> float:
        w = getattr(self.page, "width", None)
        return float(w) if w and float(w) > 0 else 1280.0

    def _on_page_resize(self, e) -> None:
        w = getattr(self.page, "width", None)
        if w is None or float(w) <= 0:
            return
        wf = float(w)
        for view in self._tab_views.values():
            if hasattr(view, "on_viewport_resize"):
                view.on_viewport_resize(wf)
        if self._active_detail_view is not None and hasattr(self._active_detail_view, "on_viewport_resize"):
            self._active_detail_view.on_viewport_resize(wf)

        new_compact = wf < 480
        new_narrow = wf < 400
        layout_changed = (new_compact != self._nav_compact or new_narrow != self._narrow_title)
        if layout_changed:
            self._nav_compact = new_compact
            self._narrow_title = new_narrow
            self._build_layout()
        if self._embedded_map_path is not None and self._uses_desktop_map_host():
            top_dp, bottom_dp = self._map_insets_dp(self._nav_compact)
            if self._active_embedded_map_view is not None:
                self._active_embedded_map_view.update_insets(top_dp, bottom_dp)
            else:
                desktop_map_host.update_insets(top_dp, bottom_dp)

    def _on_disconnect(self, e=None) -> None:
        if self._uses_desktop_map_host():
            desktop_map_host.shutdown()

    @staticmethod
    def _map_insets_dp(compact: bool) -> Tuple[float, float]:
        appbar_h = 56.0 if compact else 64.0
        topbar_h = 46.0
        nav_h = 62.0 if compact else 72.0
        return (appbar_h + topbar_h, nav_h)

    def _on_keyboard_event(self, e: ft.KeyboardEvent) -> None:
        key_upper = (e.key or "").upper()
        if key_upper == "ESCAPE":
            self.handle_back_action()
            return
        if (e.ctrl or e.meta) and key_upper == "V":
            if hasattr(self, "current_view_instance") and hasattr(self.current_view_instance, "_paste_from_clipboard"):
                self.current_view_instance._paste_from_clipboard()
            elif self.current_nav_index != 2:
                self.current_nav_index = 2
                self.active_species_id = None
                self._embedded_map_path = None
                self._build_layout()
                if hasattr(self, "current_view_instance") and hasattr(self.current_view_instance, "_paste_from_clipboard"):
                    self.current_view_instance._paste_from_clipboard()

    def get_language(self) -> str:
        return self.language

    def is_dark_mode(self) -> bool:
        return self.page.theme_mode == ft.ThemeMode.DARK

    def _build_header(self, lang: str, tokens: dict, compact: bool, narrow_title: bool) -> ft.Control:
        if narrow_title:
            app_title = "Красная книга РБ" if lang == "ru" else "Чырвоная кніга РБ"
        else:
            app_title = "Красная книга Беларуси" if lang == "ru" else "Чырвоная кніга Беларусі"
        is_dark = tokens["is_dark"]
        header_text_color = tokens["text_primary"] if is_dark else tokens["on_primary"]

        lang_pill = ft.Container(
            border_radius=Radius.BUTTON,
            bgcolor=ft.Colors.with_opacity(0.12, tokens["on_primary"] if not is_dark else ft.Colors.WHITE),
            padding=ft.Padding.all(3),
            content=ft.Row(
                tight=True,
                spacing=2,
                controls=[
                    self._build_lang_btn("ru", "РУС", lang == "ru", tokens),
                    self._build_lang_btn("be", "БЕЛ", lang == "be", tokens),
                    ft.Container(
                        width=1,
                        height=16,
                        margin=ft.Margin.symmetric(horizontal=4),
                        bgcolor=ft.Colors.with_opacity(0.20, header_text_color),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.DARK_MODE_OUTLINED if not is_dark else ft.Icons.LIGHT_MODE_OUTLINED,
                        icon_color=header_text_color,
                        icon_size=18,
                        width=32,
                        height=32,
                        padding=ft.Padding.all(4),
                        tooltip="Переключить тему" if lang == "ru" else "Пераключыць тэму",
                        on_click=self._toggle_theme,
                    ),
                ],
            ),
        )

        inner_row = ft.Container(
            height=56 if compact else 64,
            padding=ft.Padding.symmetric(horizontal=12 if compact else 24),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                controls=[
                    ft.Row(
                        spacing=8 if compact else 12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        expand=True,
                        controls=[
                            ft.Icon(ft.Icons.ECO, color=header_text_color, size=19 if compact else 22),
                            ft.Text(
                                app_title,
                                font_family=Fonts.SERIF,
                                weight=ft.FontWeight.BOLD,
                                size=(15 if narrow_title else 16) if compact else 20,
                                color=header_text_color,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                                expand=True,
                            ),
                        ],
                    ),
                    lang_pill,
                ],
            ),
        )

        return ft.Container(
            bgcolor=tokens["appbar_bg"],
            border=ft.Border.only(bottom=ft.BorderSide(1, tokens["border_subtle"])),
            content=ft.SafeArea(
                avoid_intrusions_top=True,
                avoid_intrusions_bottom=False,
                avoid_intrusions_left=True,
                avoid_intrusions_right=True,
                content=inner_row,
            ),
        )

    def _build_lang_btn(self, code: str, label: str, is_active: bool, tokens: dict) -> ft.Control:
        is_dark = tokens["is_dark"]
        inactive_fg = tokens["text_secondary"] if is_dark else ft.Colors.with_opacity(0.85, tokens["on_primary"])
        active_fg = tokens["primary"]
        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=9, vertical=5),
            border_radius=Radius.CHIP,
            bgcolor=tokens["surface_card"] if is_active else ft.Colors.TRANSPARENT,
            animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
            ink=True,
            tooltip="Русский язык" if code == "ru" else "Беларуская мова",
            on_click=lambda e, c=code: self._set_language(c),
            content=ft.Text(
                label,
                size=11,
                weight=ft.FontWeight.BOLD if is_active else ft.FontWeight.W_500,
                color=active_fg if is_active else inactive_fg,
            ),
        )

    def _init_view_width(self, view: ft.Control) -> ft.Control:
        wf = self._current_width()
        if hasattr(view, "_viewport_width"):
            setattr(view, "_viewport_width", wf)
        if hasattr(view, "on_viewport_resize"):
            view.on_viewport_resize(wf)
        return view

    def _get_or_create_tab_view(self, nav_index: int) -> ft.Control:
        """
        Возвращает закэшированный экземпляр вкладки, сохраняя все фильтры, скролл,
        активную сессию викторины, состояние ИИ-сканера и черновик полевого дневника.
        """
        if nav_index not in self._tab_views:
            wf = self._current_width()
            if nav_index == 0:
                view: ft.Control = CatalogView(
                    on_select_species=self._select_species,
                    get_language=self.get_language,
                    is_dark_mode=self.is_dark_mode,
                    initial_width=wf,
                )
            elif nav_index == 1:
                view = MapView(
                    on_select_species=self._select_species,
                    get_language=self.get_language,
                    is_dark_mode=self.is_dark_mode,
                    on_open_map=self._open_map,
                    initial_width=wf,
                )
            elif nav_index == 2:
                view = AIScannerView(
                    on_select_species=self._select_species,
                    get_language=self.get_language,
                    file_picker=self.file_picker,
                    is_dark_mode=self.is_dark_mode,
                    initial_width=wf,
                )
            elif nav_index == 3:
                view = QuizView(
                    get_language=self.get_language,
                    on_select_species=self._select_species,
                    is_dark_mode=self.is_dark_mode,
                    initial_width=wf,
                )
            elif nav_index == 4:
                view = CalendarView(
                    on_select_species=self._select_species,
                    get_language=self.get_language,
                    is_dark_mode=self.is_dark_mode,
                    initial_width=wf,
                )
            elif nav_index == 5:
                view = DiaryView(
                    get_language=self.get_language,
                    is_dark_mode=self.is_dark_mode,
                    on_select_species=self._select_species,
                    file_picker=self.diary_file_picker,
                    initial_width=wf,
                )
            else:
                return ft.Text("Раздел в разработке")
            self._tab_views[nav_index] = view
        return self._tab_views[nav_index]

    def _on_bookmark_changed(self, species_id: str, is_bookmarked: bool) -> None:
        """Синхронизирует закэшированный Каталог при изменении закладки в паспорте вида."""
        if 0 in self._tab_views:
            cat_view = self._tab_views[0]
            if hasattr(cat_view, "refresh_bookmarks_state"):
                cat_view.refresh_bookmarks_state()
            elif hasattr(cat_view, "_build_ui"):
                cat_view._build_ui()

    def _refresh_cached_views(self) -> None:
        """Перерисовывает закэшированные вкладки при смене темы/языка без потери их состояния."""
        for view in self._tab_views.values():
            if hasattr(view, "_build_ui"):
                view._build_ui()
                if hasattr(view, "restore_scroll_position"):
                    view.restore_scroll_position()

    def _compose_embedded_map_url(self, raw_path: str) -> str:
        split_res = urlsplit(raw_path)
        params = dict(parse_qsl(split_res.query, keep_blank_values=True))
        params["theme"] = "dark" if self.is_dark_mode() else "light"
        params["lang"] = self.language
        params["embedded"] = "1"
        new_path = f"{split_res.path}?{urlencode(params)}"
        local_asset_server.ensure_started()
        return local_asset_server.asset_url(new_path)

    def _build_layout(self) -> None:
        lang = self.language
        is_dark = self.is_dark_mode()
        tokens = get_tokens(is_dark)
        wf = self._current_width()
        compact = wf < 480
        narrow_title = wf < 400
        self._nav_compact = compact
        self._narrow_title = narrow_title

        self.page.bgcolor = tokens["bg_canvas"]

        header_sig = (lang, is_dark, compact, narrow_title)
        if self._header_signature != header_sig:
            self.header_slot.content = self._build_header(lang, tokens, compact, narrow_title)
            self._header_signature = header_sig

        if self._embedded_map_path is not None:
            self.centered_shell.content.max_width = None
        elif self.active_species_id is not None:
            self.centered_shell.content.max_width = 1200
        elif self.current_nav_index == 1:
            self.centered_shell.content.max_width = None
        elif self.current_nav_index in (2, 5):
            self.centered_shell.content.max_width = 960
        else:
            self.centered_shell.content.max_width = 1200

        prev_view = getattr(self, "current_view_instance", None)
        content_view = self._get_active_view()
        self.current_view_instance = content_view
        self.view_switcher.content = content_view

        if compact:
            nav_labels = (
                ["Каталог", "Карта", "Сканер", "Игры", "Календарь", "Дневник"]
                if lang == "ru"
                else ["Каталог", "Карта", "Сканер", "Гульні", "Каляндар", "Дзённік"]
            )
            nav_items = [
                (ft.Icons.AUTO_STORIES_OUTLINED, ft.Icons.AUTO_STORIES, nav_labels[0]),
                (ft.Icons.MAP_OUTLINED, ft.Icons.MAP, nav_labels[1]),
                (ft.Icons.AUTO_AWESOME_OUTLINED, ft.Icons.AUTO_AWESOME, nav_labels[2]),
                (ft.Icons.SCHOOL_OUTLINED, ft.Icons.SCHOOL, nav_labels[3]),
                (ft.Icons.CALENDAR_MONTH_OUTLINED, ft.Icons.CALENDAR_MONTH, nav_labels[4]),
                (ft.Icons.BOOKMARK_BORDER, ft.Icons.BOOKMARK, nav_labels[5]),
            ]
            nav_buttons = []
            for idx, (icon_off, icon_on, lbl) in enumerate(nav_items):
                active = (idx == self.current_nav_index)
                nav_buttons.append(
                    ft.Container(
                        expand=1,
                        padding=ft.Padding.symmetric(vertical=6, horizontal=1),
                        ink=True,
                        on_click=lambda e, i=idx: self._select_nav_index(i),
                        content=ft.Column(
                            tight=True,
                            spacing=3,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            alignment=ft.MainAxisAlignment.CENTER,
                            controls=[
                                ft.Container(
                                    width=44,
                                    height=26,
                                    border_radius=Radius.NAV_INDICATOR,
                                    bgcolor=tokens["primary_container"] if active else ft.Colors.TRANSPARENT,
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Icon(
                                        icon_on if active else icon_off,
                                        size=20,
                                        color=tokens["primary"] if active else tokens["text_secondary"],
                                    ),
                                ),
                                ft.Text(
                                    lbl,
                                    size=10,
                                    weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_500,
                                    color=tokens["text_primary"] if active else tokens["text_secondary"],
                                    max_lines=1,
                                    no_wrap=True,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                    text_align=ft.TextAlign.CENTER,
                                ),
                            ],
                        ),
                    )
                )
            bottom_nav: ft.Control = ft.Container(
                bgcolor=tokens["surface_card"],
                border=ft.Border.only(top=ft.BorderSide(1, tokens["border_subtle"])),
                content=ft.SafeArea(
                    avoid_intrusions_top=False,
                    avoid_intrusions_bottom=True,
                    avoid_intrusions_left=True,
                    avoid_intrusions_right=True,
                    content=ft.Container(
                        height=62,
                        padding=ft.Padding.symmetric(horizontal=2),
                        content=ft.Row(
                            spacing=0,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=nav_buttons,
                        ),
                    ),
                ),
            )
        else:
            nav_labels = (
                ["Каталог", "Карта РБ", "ИИ-сканер", "Викторины", "Календарь", "Дневник"]
                if lang == "ru"
                else ["Каталог", "Карта РБ", "ШІ-сканер", "Віктарыны", "Каляндар", "Дзённік"]
            )
            bottom_nav = ft.NavigationBar(
                selected_index=self.current_nav_index,
                on_change=self._on_nav_change,
                height=72,
                bgcolor=tokens["surface_card"],
                indicator_color=tokens["primary_container"],
                indicator_shape=ft.RoundedRectangleBorder(radius=Radius.NAV_INDICATOR),
                elevation=0,
                destinations=[
                    ft.NavigationBarDestination(
                        icon=ft.Icons.AUTO_STORIES_OUTLINED,
                        selected_icon=ft.Icons.AUTO_STORIES,
                        label=nav_labels[0],
                    ),
                    ft.NavigationBarDestination(
                        icon=ft.Icons.MAP_OUTLINED,
                        selected_icon=ft.Icons.MAP,
                        label=nav_labels[1],
                    ),
                    ft.NavigationBarDestination(
                        icon=ft.Icons.AUTO_AWESOME_OUTLINED,
                        selected_icon=ft.Icons.AUTO_AWESOME,
                        label=nav_labels[2],
                    ),
                    ft.NavigationBarDestination(
                        icon=ft.Icons.SCHOOL_OUTLINED,
                        selected_icon=ft.Icons.SCHOOL,
                        label=nav_labels[3],
                    ),
                    ft.NavigationBarDestination(
                        icon=ft.Icons.CALENDAR_MONTH_OUTLINED,
                        selected_icon=ft.Icons.CALENDAR_MONTH,
                        label=nav_labels[4],
                    ),
                    ft.NavigationBarDestination(
                        icon=ft.Icons.BOOKMARK_BORDER,
                        selected_icon=ft.Icons.BOOKMARK,
                        label=nav_labels[5],
                    ),
                ],
            )

        self.page.navigation_bar = bottom_nav
        self.page.update()
        if prev_view is not content_view and hasattr(content_view, "restore_scroll_position"):
            content_view.restore_scroll_position()

    def _get_active_view(self) -> ft.Control:
        if self._embedded_map_path is not None:
            use_desktop = self._uses_desktop_map_host()
            top_dp, bottom_dp = self._map_insets_dp(self._nav_compact)
            url = self._compose_embedded_map_url(self._embedded_map_path)
            if use_desktop and self._active_embedded_map_view is not None and self._active_embedded_map_view.use_desktop_host:
                view = self._active_embedded_map_view
                view.url = url
                view.top_inset_dp = top_dp
                view.bottom_inset_dp = bottom_dp
                view._build_ui()
                if desktop_map_host.is_available():
                    desktop_map_host.show(url, top_inset_dp=top_dp, bottom_inset_dp=bottom_dp)
                return view
            view = EmbeddedMapView(
                url=url,
                on_back=self._close_embedded_map,
                get_language=self.get_language,
                is_dark_mode=self.is_dark_mode,
                use_desktop_host=use_desktop,
                top_inset_dp=top_dp,
                bottom_inset_dp=bottom_dp,
            )
            self._active_embedded_map_view = view
            return view

        self._active_embedded_map_view = None
        if self.active_species_id is not None:
            back_ru, back_be = BACK_LABELS.get(self.current_nav_index, ("Назад", "Назад"))
            self._active_detail_view = SpeciesDetailView(
                species_id=self.active_species_id,
                on_back=self._back_from_species,
                get_language=self.get_language,
                is_dark_mode=self.is_dark_mode,
                back_label_ru=back_ru,
                back_label_be=back_be,
                on_open_map=self._open_map,
                on_bookmark_changed=self._on_bookmark_changed,
                initial_width=self._current_width(),
            )
            return self._active_detail_view

        self._active_detail_view = None
        return self._get_or_create_tab_view(self.current_nav_index)

    def _hide_embedded_map_if_open(self) -> None:
        if self._embedded_map_path is not None and self._uses_desktop_map_host():
            desktop_map_host.hide()
        self._embedded_map_path = None
        self._active_embedded_map_view = None

    def _select_species(self, species_id: str) -> None:
        if not species_id:
            return
        self._hide_embedded_map_if_open()
        self.active_species_id = species_id
        self._build_layout()

    def _back_from_species(self) -> None:
        self._hide_embedded_map_if_open()
        self.active_species_id = None
        self._build_layout()

    def _select_nav_index(self, new_index: int) -> None:
        if (
            new_index == self.current_nav_index
            and self.active_species_id is None
            and self._embedded_map_path is None
        ):
            return
        self.current_nav_index = new_index
        self.active_species_id = None
        self._hide_embedded_map_if_open()
        self._build_layout()

    def _on_nav_change(self, e) -> None:
        self._select_nav_index(e.control.selected_index)

    def _is_mobile_native(self) -> bool:
        return is_mobile_native(self.page)

    def _uses_desktop_map_host(self) -> bool:
        """Windows (WebView2) и Linux (WebKit2GTK) используют DesktopMapHost; macOS — нативный WKWebView."""
        return is_native_desktop(self.page) and sys.platform in ("win32", "linux")

    def _uses_embedded_map(self) -> bool:
        return is_mobile_native(self.page) or is_native_desktop(self.page)

    def _open_map(self, path: str) -> None:
        if self._uses_embedded_map():
            self._embedded_map_path = path
            self._build_layout()
        else:
            open_target(path, self.page)

    def _close_embedded_map(self) -> None:
        self._hide_embedded_map_if_open()
        self._build_layout()

    def _set_language(self, lang: str) -> None:
        if self.language != lang:
            self.language = lang
            self._refresh_cached_views()
            self._build_layout()

    def _toggle_theme(self, e) -> None:
        if self.page.theme_mode == ft.ThemeMode.LIGHT:
            self.page.theme_mode = ft.ThemeMode.DARK
        else:
            self.page.theme_mode = ft.ThemeMode.LIGHT
        self._refresh_cached_views()
        self._build_layout()


def main(page: ft.Page) -> None:
    RedBookApp(page)


if __name__ == "__main__":
    runner = getattr(ft, "run", getattr(ft, "app", None))
    runner(main)

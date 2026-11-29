import flet as ft
from typing import Optional
from .ui.theme import AppColors, Fonts, Radius, get_tokens
from .ui.views.catalog_view import CatalogView
from .ui.views.species_detail_view import SpeciesDetailView
from .ui.views.map_view import MapView
from .ui.views.quiz_view import QuizView
from .ui.views.ai_scanner_view import AIScannerView
from .ui.views.diary_view import DiaryView


class RedBookApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.language = "ru"  # "ru" | "be"
        self.current_nav_index = 0
        self.active_species_id: Optional[str] = None

        # Инициализация сервиса выбора файлов для ИИ-сканера
        self.file_picker = ft.FilePicker()
        if hasattr(self.page, "services") and hasattr(self.page.services, "register_service"):
            try:
                self.page.services.register_service(self.file_picker)
            except Exception:
                pass

        self._configure_page()

        # Единый контейнер с плавным переходом между экранами
        self.view_switcher = ft.AnimatedSwitcher(
            content=ft.Container(),
            expand=True,
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=260,
            reverse_duration=200,
            switch_in_curve=ft.AnimationCurve.EASE_OUT,
            switch_out_curve=ft.AnimationCurve.EASE_IN,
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

        self._build_layout()

    def _configure_page(self):
        self.page.title = "Интерактивная красная книга Республики Беларусь"
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.padding = 0
        self.page.spacing = 0
        self.page.on_keyboard_event = self._on_keyboard_event

        self.page.theme = ft.Theme(
            color_scheme_seed=AppColors.PRIMARY,
            font_family=Fonts.SANS,
        )
        self.page.dark_theme = ft.Theme(
            color_scheme_seed=AppColors.PRIMARY,
            font_family=Fonts.SANS,
        )

    def _on_keyboard_event(self, e: ft.KeyboardEvent):
        # Поддержка вставки фото из буфера обмена (Ctrl+V)
        if (e.ctrl or e.meta) and e.key and e.key.upper() == "V":
            if hasattr(self, "current_view_instance") and hasattr(self.current_view_instance, "_paste_from_clipboard"):
                self.current_view_instance._paste_from_clipboard()
            elif self.current_nav_index != 2:
                self.current_nav_index = 2
                self.active_species_id = None
                self._build_layout()
                if hasattr(self, "current_view_instance") and hasattr(self.current_view_instance, "_paste_from_clipboard"):
                    self.current_view_instance._paste_from_clipboard()

    def get_language(self) -> str:
        return self.language

    def is_dark_mode(self) -> bool:
        return self.page.theme_mode == ft.ThemeMode.DARK

    def _build_header(self, lang: str, tokens: dict) -> ft.Control:
        app_title = "Красная книга Беларуси" if lang == "ru" else "Чырвоная кніга Беларусі"
        is_dark = tokens["is_dark"]

        # Единый полупрозрачный сегмент управления (язык + тема)
        lang_pill = ft.Container(
            border_radius=Radius.CHIP,
            bgcolor=ft.Colors.with_opacity(0.12, ft.Colors.WHITE),
            padding=ft.Padding.all(3),
            content=ft.Row(
                tight=True,
                spacing=2,
                controls=[
                    self._build_lang_btn("ru", "РУС", "/flags/flag_ru.png", lang == "ru", tokens),
                    self._build_lang_btn("be", "БЕЛ", "/flags/flag_by.png", lang == "be", tokens),
                    ft.Container(
                        width=1,
                        height=18,
                        margin=ft.Margin.symmetric(horizontal=4),
                        bgcolor=ft.Colors.with_opacity(0.22, ft.Colors.WHITE),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.DARK_MODE_OUTLINED if not is_dark else ft.Icons.LIGHT_MODE_OUTLINED,
                        icon_color=ft.Colors.WHITE,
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

        return ft.Container(
            height=64,
            padding=ft.Padding.symmetric(horizontal=20),
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_LEFT,
                end=ft.Alignment.BOTTOM_RIGHT,
                colors=tokens["appbar_grad"],
            ),
            border=ft.Border.only(
                bottom=ft.BorderSide(
                    1.5,
                    ft.Colors.with_opacity(0.65, tokens["accent_amber"] if is_dark else tokens["border_subtle"]),
                )
            ),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=36,
                                height=36,
                                border_radius=10,
                                bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.WHITE),
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(ft.Icons.ECO, color=ft.Colors.WHITE, size=20),
                            ),
                            ft.Text(
                                app_title,
                                font_family=Fonts.SERIF,
                                weight=ft.FontWeight.BOLD,
                                size=20,
                                color=ft.Colors.WHITE,
                            ),
                        ],
                    ),
                    lang_pill,
                ],
            ),
        )

    def _build_lang_btn(self, code: str, label: str, flag_src: str, is_active: bool, tokens: dict) -> ft.Control:
        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=9, vertical=5),
            border_radius=Radius.CHIP,
            bgcolor=ft.Colors.with_opacity(0.24, ft.Colors.WHITE) if is_active else ft.Colors.TRANSPARENT,
            animate=ft.Animation(160, ft.AnimationCurve.EASE_OUT),
            ink=True,
            tooltip="Русский язык" if code == "ru" else "Беларуская мова",
            on_click=lambda e, c=code: self._set_language(c),
            content=ft.Row(
                tight=True,
                spacing=5,
                controls=[
                    ft.Container(
                        width=15,
                        height=10,
                        border_radius=2,
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        content=ft.Image(src=flag_src, fit="cover"),
                    ),
                    ft.Text(
                        label,
                        size=11,
                        weight=ft.FontWeight.BOLD if is_active else ft.FontWeight.W_500,
                        color=ft.Colors.WHITE if is_active else ft.Colors.with_opacity(0.80, ft.Colors.WHITE),
                    ),
                ],
            ),
        )

    def _build_layout(self):
        lang = self.language
        is_dark = self.is_dark_mode()
        tokens = get_tokens(is_dark)

        self.page.bgcolor = tokens["bg_canvas"]
        self.header_slot.content = self._build_header(lang, tokens)

        content_view = self._get_active_view()
        self.current_view_instance = content_view
        self.view_switcher.content = content_view

        # Нижняя панель навигации в цветах дизайн-системы
        bottom_nav = ft.NavigationBar(
            selected_index=self.current_nav_index,
            on_change=self._on_nav_change,
            bgcolor=tokens["surface_card"],
            indicator_color=tokens["primary_container"],
            indicator_shape=ft.RoundedRectangleBorder(radius=Radius.NAV_INDICATOR),
            shadow_color=ft.Colors.with_opacity(0.10, "#3A2E1A"),
            elevation=6,
            destinations=[
                ft.NavigationBarDestination(
                    icon=ft.Icons.AUTO_STORIES_OUTLINED,
                    selected_icon=ft.Icons.AUTO_STORIES,
                    label="Каталог",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.MAP_OUTLINED,
                    selected_icon=ft.Icons.MAP,
                    label="Карта РБ",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.AUTO_AWESOME_OUTLINED,
                    selected_icon=ft.Icons.AUTO_AWESOME,
                    label="ИИ-Сканер" if lang == "ru" else "ІІ-Сканер",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.SCHOOL_OUTLINED,
                    selected_icon=ft.Icons.SCHOOL,
                    label="Викторины" if lang == "ru" else "Віктарыны",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.BOOKMARK_BORDER,
                    selected_icon=ft.Icons.BOOKMARK,
                    label="Дневник" if lang == "ru" else "Дзённік",
                ),
            ],
        )

        self.page.navigation_bar = bottom_nav
        self.page.update()

    def _get_active_view(self) -> ft.Control:
        if self.active_species_id is not None:
            return SpeciesDetailView(
                species_id=self.active_species_id,
                on_back=self._back_to_catalog,
                get_language=self.get_language,
                is_dark_mode=self.is_dark_mode,
            )

        if self.current_nav_index == 0:
            return CatalogView(
                on_select_species=self._select_species,
                get_language=self.get_language,
                is_dark_mode=self.is_dark_mode,
            )
        elif self.current_nav_index == 1:
            return MapView(
                on_select_species=self._select_species,
                get_language=self.get_language,
            )
        elif self.current_nav_index == 2:
            return AIScannerView(
                on_select_species=self._select_species,
                get_language=self.get_language,
                file_picker=self.file_picker,
            )
        elif self.current_nav_index == 3:
            return QuizView(
                get_language=self.get_language,
                on_select_species=self._select_species,
                is_dark_mode=self.is_dark_mode,
            )
        elif self.current_nav_index == 4:
            return DiaryView(
                get_language=self.get_language,
            )

        return ft.Text("Раздел в разработке")

    def _select_species(self, species_id: str):
        self.active_species_id = species_id
        self._build_layout()

    def _back_to_catalog(self):
        self.active_species_id = None
        self._build_layout()

    def _on_nav_change(self, e):
        self.current_nav_index = e.control.selected_index
        self.active_species_id = None
        self._build_layout()

    def _set_language(self, lang: str):
        if self.language != lang:
            self.language = lang
            self._build_layout()

    def _toggle_language(self, e):
        self.language = "be" if self.language == "ru" else "ru"
        self._build_layout()

    def _toggle_theme(self, e):
        if self.page.theme_mode == ft.ThemeMode.LIGHT:
            self.page.theme_mode = ft.ThemeMode.DARK
        else:
            self.page.theme_mode = ft.ThemeMode.LIGHT
        self._build_layout()


def main(page: ft.Page):
    RedBookApp(page)


if __name__ == "__main__":
    runner = getattr(ft, "run", getattr(ft, "app", None))
    runner(main)

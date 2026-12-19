from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import flet as ft

from ...services.quiz_service import QuizSession, quiz_service
from ..base_view import BaseViewMixin
from ..theme import (
    Fonts,
    Radius,
    get_card_border,
    get_category_style,
)

CATEGORY_ICONS = {
    "MILITARY_TECH": ft.Icons.MILITARY_TECH,
    "PHOTO_CAMERA": ft.Icons.PHOTO_CAMERA,
    "PETS": ft.Icons.PETS,
    "LOCAL_FLORIST": ft.Icons.LOCAL_FLORIST,
    "EXPLORE": ft.Icons.EXPLORE,
    "SHIELD": ft.Icons.SHIELD,
    "VERIFIED_USER": ft.Icons.VERIFIED_USER,
    "HUB": ft.Icons.HUB,
    "MANAGE_SEARCH": ft.Icons.MANAGE_SEARCH,
}

MODE_TABS_ORDER = ("tests", "blitz", "eco_pairs", "detective")


class QuizView(BaseViewMixin, ft.Container):
    def __init__(
        self,
        get_language: Callable[[], str],
        on_select_species: Optional[Callable[[str], None]] = None,
        is_dark_mode: Optional[Callable[[], bool]] = None,
        initial_width: Optional[float] = None,
    ):
        super().__init__()
        self._init_scroll_tracker()
        self.expand = True
        self.get_language = get_language
        self.on_select_species = on_select_species
        self.is_dark_mode_fn = is_dark_mode
        self._viewport_width: Optional[float] = (
            float(initial_width) if initial_width is not None and float(initial_width) > 0 else None
        )

        # Верхняя активная вкладка раздела: "tests" | "blitz" | "eco_pairs" | "detective"
        self.active_mode_tab: str = "tests"

        # Состояния активного экрана: "categories" | "question" | "blitz" | "eco_pairs" | "detective" | "certificate"
        self.view_state: str = "categories"
        self.active_category_id: str = "tournament"
        self.current_index: int = 0
        self.selected_option: Optional[int] = None
        self.answer_checked: bool = False
        self.last_result: Optional[Dict[str, Any]] = None
        self.session: QuizSession = quiz_service.create_session()
        self.session_quizzes: List[Dict[str, Any]] = []
        self.student_name: str = ""

        # Поля интерактивных игр
        self.blitz_rounds: List[Dict[str, Any]] = []
        self.blitz_user_choice: Optional[bool] = None

        self.pairs_rounds: List[Dict[str, Any]] = []
        self.pairs_selected_left: Optional[str] = None
        self.pairs_matched: Set[str] = set()
        self.pairs_failed_once: Set[str] = set()
        self.pairs_feedback_error: bool = False

        self.detective_cases: List[Dict[str, Any]] = []
        self.detective_revealed_clues: int = 1
        self.detective_earned_points: int = 0

        # Изолированное хранилище состояний всех 4 верхних вкладок
        self._tab_snapshots: Dict[str, Dict[str, Any]] = {}

        # Ссылки на живые варианты ответа для мгновенного выделения без мерцания и сброса скролла
        self._live_option_items: List[Tuple[ft.Container, ft.Container, ft.Text]] = []
        self._live_submit_btn: Optional[ft.FilledButton] = None

        self._tabs_bar_slot = ft.Container()
        self._switcher = ft.AnimatedSwitcher(
            content=ft.Container(),
            expand=True,
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=200,
            reverse_duration=150,
            switch_in_curve=ft.AnimationCurve.EASE_OUT,
            switch_out_curve=ft.AnimationCurve.EASE_IN,
        )
        self.content = ft.Column(
            expand=True,
            spacing=0,
            controls=[
                self._tabs_bar_slot,
                self._switcher,
            ],
        )
        self._build_ui()

    @staticmethod
    def _category_accent(cat_id: str, tokens: Dict[str, Any]) -> str:
        mapping = {
            "tests": tokens["primary"],
            "blitz": tokens["accent_crimson"],
            "eco_pairs": tokens["accent_slate"],
            "detective": tokens["accent_amber"],
            "photo": tokens["accent_slate"],
            "animals": tokens["accent_earth"],
            "plants": tokens["primary"],
            "tracks": tokens["accent_amber"],
            "law": tokens["accent_crimson"],
            "tournament": tokens["primary"],
        }
        return mapping.get(cat_id, tokens["primary"])

    # =========================================================================
    # СОХРАНЕНИЕ И ПЕРЕКЛЮЧЕНИЕ СОСТОЯНИЯ МЕЖДУ 4 ВЕРХНИМИ ВКЛАДКАМИ
    # =========================================================================
    def _capture_current_tab_snapshot(self) -> Dict[str, Any]:
        return {
            "view_state": self.view_state,
            "active_category_id": self.active_category_id,
            "current_index": self.current_index,
            "selected_option": self.selected_option,
            "answer_checked": self.answer_checked,
            "last_result": self.last_result,
            "session": self.session,
            "session_quizzes": self.session_quizzes,
            "blitz_rounds": self.blitz_rounds,
            "blitz_user_choice": self.blitz_user_choice,
            "pairs_rounds": self.pairs_rounds,
            "pairs_selected_left": self.pairs_selected_left,
            "pairs_matched": set(self.pairs_matched),
            "pairs_failed_once": set(self.pairs_failed_once),
            "pairs_feedback_error": self.pairs_feedback_error,
            "detective_cases": self.detective_cases,
            "detective_revealed_clues": self.detective_revealed_clues,
            "detective_earned_points": self.detective_earned_points,
        }

    def _apply_tab_snapshot(self, snap: Dict[str, Any]) -> None:
        self.view_state = snap["view_state"]
        self.active_category_id = snap["active_category_id"]
        self.current_index = snap["current_index"]
        self.selected_option = snap["selected_option"]
        self.answer_checked = snap["answer_checked"]
        self.last_result = snap["last_result"]
        self.session = snap["session"]
        self.session_quizzes = snap["session_quizzes"]
        self.blitz_rounds = snap["blitz_rounds"]
        self.blitz_user_choice = snap["blitz_user_choice"]
        self.pairs_rounds = snap["pairs_rounds"]
        self.pairs_selected_left = snap["pairs_selected_left"]
        self.pairs_matched = set(snap["pairs_matched"])
        self.pairs_failed_once = set(snap["pairs_failed_once"])
        self.pairs_feedback_error = snap["pairs_feedback_error"]
        self.detective_cases = snap["detective_cases"]
        self.detective_revealed_clues = snap["detective_revealed_clues"]
        self.detective_earned_points = snap["detective_earned_points"]

    def _switch_mode_tab(self, tab_id: str) -> None:
        if tab_id not in MODE_TABS_ORDER:
            return
        if tab_id == self.active_mode_tab:
            return

        self._tab_snapshots[self.active_mode_tab] = self._capture_current_tab_snapshot()
        self.active_mode_tab = tab_id

        if tab_id in self._tab_snapshots:
            self._apply_tab_snapshot(self._tab_snapshots[tab_id])
            self._build_ui()
            self._safe_update()
        else:
            if tab_id == "tests":
                self.session = quiz_service.create_session()
                self.session_quizzes = []
                self.active_category_id = "tournament"
                self.current_index = 0
                self.selected_option = None
                self.answer_checked = False
                self.last_result = None
                self.view_state = "categories"
                self._build_ui()
                self._safe_update()
            else:
                self.session = quiz_service.create_session()
                self._start_game(tab_id)

    # =========================================================================
    # ВЕРХНЯЯ ПАНЕЛЬ 4 ВКЛАДОК (КОМПАКТНАЯ 2x2 НА МОБИЛЬНЫХ, КРУПНАЯ НА ПК)
    # =========================================================================
    def _build_top_mode_tabs(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = lang == "ru"
        is_dark = tokens["is_dark"]
        is_mobile_tabs = self._get_width() < 640
        h_pad = self._page_h_padding(20)

        tab_specs = [
            {
                "id": "tests",
                "title": "Викторины и тесты" if is_ru else "Віктарыны і тэсты",
                "short_title": "Тесты" if is_ru else "Тэсты",
                "subtitle": "5 тем и эко-турнир" if is_ru else "5 тэм і эка-турнір",
                "icon": ft.Icons.SCHOOL,
                "accent": tokens["primary"],
            },
            {
                "id": "blitz",
                "title": "Красная книга / Обычный" if is_ru else "Чырвоная кніга / Звычайны",
                "short_title": "Блиц КК" if is_ru else "Бліц ЧК",
                "subtitle": "Блиц-отбор по фото" if is_ru else "Бліц-адбор па фота",
                "icon": ft.Icons.VERIFIED_USER,
                "accent": tokens["accent_crimson"],
            },
            {
                "id": "eco_pairs",
                "title": "Экологические пары" if is_ru else "Экалагічныя пары",
                "short_title": "Эко-пары" if is_ru else "Эка-пары",
                "subtitle": "Вид и его биотоп" if is_ru else "Від і яго біятоп",
                "icon": ft.Icons.HUB,
                "accent": tokens["accent_slate"],
            },
            {
                "id": "detective",
                "title": "Полевой детектив" if is_ru else "Палявы дэтэктыў",
                "short_title": "Детектив" if is_ru else "Дэтэктыў",
                "subtitle": "Поиск по 3 уликам" if is_ru else "Пошук па 3 доказах",
                "icon": ft.Icons.MANAGE_SEARCH,
                "accent": tokens["accent_amber"],
            },
        ]

        tab_controls: List[ft.Control] = []
        for spec in tab_specs:
            tid = spec["id"]
            is_sel = self.active_mode_tab == tid
            acc = spec["accent"]

            icon_box_bg = (
                ft.Colors.with_opacity(0.18, tokens["on_primary"])
                if is_sel
                else ft.Colors.with_opacity(0.13, acc)
            )
            icon_color = tokens["on_primary"] if is_sel else acc
            title_color = tokens["on_primary"] if is_sel else tokens["text_primary"]
            sub_color = (
                ft.Colors.with_opacity(0.84, tokens["on_primary"])
                if is_sel
                else tokens["text_secondary"]
            )

            if is_mobile_tabs:
                tab_card = ft.Container(
                    height=42,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    border_radius=Radius.BUTTON,
                    bgcolor=tokens["primary"] if is_sel else ft.Colors.TRANSPARENT,
                    border=ft.Border.all(
                        1,
                        tokens["primary"] if is_sel else ft.Colors.TRANSPARENT,
                    ),
                    animate=ft.Animation(160, ft.AnimationCurve.EASE_OUT),
                    ink=True,
                    on_click=lambda e, m=tid: self._switch_mode_tab(m),
                    content=ft.Row(
                        spacing=7,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=28,
                                height=28,
                                border_radius=7,
                                bgcolor=icon_box_bg,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(spec["icon"], size=16, color=icon_color),
                            ),
                            ft.Text(
                                spec["short_title"],
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=title_color,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                                expand=True,
                            ),
                        ],
                    ),
                )
            else:
                tab_card = ft.Container(
                    height=64,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    border_radius=Radius.BUTTON,
                    bgcolor=tokens["primary"] if is_sel else ft.Colors.TRANSPARENT,
                    border=ft.Border.all(
                        1,
                        tokens["primary"] if is_sel else ft.Colors.TRANSPARENT,
                    ),
                    animate=ft.Animation(160, ft.AnimationCurve.EASE_OUT),
                    ink=True,
                    on_click=lambda e, m=tid: self._switch_mode_tab(m),
                    content=ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=38,
                                height=38,
                                border_radius=9,
                                bgcolor=icon_box_bg,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(spec["icon"], size=20, color=icon_color),
                            ),
                            ft.Column(
                                spacing=1,
                                expand=True,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    ft.Text(
                                        spec["title"],
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=title_color,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        spec["subtitle"],
                                        size=11,
                                        color=sub_color,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                            ),
                        ],
                    ),
                )

            def _make_hover(ctrl: ft.Container, selected: bool):
                def _on_hover(e: ft.HoverEvent):
                    if selected:
                        return
                    hovered = e.data == "true"
                    ctrl.bgcolor = tokens["surface_elevated"] if hovered else ft.Colors.TRANSPARENT
                    ctrl.border = ft.Border.all(
                        1,
                        tokens["border_subtle"] if hovered else ft.Colors.TRANSPARENT,
                    )
                    try:
                        ctrl.update()
                    except RuntimeError:
                        pass

                return _on_hover

            tab_card.on_hover = _make_hover(tab_card, is_sel)

            tab_controls.append(
                ft.Container(
                    col={"xs": 6, "sm": 6, "lg": 3},
                    content=tab_card,
                )
            )

        bar_panel = ft.Container(
            padding=4 if is_mobile_tabs else 6,
            border_radius=12 if is_mobile_tabs else 14,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.ResponsiveRow(
                spacing=4 if is_mobile_tabs else 6,
                run_spacing=4 if is_mobile_tabs else 6,
                controls=tab_controls,
            ),
        )

        return ft.Container(
            padding=ft.Padding.only(
                left=h_pad,
                right=h_pad,
                top=8 if is_mobile_tabs else 16,
                bottom=4,
            ),
            alignment=ft.Alignment.CENTER,
            content=ft.Container(
                max_width=1080,
                content=bar_panel,
            ),
        )

    @staticmethod
    def _primary_button(
        label: str,
        icon: str,
        on_click,
        tokens: Dict[str, Any],
        disabled: bool = False,
        padding: Optional[ft.Padding] = None,
    ) -> ft.FilledButton:
        return ft.FilledButton(
            content=ft.Text(label, weight=ft.FontWeight.W_600),
            icon=icon,
            disabled=disabled,
            style=ft.ButtonStyle(
                bgcolor=tokens["primary"],
                color=tokens["on_primary"],
                padding=padding or ft.Padding.symmetric(horizontal=18, vertical=12),
                shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
            ),
            on_click=on_click,
        )

    @staticmethod
    def _tonal_button(
        label: str,
        icon: str,
        on_click,
        accent: str,
    ) -> ft.Container:
        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=14, vertical=9),
            border_radius=Radius.BUTTON,
            bgcolor=ft.Colors.with_opacity(0.12, accent),
            animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
            ink=True,
            on_click=on_click,
            content=ft.Row(
                tight=True,
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(icon, size=17, color=accent),
                    ft.Text(label, size=13, weight=ft.FontWeight.W_600, color=accent),
                ],
            ),
        )

    def _build_ui(self):
        lang = self.get_language()
        tokens = self._tokens()
        self.bgcolor = tokens["bg_canvas"]
        self._live_option_items = []
        self._live_submit_btn = None

        self._tabs_bar_slot.content = self._build_top_mode_tabs(lang, tokens)

        if self.view_state == "categories":
            screen = self._build_categories_hub(lang, tokens)
        elif self.view_state == "question":
            screen = self._build_question_flow(lang, tokens)
        elif self.view_state == "blitz":
            screen = self._build_blitz_flow(lang, tokens)
        elif self.view_state == "eco_pairs":
            screen = self._build_eco_pairs_flow(lang, tokens)
        elif self.view_state == "detective":
            screen = self._build_detective_flow(lang, tokens)
        else:
            screen = self._build_certificate_view(lang, tokens)

        self._switcher.content = screen

    # =========================================================================
    # ВКЛАДКА 1: ХАБ ТЕМАТИЧЕСКИХ ТЕСТОВ И ЭКО-ТУРНИРА
    # =========================================================================
    def _build_categories_hub(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = lang == "ru"
        is_dark = tokens["is_dark"]
        is_mobile = self._is_mobile()
        h_pad = self._page_h_padding(20)
        categories = quiz_service.get_categories(lang)

        tournament_cat = next((c for c in categories if c["id"] == "tournament"), None)
        thematic_cats = [c for c in categories if c["id"] != "tournament"]

        featured_card = ft.Container()
        if tournament_cat:
            banner_bg = tokens["primary_container"] if is_dark else tokens["primary"]
            banner_fg = tokens["text_primary"] if is_dark else tokens["on_primary"]
            banner_sub = tokens["text_secondary"] if is_dark else ft.Colors.with_opacity(0.85, tokens["on_primary"])

            featured_card = ft.Container(
                padding=ft.Padding.symmetric(
                    horizontal=16 if is_mobile else 24,
                    vertical=16 if is_mobile else 20,
                ),
                border_radius=Radius.BANNER,
                bgcolor=banner_bg,
                border=ft.Border.all(1, tokens["border_subtle"]) if is_dark else None,
                ink=True,
                on_click=lambda e, cid=tournament_cat["id"]: self._start_category(cid),
                content=ft.ResponsiveRow(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=14 if is_mobile else 16,
                    run_spacing=12,
                    controls=[
                        ft.Container(
                            col={"xs": 12, "md": 8},
                            content=ft.Row(
                                spacing=12 if is_mobile else 16,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Container(
                                        width=46 if is_mobile else 52,
                                        height=46 if is_mobile else 52,
                                        border_radius=23 if is_mobile else 26,
                                        bgcolor=tokens["accent_amber"],
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Icon(
                                            ft.Icons.MILITARY_TECH,
                                            color=tokens["text_primary"] if not is_dark else "#0A1A13",
                                            size=24 if is_mobile else 28,
                                        ),
                                    ),
                                    ft.Column(
                                        spacing=4,
                                        expand=True,
                                        controls=[
                                            ft.Row(
                                                spacing=8,
                                                wrap=True,
                                                run_spacing=4,
                                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                                controls=[
                                                    ft.Text(
                                                        tournament_cat["title"],
                                                        font_family=Fonts.SERIF,
                                                        size=18 if is_mobile else 20,
                                                        weight=ft.FontWeight.BOLD,
                                                        color=banner_fg,
                                                    ),
                                                    ft.Container(
                                                        padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                                                        border_radius=Radius.CHIP,
                                                        bgcolor=ft.Colors.with_opacity(0.16, banner_fg),
                                                        content=ft.Text(
                                                            tournament_cat["badge"],
                                                            size=11,
                                                            weight=ft.FontWeight.W_600,
                                                            color=banner_fg,
                                                        ),
                                                    ),
                                                ],
                                            ),
                                            ft.Text(
                                                tournament_cat["description"],
                                                size=12 if is_mobile else 13,
                                                color=banner_sub,
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ),
                        ft.Container(
                            col={"xs": 12, "md": 4},
                            alignment=ft.Alignment.CENTER_LEFT,
                            content=ft.FilledButton(
                                content=ft.Text(
                                    "Начать турнир" if is_ru else "Пачаць турнір",
                                    weight=ft.FontWeight.W_600,
                                ),
                                icon=ft.Icons.PLAY_ARROW,
                                style=ft.ButtonStyle(
                                    bgcolor=tokens["surface_card"],
                                    color=tokens["primary"],
                                    padding=ft.Padding.symmetric(horizontal=20, vertical=12),
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                ),
                                on_click=lambda e, cid=tournament_cat["id"]: self._start_category(cid),
                            ),
                        ),
                    ],
                ),
            )

        test_cards = [self._build_category_card(cat, is_ru, tokens) for cat in thematic_cats]
        tests_grid = ft.ResponsiveRow(
            spacing=14 if is_mobile else 18,
            run_spacing=14 if is_mobile else 18,
            controls=test_cards,
        )

        return self._bind_scroll_view(
            ft.ListView(
                expand=True,
                padding=ft.Padding.only(left=h_pad, right=h_pad, top=10, bottom=24),
                spacing=16 if is_mobile else 18,
                controls=[
                    ft.Container(
                        alignment=ft.Alignment.CENTER,
                        content=ft.Container(
                            max_width=1080,
                            content=ft.Column(
                                spacing=16 if is_mobile else 18,
                                controls=[
                                    featured_card,
                                    tests_grid,
                                ],
                            ),
                        ),
                    )
                ],
            )
        )

    def _build_category_card(
        self,
        cat: Dict[str, Any],
        is_ru: bool,
        tokens: Dict[str, Any],
    ) -> ft.Control:
        is_dark = tokens["is_dark"]
        is_mobile = self._is_mobile()
        accent = self._category_accent(cat["id"], tokens)
        material_icon = CATEGORY_ICONS.get(cat.get("icon", "HELP_OUTLINE"), ft.Icons.HELP_OUTLINE)
        on_launch = lambda e, cid=cat["id"]: self._start_category(cid)

        card_container = ft.Container(
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            animate=ft.Animation(120, ft.AnimationCurve.EASE_OUT),
            ink=True,
            on_click=on_launch,
            content=ft.Container(
                padding=15 if is_mobile else 18,
                border=ft.Border.only(left=ft.BorderSide(3, accent)),
                content=ft.Column(
                    spacing=10 if is_mobile else 12,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Container(
                                    width=42 if is_mobile else 44,
                                    height=42 if is_mobile else 44,
                                    border_radius=21 if is_mobile else 22,
                                    bgcolor=ft.Colors.with_opacity(0.12, accent),
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Icon(material_icon, color=accent, size=21 if is_mobile else 22),
                                ),
                                ft.Container(
                                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                    border_radius=Radius.CHIP,
                                    bgcolor=ft.Colors.with_opacity(0.12, accent),
                                    content=ft.Text(
                                        cat["badge"],
                                        size=11,
                                        weight=ft.FontWeight.W_600,
                                        color=tokens["text_primary"]
                                        if accent == tokens["accent_amber"] and not is_dark
                                        else accent,
                                    ),
                                ),
                            ],
                        ),
                        ft.Column(
                            spacing=3,
                            controls=[
                                ft.Text(
                                    cat["title"],
                                    font_family=Fonts.SERIF,
                                    size=17 if is_mobile else 18,
                                    weight=ft.FontWeight.W_600,
                                    color=tokens["text_primary"],
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Text(
                                    cat["subtitle"],
                                    size=12,
                                    weight=ft.FontWeight.W_500,
                                    color=tokens["text_secondary"],
                                ),
                            ],
                        ),
                        ft.Container(
                            height=None if is_mobile else 52,
                            content=ft.Text(
                                cat["description"],
                                size=13,
                                color=tokens["text_secondary"],
                                max_lines=3,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                        ),
                        self._tonal_button(
                            "Начать тест" if is_ru else "Пачаць тэст",
                            ft.Icons.PLAY_ARROW,
                            on_click=on_launch,
                            accent=accent,
                        ),
                    ],
                ),
            ),
        )

        def _on_hover(e: ft.HoverEvent):
            hovered = e.data == "true"
            card_container.border = get_card_border(is_dark, hovered=hovered)
            try:
                card_container.update()
            except RuntimeError:
                pass

        card_container.on_hover = _on_hover

        return ft.Container(
            col={"xs": 12, "sm": 6, "md": 6, "lg": 4},
            content=card_container,
        )

    @staticmethod
    def _normalize_image_src(media_url: Optional[str]) -> Optional[str]:
        if not media_url or not isinstance(media_url, str):
            return None
        lower = media_url.lower()
        if lower.endswith((".mp3", ".wav", ".ogg")):
            return None
        if media_url.startswith("assets/"):
            return "/" + media_url[len("assets/") :]
        return media_url

    # =========================================================================
    # ВКЛАДКА 2: «КРАСНАЯ КНИГА ИЛИ ОБЫЧНЫЙ ВИД?» (БЛИЦ)
    # =========================================================================
    def _build_blitz_flow(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = lang == "ru"
        is_dark = tokens["is_dark"]
        is_mobile = self._is_mobile()
        h_pad = self._page_h_padding(20)
        card_pad = self._card_padding(22)

        if not self.blitz_rounds or self.current_index >= len(self.blitz_rounds):
            self.view_state = "certificate"
            return self._build_certificate_view(lang, tokens)

        item = self.blitz_rounds[self.current_index]
        total_r = len(self.blitz_rounds)
        sp_name = item["name_be"] if lang == "be" else item["name_ru"]
        media_src = self._normalize_image_src(item.get("image_url"))
        img_h = 200 if is_mobile else 240

        top_bar = self._build_question_header(lang, is_ru, tokens, is_standalone_game=True)
        progress_block = self._build_segmented_progress(total_r, is_ru, tokens)

        photo_frame = ft.Container(
            padding=8,
            border_radius=Radius.CARD,
            bgcolor=tokens["bg_canvas"],
            border=ft.Border.all(1, tokens["border_subtle"]),
            content=ft.Container(
                height=img_h,
                width=float("inf"),
                border_radius=Radius.PHOTO,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                alignment=ft.Alignment.CENTER,
                content=ft.Image(
                    src=media_src or "",
                    height=img_h,
                    width=float("inf"),
                    fit="contain",
                    cache_width=640,
                    error_content=ft.Container(
                        height=img_h,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Icon(ft.Icons.ECO, size=42, color=tokens["primary"]),
                    ),
                ),
            ),
        )

        specimen_card = ft.Container(
            padding=card_pad,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.Column(
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                        border_radius=Radius.CHIP,
                        bgcolor=ft.Colors.with_opacity(0.12, tokens["accent_crimson"]),
                        content=ft.Row(
                            tight=not is_mobile,
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Icon(ft.Icons.VERIFIED_USER, size=15, color=tokens["accent_crimson"]),
                                ft.Text(
                                    "Определите охранный статус вида в Беларуси"
                                    if is_ru
                                    else "Вызначце ахоўны статус віду ў Беларусі",
                                    size=12,
                                    weight=ft.FontWeight.W_600,
                                    color=tokens["accent_crimson"],
                                    expand=is_mobile,
                                ),
                            ],
                        ),
                    ),
                    photo_frame,
                    ft.Column(
                        spacing=2,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text(
                                sp_name,
                                font_family=Fonts.SERIF,
                                size=19 if is_mobile else 22,
                                weight=ft.FontWeight.BOLD,
                                color=tokens["text_primary"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Text(
                                item.get("name_lat", ""),
                                font_family=Fonts.SERIF,
                                italic=True,
                                size=13 if is_mobile else 14,
                                color=tokens["text_secondary"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                    ),
                ],
            ),
        )

        def _build_decision_btn(choice_redbook: bool, title: str, subtitle: str, icon: str) -> ft.Control:
            actual_rb = bool(item["is_redbook"])
            bg = tokens["surface_card"]
            b_col = tokens["border_subtle"]
            b_w = 1.0
            ic_col = tokens["accent_crimson"] if choice_redbook else tokens["primary"]
            fg = tokens["text_primary"]
            status_icon = None

            if self.answer_checked:
                if choice_redbook == actual_rb:
                    ok_col = tokens["cat_iv"]
                    bg = ft.Colors.with_opacity(0.14, ok_col)
                    b_col = ok_col
                    b_w = 1.5
                    ic_col = ok_col
                    status_icon = ft.Icon(ft.Icons.CHECK_CIRCLE, color=ok_col, size=22)
                elif self.blitz_user_choice == choice_redbook:
                    err_col = tokens["accent_crimson"]
                    bg = ft.Colors.with_opacity(0.14, err_col)
                    b_col = err_col
                    b_w = 1.5
                    ic_col = err_col
                    status_icon = ft.Icon(ft.Icons.CANCEL, color=err_col, size=22)
                else:
                    fg = tokens["text_secondary"]

            return ft.Container(
                col={"xs": 12, "sm": 6},
                content=ft.Container(
                    padding=14 if is_mobile else 16,
                    border_radius=Radius.CARD,
                    bgcolor=bg,
                    border=ft.Border.all(b_w, b_col),
                    ink=not self.answer_checked,
                    on_click=(lambda e, c=choice_redbook: self._answer_blitz(c)) if not self.answer_checked else None,
                    content=ft.Row(
                        spacing=12,
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Row(
                                spacing=12,
                                expand=True,
                                controls=[
                                    ft.Container(
                                        width=40 if is_mobile else 42,
                                        height=40 if is_mobile else 42,
                                        border_radius=20 if is_mobile else 21,
                                        bgcolor=ft.Colors.with_opacity(0.12, ic_col),
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Icon(icon, color=ic_col, size=21 if is_mobile else 22),
                                    ),
                                    ft.Column(
                                        spacing=2,
                                        expand=True,
                                        controls=[
                                            ft.Text(title, size=14 if is_mobile else 15, weight=ft.FontWeight.W_600, color=fg),
                                            ft.Text(subtitle, size=12, color=tokens["text_secondary"]),
                                        ],
                                    ),
                                ],
                            ),
                            status_icon if status_icon else ft.Container(),
                        ],
                    ),
                ),
            )

        decision_row = ft.ResponsiveRow(
            spacing=12,
            run_spacing=12,
            controls=[
                _build_decision_btn(
                    True,
                    "В Красной книге РБ" if is_ru else "У Чырвонай кнізе РБ",
                    "Редкий охраняемый вид" if is_ru else "Рэдкі ахоўны від",
                    ft.Icons.SHIELD,
                ),
                _build_decision_btn(
                    False,
                    "Обычный вид" if is_ru else "Звычайны від",
                    "Не требует особой охраны" if is_ru else "Не патрабуе аховы ЧК",
                    ft.Icons.ECO,
                ),
            ],
        )

        if self.answer_checked and self.last_result is not None:
            self.last_result["explanation"] = item["explanation_be"] if lang == "be" else item["explanation_ru"]

        explanation_card = self._build_explanation_card("photo", None, is_ru, tokens)
        next_controls: List[ft.Control] = []
        if self.answer_checked:
            is_last = self.current_index + 1 >= total_r
            next_controls.append(
                ft.Row(
                    alignment=ft.MainAxisAlignment.END,
                    controls=[
                        self._primary_button(
                            ("Завершить и получить сертификат" if is_ru else "Завяршыць і атрымаць сертыфікат")
                            if is_last
                            else ("Следующий вид" if is_ru else "Наступны від"),
                            ft.Icons.WORKSPACE_PREMIUM if is_last else ft.Icons.ARROW_FORWARD,
                            on_click=self._next_blitz_round,
                            tokens=tokens,
                        )
                    ],
                )
            )

        return ft.ListView(
            expand=True,
            padding=ft.Padding.only(left=h_pad, right=h_pad, top=10, bottom=24),
            spacing=14 if is_mobile else 16,
            controls=[
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    content=ft.Container(
                        max_width=820,
                        content=ft.Column(
                            spacing=14 if is_mobile else 16,
                            controls=[
                                top_bar,
                                progress_block,
                                specimen_card,
                                decision_row,
                                explanation_card,
                                *next_controls,
                            ],
                        ),
                    ),
                )
            ],
        )

    # =========================================================================
    # ВКЛАДКА 3: «ЭКОЛОГИЧЕСКИЕ ПАРЫ: ВИД И БИОТОП»
    # =========================================================================
    def _build_eco_pairs_flow(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = lang == "ru"
        is_dark = tokens["is_dark"]
        is_mobile = self._is_mobile()
        h_pad = self._page_h_padding(20)

        if not self.pairs_rounds or self.current_index >= len(self.pairs_rounds):
            self.view_state = "certificate"
            return self._build_certificate_view(lang, tokens)

        current_round = self.pairs_rounds[self.current_index]
        total_rounds = len(self.pairs_rounds)
        left_items = current_round["left_items"]
        right_items = current_round["right_items"]
        round_complete = len(self.pairs_matched) >= len(left_items)

        top_bar = self._build_question_header(lang, is_ru, tokens, is_standalone_game=True)
        progress_block = self._build_segmented_progress(total_rounds, is_ru, tokens)

        instruction_banner = ft.Container(
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            border_radius=Radius.INPUT,
            bgcolor=tokens["warn_bg"] if self.pairs_feedback_error else tokens["surface_card"],
            border=ft.Border.all(
                1,
                tokens["warn_border"] if self.pairs_feedback_error else tokens["border_subtle"],
            ),
            content=ft.Row(
                spacing=8,
                controls=[
                    ft.Icon(
                        ft.Icons.INFO_OUTLINE if self.pairs_feedback_error else ft.Icons.HUB,
                        size=18,
                        color=tokens["warn_text"] if self.pairs_feedback_error else tokens["primary"],
                    ),
                    ft.Text(
                        (
                            "Не та экосистема! Подумайте, к какому биотопу приспособлен выбранный вид."
                            if is_ru
                            else "Не тая экасістэма! Падумайце, да якога біятопу прыстасаваны выбраны від."
                        )
                        if self.pairs_feedback_error
                        else (
                            (
                                "Выберите редкий вид выше, затем нажмите на его биотоп ниже."
                                if is_mobile
                                else "Выберите редкий вид слева, затем кликните на его природный биотоп справа."
                            )
                            if is_ru
                            else (
                                "Абярыце рэдкі від вышэй, затым націсніце на яго біятоп ніжэй."
                                if is_mobile
                                else "Абярыце рэдкі від злева, затым клікніце на яго прыродны біятоп справа."
                            )
                        ),
                        size=12,
                        weight=ft.FontWeight.W_500,
                        color=tokens["warn_text"] if self.pairs_feedback_error else tokens["text_secondary"],
                        expand=True,
                    ),
                ],
            ),
        )

        left_cards: List[ft.Control] = []
        for l_item in left_items:
            pid = l_item["pair_id"]
            is_matched = pid in self.pairs_matched
            is_sel = (self.pairs_selected_left == pid) and not is_matched
            name_disp = l_item["name_be"] if lang == "be" else l_item["name_ru"]
            cat_style = get_category_style(l_item["category"], is_dark)

            if is_matched:
                bg = ft.Colors.with_opacity(0.14, tokens["cat_iv"])
                b_col = tokens["cat_iv"]
                b_w = 1.5
            elif is_sel:
                bg = tokens["primary_container"]
                b_col = tokens["primary"]
                b_w = 2.0
            else:
                bg = tokens["surface_card"]
                b_col = tokens["border_subtle"]
                b_w = 1.0

            left_cards.append(
                ft.Container(
                    height=None if is_mobile else 88,
                    padding=10,
                    border_radius=Radius.CARD,
                    bgcolor=bg,
                    border=ft.Border.all(b_w, b_col),
                    ink=not is_matched,
                    on_click=(lambda e, p=pid: self._select_left_pair(p)) if not is_matched else None,
                    content=ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=52 if is_mobile else 54,
                                height=52 if is_mobile else 54,
                                border_radius=Radius.PHOTO,
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                border=ft.Border.all(1, tokens["border_subtle"]),
                                content=ft.Image(src=l_item["image_url"], fit="cover", cache_width=120),
                            ),
                            ft.Column(
                                spacing=2,
                                expand=True,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    ft.Text(
                                        name_disp,
                                        size=13 if is_mobile else 14,
                                        weight=ft.FontWeight.W_600,
                                        color=tokens["text_primary"],
                                        max_lines=2 if is_mobile else 1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        l_item["name_lat"],
                                        size=11,
                                        italic=True,
                                        color=tokens["text_secondary"],
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                            ),
                            (
                                ft.Icon(ft.Icons.CHECK_CIRCLE, color=tokens["cat_iv"], size=20)
                                if is_matched
                                else ft.Container(
                                    padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                    border_radius=Radius.CHIP,
                                    bgcolor=cat_style["solid"],
                                    content=ft.Text(
                                        l_item["category"],
                                        size=10,
                                        weight=ft.FontWeight.BOLD,
                                        color=cat_style["on_solid"],
                                    ),
                                )
                            ),
                        ],
                    ),
                )
            )

        right_cards: List[ft.Control] = []
        for r_item in right_items:
            pid = r_item["pair_id"]
            is_matched = pid in self.pairs_matched
            b_title = r_item["title_be"] if lang == "be" else r_item["title_ru"]
            b_desc = r_item["desc_be"] if lang == "be" else r_item["desc_ru"]

            if is_matched:
                bg = ft.Colors.with_opacity(0.14, tokens["cat_iv"])
                b_col = tokens["cat_iv"]
                b_w = 1.5
            else:
                bg = tokens["surface_card"]
                b_col = tokens["primary"] if self.pairs_selected_left else tokens["border_subtle"]
                b_w = 1.0

            right_cards.append(
                ft.Container(
                    height=None if is_mobile else 88,
                    padding=12,
                    border_radius=Radius.CARD,
                    bgcolor=bg,
                    border=ft.Border.all(b_w, b_col),
                    ink=not is_matched,
                    on_click=(lambda e, p=pid: self._try_match_eco_pair(p)) if not is_matched else None,
                    content=ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=34,
                                height=34,
                                border_radius=17,
                                bgcolor=ft.Colors.with_opacity(
                                    0.14,
                                    tokens["cat_iv"] if is_matched else tokens["primary"],
                                ),
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(
                                    ft.Icons.CHECK if is_matched else ft.Icons.PARK,
                                    size=17,
                                    color=tokens["cat_iv"] if is_matched else tokens["primary"],
                                ),
                            ),
                            ft.Column(
                                spacing=2,
                                expand=True,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    ft.Text(
                                        b_title,
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=tokens["text_primary"],
                                        max_lines=2,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        b_desc,
                                        size=12,
                                        color=tokens["text_secondary"],
                                        max_lines=3 if is_mobile else 2,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )

        board = ft.ResponsiveRow(
            spacing=14,
            run_spacing=14,
            controls=[
                ft.Container(
                    col={"xs": 12, "md": 5},
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text(
                                "Редкие виды" if is_ru else "Рэдкія віды",
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=tokens["text_secondary"],
                            ),
                            *left_cards,
                        ],
                    ),
                ),
                ft.Container(
                    col={"xs": 12, "md": 7},
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text(
                                "Природные биотопы и ООПТ" if is_ru else "Прыродныя біятопы і ААПТ",
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=tokens["text_secondary"],
                            ),
                            *right_cards,
                        ],
                    ),
                ),
            ],
        )

        footer_controls: List[ft.Control] = []
        if round_complete:
            passport_chips = []
            if self.on_select_species:
                for l_item in left_items:
                    nm = l_item["name_be"] if lang == "be" else l_item["name_ru"]
                    passport_chips.append(
                        ft.OutlinedButton(
                            content=ft.Text(nm, size=12),
                            icon=ft.Icons.AUTO_STORIES,
                            style=ft.ButtonStyle(
                                color=tokens["primary"],
                                side=ft.BorderSide(1, tokens["border_subtle"]),
                                shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                            ),
                            on_click=lambda e, sid=l_item["species_id"]: self._open_species(sid),
                        )
                    )

            is_last_round = self.current_index + 1 >= total_rounds
            footer_controls.append(
                ft.Container(
                    padding=16,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=ft.Border.only(left=ft.BorderSide(4, tokens["cat_iv"])),
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Text(
                                "Все экологические пары раунда успешно соединены!"
                                if is_ru
                                else "Усе экалагічныя пары раўнда паспяхова злучаны!",
                                size=14,
                                weight=ft.FontWeight.W_600,
                                color=tokens["cat_iv"],
                            ),
                            *(
                                [ft.Row(wrap=True, spacing=8, run_spacing=8, controls=passport_chips)]
                                if passport_chips
                                else []
                            ),
                            ft.Row(
                                alignment=ft.MainAxisAlignment.END,
                                controls=[
                                    self._primary_button(
                                        ("Завершить и получить сертификат" if is_ru else "Завяршыць і атрымаць сертыфікат")
                                        if is_last_round
                                        else ("Следующий раунд" if is_ru else "Наступны раўнд"),
                                        ft.Icons.WORKSPACE_PREMIUM if is_last_round else ft.Icons.ARROW_FORWARD,
                                        on_click=self._next_eco_pairs_round,
                                        tokens=tokens,
                                    )
                                ],
                            ),
                        ],
                    ),
                )
            )

        return ft.ListView(
            expand=True,
            padding=ft.Padding.only(left=h_pad, right=h_pad, top=10, bottom=24),
            spacing=14 if is_mobile else 16,
            controls=[
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    content=ft.Container(
                        max_width=1020,
                        content=ft.Column(
                            spacing=14 if is_mobile else 16,
                            controls=[
                                top_bar,
                                progress_block,
                                instruction_banner,
                                board,
                                *footer_controls,
                            ],
                        ),
                    ),
                )
            ],
        )

    # =========================================================================
    # ВКЛАДКА 4: «ПОЛЕВОЙ ДЕТЕКТИВ: УЗНАЙ ВИД ПО 3 УЛИКАМ»
    # =========================================================================
    def _build_detective_flow(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = lang == "ru"
        is_dark = tokens["is_dark"]
        is_mobile = self._is_mobile()
        h_pad = self._page_h_padding(20)
        card_pad = self._card_padding(20)

        if not self.detective_cases or self.current_index >= len(self.detective_cases):
            self.view_state = "certificate"
            return self._build_certificate_view(lang, tokens)

        case = self.detective_cases[self.current_index]
        total_cases = len(self.detective_cases)
        clues = case["clues_be"] if lang == "be" else case["clues_ru"]
        stake_points = max(1, 4 - self.detective_revealed_clues)
        shown_clues_count = 3 if self.answer_checked else self.detective_revealed_clues

        top_bar = self._build_question_header(lang, is_ru, tokens, is_standalone_game=True)
        progress_block = self._build_segmented_progress(total_cases, is_ru, tokens)

        clue_titles = (
            [
                "Улика №1 • Ареал, статус и сезонность",
                "Улика №2 • Биотоп и полевые признаки",
                "Улика №3 • Фотодоказательство и двойники",
            ]
            if is_ru
            else [
                "Доказ №1 • Арэал, статус і сезоннасць",
                "Доказ №2 • Біятоп і палявыя прыкметы",
                "Доказ №3 • Фотадоказ і двайнікі",
            ]
        )

        clue_cards: List[ft.Control] = []
        for c_idx in range(3):
            is_open = c_idx < shown_clues_count
            if is_open:
                extra_photo: List[ft.Control] = []
                if c_idx == 2 and case.get("image_url"):
                    img_h = 180 if is_mobile else 200
                    extra_photo.append(
                        ft.Container(
                            height=img_h,
                            width=float("inf"),
                            border_radius=Radius.PHOTO,
                            clip_behavior=ft.ClipBehavior.HARD_EDGE,
                            border=ft.Border.all(1, tokens["border_subtle"]),
                            bgcolor=tokens["bg_canvas"],
                            alignment=ft.Alignment.CENTER,
                            content=ft.Image(
                                src=case["image_url"],
                                height=img_h,
                                fit="contain",
                                cache_width=600,
                            ),
                        )
                    )
                clue_cards.append(
                    ft.Container(
                        padding=14,
                        border_radius=Radius.CARD,
                        bgcolor=tokens["surface_elevated"],
                        border=ft.Border.only(left=ft.BorderSide(3, tokens["accent_amber"])),
                        content=ft.Column(
                            spacing=8,
                            controls=[
                                ft.Row(
                                    spacing=6,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    controls=[
                                        ft.Icon(ft.Icons.LOCK_OPEN, size=16, color=tokens["accent_amber"]),
                                        ft.Text(
                                            clue_titles[c_idx],
                                            size=12,
                                            weight=ft.FontWeight.W_600,
                                            color=tokens["accent_amber"] if is_dark else tokens["text_primary"],
                                            expand=True,
                                        ),
                                    ],
                                ),
                                *extra_photo,
                                ft.Text(clues[c_idx], size=13, color=tokens["text_primary"]),
                            ],
                        ),
                    )
                )
            else:
                next_cost_pts = max(1, 3 - c_idx)
                can_open_now = (c_idx == self.detective_revealed_clues) and not self.answer_checked
                locked_controls: List[ft.Control] = [
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.LOCK_OUTLINE, size=17, color=tokens["text_secondary"]),
                            ft.Text(
                                clue_titles[c_idx],
                                size=13,
                                weight=ft.FontWeight.W_500,
                                color=tokens["text_secondary"],
                                expand=True,
                            ),
                        ],
                    )
                ]
                if can_open_now:
                    locked_controls.append(
                        ft.OutlinedButton(
                            content=ft.Text(
                                f"Открыть улику (ставка: {next_cost_pts} б.)"
                                if is_ru
                                else f"Адкрыць доказ (стаўка: {next_cost_pts} б.)",
                                size=12,
                            ),
                            icon=ft.Icons.SEARCH,
                            style=ft.ButtonStyle(
                                color=tokens["primary"],
                                side=ft.BorderSide(1, tokens["primary"]),
                                shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                            ),
                            on_click=self._reveal_next_clue,
                        )
                    )
                clue_cards.append(
                    ft.Container(
                        padding=14,
                        border_radius=Radius.CARD,
                        bgcolor=tokens["bg_canvas"],
                        border=ft.Border.all(1, tokens["border_subtle"]),
                        content=ft.Column(spacing=8, controls=locked_controls)
                        if (is_mobile and can_open_now)
                        else ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=10,
                            controls=[
                                ft.Container(expand=True, content=locked_controls[0]),
                                *(locked_controls[1:]),
                            ],
                        ),
                    )
                )

        dossier_card = ft.Container(
            padding=card_pad,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        wrap=True,
                        spacing=8,
                        run_spacing=6,
                        controls=[
                            ft.Text(
                                "Полевое досье объекта" if is_ru else "Палявое дасье аб'екта",
                                font_family=Fonts.SERIF,
                                size=17 if is_mobile else 18,
                                weight=ft.FontWeight.W_600,
                                color=tokens["text_primary"],
                            ),
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                                border_radius=Radius.CHIP,
                                bgcolor=ft.Colors.with_opacity(0.16, tokens["accent_amber"]),
                                content=ft.Text(
                                    (f"На кону: {stake_points} балла" if stake_points > 1 else "На кону: 1 балл")
                                    if is_ru
                                    else f"На кану: {stake_points} б.",
                                    size=12,
                                    weight=ft.FontWeight.BOLD,
                                    color=tokens["text_primary"] if not is_dark else tokens["accent_amber"],
                                ),
                            ),
                        ],
                    ),
                    *clue_cards,
                ],
            ),
        )

        options_col = self._build_options_column(case, lang, tokens)

        if self.answer_checked and self.last_result is not None:
            base_exp = case["explanation_be"] if lang == "be" else case["explanation_ru"]
            if self.last_result.get("is_correct"):
                pts_txt = (
                    f"Начислено баллов: +{self.detective_earned_points}. "
                    if is_ru
                    else f"Налічана балаў: +{self.detective_earned_points}. "
                )
                self.last_result["explanation"] = pts_txt + base_exp
            else:
                self.last_result["explanation"] = base_exp

        explanation_card = self._build_explanation_card("photo", None, is_ru, tokens)

        is_last = self.current_index + 1 >= total_cases
        if not self.answer_checked:
            action_btn = self._primary_button(
                "Вынести вердикт" if is_ru else "Вынесці вердыкт",
                ft.Icons.GAVEL,
                on_click=self._handle_detective_action,
                tokens=tokens,
                disabled=(self.selected_option is None),
            )
            self._live_submit_btn = action_btn
        else:
            action_btn = self._primary_button(
                ("Завершить и получить сертификат" if is_ru else "Завяршыць і атрымаць сертыфікат")
                if is_last
                else ("Следующее дело" if is_ru else "Наступная справа"),
                ft.Icons.WORKSPACE_PREMIUM if is_last else ft.Icons.ARROW_FORWARD,
                on_click=self._handle_detective_action,
                tokens=tokens,
            )

        return ft.ListView(
            expand=True,
            padding=ft.Padding.only(left=h_pad, right=h_pad, top=10, bottom=24),
            spacing=14 if is_mobile else 16,
            controls=[
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    content=ft.Container(
                        max_width=820,
                        content=ft.Column(
                            spacing=14 if is_mobile else 16,
                            controls=[
                                top_bar,
                                progress_block,
                                dossier_card,
                                options_col,
                                explanation_card,
                                ft.Row(alignment=ft.MainAxisAlignment.END, controls=[action_btn]),
                            ],
                        ),
                    ),
                )
            ],
        )

    # =========================================================================
    # ПРОХОЖДЕНИЕ КЛАССИЧЕСКОГО ТЕСТА (ВНУТРИ ВКЛАДКИ «ТЕСТЫ»)
    # =========================================================================
    def _build_question_flow(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = lang == "ru"
        is_mobile = self._is_mobile()
        h_pad = self._page_h_padding(20)

        if not self.session_quizzes or self.current_index >= len(self.session_quizzes):
            self.view_state = "certificate"
            return self._build_certificate_view(lang, tokens)

        current_quiz = self.session_quizzes[self.current_index]
        if self.answer_checked and self.last_result is not None:
            self.last_result["explanation"] = (
                current_quiz["explanation_be"] if lang == "be" else current_quiz["explanation_ru"]
            )
        total_q = len(self.session_quizzes)
        quiz_type = current_quiz.get("quiz_type", "general")
        media_src = self._normalize_image_src(current_quiz.get("media_url"))

        top_bar = self._build_question_header(lang, is_ru, tokens, is_standalone_game=False)
        progress_block = self._build_segmented_progress(total_q, is_ru, tokens)
        question_card = self._build_question_card(current_quiz, quiz_type, media_src, lang, is_ru, tokens)
        options_col = self._build_options_column(current_quiz, lang, tokens)
        explanation_card = self._build_explanation_card(quiz_type, media_src, is_ru, tokens)
        action_btn = self._build_question_action_btn(total_q, is_ru, tokens)

        return ft.ListView(
            expand=True,
            padding=ft.Padding.only(left=h_pad, right=h_pad, top=10, bottom=24),
            spacing=14 if is_mobile else 16,
            controls=[
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    content=ft.Container(
                        max_width=820,
                        content=ft.Column(
                            spacing=14 if is_mobile else 16,
                            controls=[
                                top_bar,
                                progress_block,
                                question_card,
                                options_col,
                                explanation_card,
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.END,
                                    controls=[action_btn],
                                ),
                            ],
                        ),
                    ),
                )
            ],
        )

    def _build_question_header(
        self,
        lang: str,
        is_ru: bool,
        tokens: Dict[str, Any],
        is_standalone_game: bool = False,
    ) -> ft.Control:
        all_modes = quiz_service.get_games(lang) + quiz_service.get_categories(lang)
        active_cat = next((c for c in all_modes if c["id"] == self.active_category_id), None)
        cat_title = active_cat["title"] if active_cat else ("Викторина" if is_ru else "Віктарына")
        cat_accent = self._category_accent(self.active_category_id, tokens)

        if is_standalone_game:
            left_action = ft.TextButton(
                content=ft.Text("Начать заново" if is_ru else "Пачаць нанова", weight=ft.FontWeight.W_600),
                icon=ft.Icons.REFRESH,
                style=ft.ButtonStyle(color=tokens["primary"]),
                on_click=self._restart_current_category,
            )
        else:
            left_action = ft.TextButton(
                content=ft.Text("К списку тестов" if is_ru else "Да спісу тэстаў", weight=ft.FontWeight.W_600),
                icon=ft.Icons.ARROW_BACK,
                style=ft.ButtonStyle(color=tokens["primary"]),
                on_click=self._return_to_categories,
            )

        return ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
            spacing=8,
            run_spacing=6,
            controls=[
                ft.Row(
                    spacing=8,
                    tight=True,
                    wrap=True,
                    run_spacing=6,
                    controls=[
                        ft.Container(
                            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                            border_radius=Radius.CHIP,
                            bgcolor=ft.Colors.with_opacity(0.14, cat_accent),
                            content=ft.Text(
                                cat_title,
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=tokens["text_primary"]
                                if cat_accent == tokens["accent_amber"] and not tokens["is_dark"]
                                else cat_accent,
                            ),
                        ),
                        left_action,
                    ],
                ),
                ft.Row(
                    spacing=8,
                    tight=True,
                    controls=[
                        ft.Container(
                            visible=(self.session.current_streak > 1),
                            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                            border_radius=Radius.CHIP,
                            bgcolor=ft.Colors.with_opacity(0.16, tokens["accent_amber"]),
                            content=ft.Row(
                                spacing=4,
                                tight=True,
                                controls=[
                                    ft.Icon(ft.Icons.BOLT, size=15, color=tokens["accent_amber"]),
                                    ft.Text(
                                        f"Серия: {self.session.current_streak}"
                                        if is_ru
                                        else f"Серыя: {self.session.current_streak}",
                                        size=11,
                                        weight=ft.FontWeight.BOLD,
                                        color=tokens["text_primary"]
                                        if not tokens["is_dark"]
                                        else tokens["accent_amber"],
                                    ),
                                ],
                            ),
                        ),
                        ft.Container(
                            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                            border_radius=Radius.CHIP,
                            bgcolor=tokens["primary_container"],
                            content=ft.Row(
                                spacing=4,
                                tight=True,
                                controls=[
                                    ft.Icon(ft.Icons.CHECK, size=15, color=tokens["primary"]),
                                    ft.Text(
                                        f"Баллы: {self.session.current_score}"
                                        if is_ru
                                        else f"Балы: {self.session.current_score}",
                                        size=11,
                                        weight=ft.FontWeight.BOLD,
                                        color=tokens["primary"],
                                    ),
                                ],
                            ),
                        ),
                    ],
                ),
            ],
        )

    def _build_segmented_progress(self, total_q: int, is_ru: bool, tokens: Dict[str, Any]) -> ft.Control:
        segments = []
        for idx in range(total_q):
            is_done_or_current = idx <= self.current_index
            segments.append(
                ft.Container(
                    expand=True,
                    height=6,
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["primary"] if is_done_or_current else tokens["border_subtle"],
                    animate=ft.Animation(260, ft.AnimationCurve.EASE_IN_OUT),
                )
            )

        progress_pct = int(((self.current_index + 1) / max(total_q, 1)) * 100)
        if self.view_state in ("blitz", "eco_pairs"):
            step_word = "Раунд" if is_ru else "Раўнд"
        elif self.view_state == "detective":
            step_word = "Дело" if is_ru else "Справа"
        else:
            step_word = "Вопрос" if is_ru else "Пытанне"

        of_word = "из" if is_ru else "з"
        return ft.Column(
            spacing=6,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(
                            f"{step_word} {self.current_index + 1} {of_word} {total_q}",
                            size=12,
                            weight=ft.FontWeight.W_600,
                            color=tokens["text_secondary"],
                        ),
                        ft.Text(
                            f"{progress_pct}%",
                            size=12,
                            weight=ft.FontWeight.W_600,
                            color=tokens["primary"],
                        ),
                    ],
                ),
                ft.Row(spacing=4, controls=segments),
            ],
        )

    def _build_question_card(
        self,
        current_quiz: Dict[str, Any],
        quiz_type: str,
        media_src: Optional[str],
        lang: str,
        is_ru: bool,
        tokens: Dict[str, Any],
    ) -> ft.Control:
        is_dark = tokens["is_dark"]
        is_mobile = self._is_mobile()
        card_pad = self._card_padding(22)
        img_h = 195 if is_mobile else 230
        q_text = current_quiz["question_be"] if lang == "be" else current_quiz["question_ru"]
        question_media_controls: List[ft.Control] = []

        if quiz_type == "photo" and media_src:
            question_media_controls.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                    border_radius=Radius.CHIP,
                    bgcolor=ft.Colors.with_opacity(0.14, tokens["accent_slate"]),
                    content=ft.Row(
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        tight=not is_mobile,
                        controls=[
                            ft.Icon(ft.Icons.PHOTO_CAMERA, size=15, color=tokens["accent_slate"]),
                            ft.Text(
                                "Фото-определитель: узнайте вид по изображению"
                                if is_ru
                                else "Фота-азначнік: пазнайце від па выяве",
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=tokens["accent_slate"],
                                expand=is_mobile,
                            ),
                        ],
                    ),
                )
            )
            question_media_controls.append(
                ft.Container(
                    padding=8,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["bg_canvas"],
                    border=ft.Border.all(1, tokens["border_subtle"]),
                    content=ft.Container(
                        height=img_h,
                        width=float("inf"),
                        border_radius=Radius.PHOTO,
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Image(
                            src=media_src,
                            height=img_h,
                            width=float("inf"),
                            fit="contain",
                            cache_width=640,
                            error_content=ft.Container(
                                height=img_h,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Column(
                                    alignment=ft.MainAxisAlignment.CENTER,
                                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                    spacing=6,
                                    controls=[
                                        ft.Icon(ft.Icons.IMAGE_NOT_SUPPORTED, size=36, color=tokens["text_secondary"]),
                                        ft.Text(
                                            "Изображение временно недоступно"
                                            if is_ru
                                            else "Выява часова недаступная",
                                            size=12,
                                            color=tokens["text_secondary"],
                                        ),
                                    ],
                                ),
                            ),
                        ),
                    ),
                )
            )

        return ft.Container(
            padding=card_pad,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            border_radius=Radius.CARD,
            content=ft.Column(
                spacing=14,
                controls=[
                    *question_media_controls,
                    ft.Text(
                        q_text,
                        font_family=Fonts.SERIF,
                        size=16 if is_mobile else 18,
                        weight=ft.FontWeight.W_600,
                        color=tokens["text_primary"],
                    ),
                ],
            ),
        )

    def _build_options_column(self, current_quiz: Dict[str, Any], lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_dark = tokens["is_dark"]
        is_mobile = self._is_mobile()
        options = current_quiz["options_be"] if lang == "be" else current_quiz["options_ru"]
        option_letters = ["A", "B", "C", "D"]
        option_buttons: List[ft.Control] = []
        self._live_option_items = []
        on_badge_fg = "#0F1613" if is_dark else ft.Colors.WHITE

        for i, opt_text in enumerate(options):
            is_selected = self.selected_option == i
            letter = option_letters[i] if i < len(option_letters) else str(i + 1)

            btn_bg = tokens["surface_card"]
            border_color = tokens["border_subtle"]
            border_width = 1.0
            text_color = tokens["text_primary"]
            letter_bg = tokens["bg_canvas"]
            letter_fg = tokens["text_secondary"]
            trailing_icon = None

            if not self.answer_checked:
                if is_selected:
                    btn_bg = tokens["primary_container"]
                    border_color = tokens["primary"]
                    border_width = 1.5
                    letter_bg = tokens["primary"]
                    letter_fg = tokens["on_primary"]
            else:
                correct_idx = current_quiz["correct_index"]
                if i == correct_idx:
                    ok_color = tokens["cat_iv"]
                    btn_bg = ft.Colors.with_opacity(0.14, ok_color)
                    border_color = ok_color
                    border_width = 1.5
                    letter_bg = ok_color
                    letter_fg = on_badge_fg
                    trailing_icon = ft.Icon(ft.Icons.CHECK_CIRCLE, color=ok_color, size=22)
                elif is_selected:
                    err_color = tokens["accent_crimson"]
                    btn_bg = ft.Colors.with_opacity(0.14, err_color)
                    border_color = err_color
                    border_width = 1.5
                    letter_bg = err_color
                    letter_fg = on_badge_fg
                    trailing_icon = ft.Icon(ft.Icons.CANCEL, color=err_color, size=22)
                else:
                    text_color = tokens["text_secondary"]

            letter_text_ctrl = ft.Text(
                letter,
                size=12,
                weight=ft.FontWeight.BOLD,
                color=letter_fg,
            )
            letter_box_ctrl = ft.Container(
                width=30,
                height=30,
                border_radius=Radius.CHIP,
                bgcolor=letter_bg,
                alignment=ft.Alignment.CENTER,
                content=letter_text_ctrl,
            )
            opt_container = ft.Container(
                padding=ft.Padding.symmetric(horizontal=14 if is_mobile else 16, vertical=12),
                border_radius=Radius.ANSWER,
                bgcolor=btn_bg,
                border=ft.Border.all(border_width, border_color),
                animate=ft.Animation(140, ft.AnimationCurve.EASE_OUT),
                ink=not self.answer_checked,
                on_click=(lambda e, idx=i: self._select_option(idx)) if not self.answer_checked else None,
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                    controls=[
                        ft.Row(
                            spacing=12,
                            expand=True,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                letter_box_ctrl,
                                ft.Text(
                                    opt_text,
                                    size=14 if is_mobile else 15,
                                    weight=ft.FontWeight.W_500,
                                    color=text_color,
                                    expand=True,
                                ),
                            ],
                        ),
                        trailing_icon if trailing_icon else ft.Container(),
                    ],
                ),
            )

            self._live_option_items.append((opt_container, letter_box_ctrl, letter_text_ctrl))
            option_buttons.append(opt_container)

        return ft.Column(spacing=10, controls=option_buttons)

    def _build_explanation_card(
        self,
        quiz_type: str,
        media_src: Optional[str],
        is_ru: bool,
        tokens: Dict[str, Any],
    ) -> ft.Control:
        if not (self.answer_checked and self.last_result):
            return ft.Container()

        is_ok = self.last_result.get("is_correct", False)
        exp_text = self.last_result.get("explanation", "")
        species_id = self.last_result.get("related_species_id")
        status_color = tokens["cat_iv"] if is_ok else tokens["accent_crimson"]
        slate_color = tokens["accent_slate"]

        exp_text_block = ft.Column(
            spacing=6,
            expand=True,
            controls=[
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            ft.Icons.CHECK_CIRCLE if is_ok else ft.Icons.INFO_OUTLINE,
                            color=status_color,
                            size=20,
                        ),
                        ft.Text(
                            ("Правильно!" if is_ru else "Правільна!")
                            if is_ok
                            else ("Не совсем так..." if is_ru else "Не зусім так..."),
                            weight=ft.FontWeight.BOLD,
                            size=15,
                            color=status_color,
                        ),
                    ],
                ),
                ft.Text(exp_text, size=13, color=tokens["text_primary"]),
            ],
        )

        if quiz_type != "photo" and media_src:
            exp_controls: List[ft.Control] = [
                ft.Row(
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.Container(
                            width=72,
                            height=72,
                            border_radius=12,
                            clip_behavior=ft.ClipBehavior.HARD_EDGE,
                            bgcolor=tokens["surface_card"],
                            border=ft.Border.all(1, tokens["border_subtle"]),
                            content=ft.Image(
                                src=media_src,
                                width=72,
                                height=72,
                                fit="cover",
                                cache_width=160,
                            ),
                        ),
                        exp_text_block,
                    ],
                )
            ]
        else:
            exp_controls = [exp_text_block]

        if species_id and self.on_select_species:
            exp_controls.append(
                ft.Container(
                    padding=ft.Padding.only(top=6),
                    content=ft.OutlinedButton(
                        content=ft.Text(
                            "Паспорт вида в Красной книге Беларуси"
                            if is_ru
                            else "Пашпарт віду ў Чырвонай кнізе Беларусі"
                        ),
                        icon=ft.Icons.AUTO_STORIES,
                        style=ft.ButtonStyle(
                            color=tokens["primary"],
                            side=ft.BorderSide(1, tokens["border_subtle"]),
                            shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                        ),
                        on_click=lambda e, sid=species_id: self._open_species(sid),
                    ),
                )
            )

        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=16, vertical=14),
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=ft.Border.only(
                left=ft.BorderSide(4, slate_color),
                top=ft.BorderSide(1, tokens["border_subtle"]),
                right=ft.BorderSide(1, tokens["border_subtle"]),
                bottom=ft.BorderSide(1, tokens["border_subtle"]),
            ),
            content=ft.Column(
                spacing=8,
                controls=[
                    ft.Text(
                        "Пояснение" if is_ru else "Тлумачэнне",
                        size=12,
                        weight=ft.FontWeight.W_600,
                        color=slate_color,
                    ),
                    *exp_controls,
                ],
            ),
        )

    def _build_question_action_btn(self, total_q: int, is_ru: bool, tokens: Dict[str, Any]) -> ft.Control:
        is_last = self.current_index + 1 >= total_q
        if not self.answer_checked:
            btn = self._primary_button(
                "Проверить ответ" if is_ru else "Праверыць адказ",
                ft.Icons.CHECK,
                on_click=self._handle_action_btn,
                tokens=tokens,
                disabled=(self.selected_option is None),
            )
            self._live_submit_btn = btn
            return btn
        if is_last:
            return self._primary_button(
                "Завершить и получить сертификат" if is_ru else "Завяршыць і атрымаць сертыфікат",
                ft.Icons.WORKSPACE_PREMIUM,
                on_click=self._handle_action_btn,
                tokens=tokens,
            )
        return self._primary_button(
            "Следующий вопрос" if is_ru else "Наступнае пытанне",
            ft.Icons.ARROW_FORWARD,
            on_click=self._handle_action_btn,
            tokens=tokens,
        )

    # =========================================================================
    # АКАДЕМИЧЕСКИЙ СЕРТИФИКАТ И ИТОГИ (АДАПТИРОВАН ПОД 360px И ПК)
    # =========================================================================
    def _build_certificate_view(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = lang == "ru"
        is_mobile = self._is_mobile()
        is_compact = self._is_compact()
        h_pad = self._page_h_padding(16)

        total_count = (
            self.session.max_possible_score
            if self.session.max_possible_score > 0
            else (len(self.session_quizzes) if self.session_quizzes else max(self.session.total_answered, 1))
        )
        cert = self.session.get_certificate_data(
            user_name=self.student_name,
            total_count=total_count,
            language=lang,
        )

        rushnyk_blocks = [
            ft.Container(
                expand=True,
                height=10 if is_mobile else 12,
                bgcolor=tokens["accent_crimson"] if idx_r % 2 == 0 else tokens["primary"],
            )
            for idx_r in range(18)
        ]

        stat_col_spec = {"xs": 12 if is_compact else 4, "sm": 4}
        stats_grid = ft.ResponsiveRow(
            spacing=10 if is_mobile else 14,
            run_spacing=10,
            controls=[
                ft.Container(
                    col=stat_col_spec,
                    content=self._build_stat_tile(
                        ft.Icons.CHECK_CIRCLE_OUTLINE,
                        "Результат" if is_ru else "Вынік",
                        cert["score"],
                        tokens["primary"],
                        tokens,
                    ),
                ),
                ft.Container(
                    col=stat_col_spec,
                    content=self._build_stat_tile(
                        ft.Icons.PERCENT,
                        "Точность" if is_ru else "Дакладнасць",
                        cert["percentage"],
                        tokens["accent_slate"],
                        tokens,
                    ),
                ),
                ft.Container(
                    col=stat_col_spec,
                    content=self._build_stat_tile(
                        ft.Icons.BOLT,
                        "Макс. серия" if is_ru else "Макс. серыя",
                        f"{cert['streak']} подряд" if is_ru else f"{cert['streak']} запар",
                        tokens["accent_amber"],
                        tokens,
                    ),
                ),
            ],
        )

        inner_diploma = ft.Container(
            width=float("inf"),
            bgcolor=tokens["cert_bg"],
            border=ft.Border.all(1, tokens["accent_crimson"]),
            border_radius=10,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            content=ft.Column(
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        width=float("inf"),
                        alignment=ft.Alignment.CENTER,
                        padding=16 if is_mobile else 28,
                        content=ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=14 if is_mobile else 18,
                            controls=[
                                ft.Container(
                                    width=54 if is_mobile else 64,
                                    height=54 if is_mobile else 64,
                                    border_radius=27 if is_mobile else 32,
                                    bgcolor=ft.Colors.with_opacity(0.12, tokens["accent_crimson"]),
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Icon(
                                        ft.Icons.WORKSPACE_PREMIUM,
                                        size=30 if is_mobile else 36,
                                        color=tokens["accent_crimson"],
                                    ),
                                ),
                                ft.Column(
                                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                    spacing=4,
                                    controls=[
                                        ft.Text(
                                            "Республика Беларусь • Национальная система охраны природы"
                                            if is_ru
                                            else "Рэспубліка Беларусь • Нацыянальная сістэма аховы прыроды",
                                            size=11 if is_mobile else 12,
                                            weight=ft.FontWeight.W_500,
                                            color=tokens["text_secondary"],
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        ft.Text(
                                            "Сертификат знаний" if is_ru else "Сертыфікат ведаў",
                                            font_family=Fonts.SERIF,
                                            size=22 if is_mobile else 32,
                                            weight=ft.FontWeight.BOLD,
                                            color=tokens["primary"],
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        ft.Text(
                                            "по результатам экологического тестирования Красной книги Беларуси"
                                            if is_ru
                                            else "па выніках экалагічнага тэсціравання Чырвонай кнігі Беларусі",
                                            size=12 if is_mobile else 14,
                                            color=tokens["text_secondary"],
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                    ],
                                ),
                                ft.Container(
                                    max_width=380,
                                    content=ft.TextField(
                                        label="ФИО исследователя / учащегося"
                                        if is_ru
                                        else "Прозвішча і імя даследчыка",
                                        hint_text="Учащийся" if is_ru else "Вучань",
                                        value=self.student_name,
                                        prefix_icon=ft.Icons.PERSON,
                                        border_radius=Radius.INPUT,
                                        filled=True,
                                        fill_color=tokens["surface_elevated"],
                                        border_color=tokens["border_subtle"],
                                        focused_border_color=tokens["primary"],
                                        text_style=ft.TextStyle(
                                            font_family=Fonts.SERIF,
                                            italic=True,
                                            size=16 if is_mobile else 20,
                                            color=tokens["text_primary"],
                                        ),
                                        on_change=self._update_student_name,
                                    ),
                                ),
                                ft.Container(
                                    padding=ft.Padding.symmetric(
                                        horizontal=14 if is_mobile else 20,
                                        vertical=12 if is_mobile else 14,
                                    ),
                                    border_radius=Radius.CARD,
                                    bgcolor=tokens["primary_container"],
                                    border=ft.Border.all(1, tokens["primary"]),
                                    content=ft.Column(
                                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                        spacing=4,
                                        controls=[
                                            ft.Text(
                                                cert["rank"],
                                                font_family=Fonts.SERIF,
                                                size=16 if is_mobile else 18,
                                                weight=ft.FontWeight.W_600,
                                                color=tokens["primary"],
                                                text_align=ft.TextAlign.CENTER,
                                            ),
                                            ft.Text(
                                                cert["badge_title"],
                                                size=12,
                                                color=tokens["text_secondary"],
                                                text_align=ft.TextAlign.CENTER,
                                            ),
                                        ],
                                    ),
                                ),
                                ft.Container(max_width=520, content=stats_grid),
                            ],
                        ),
                    ),
                    ft.Row(spacing=0, controls=rushnyk_blocks),
                ],
            ),
        )

        outer_diploma = ft.Container(
            padding=4 if is_mobile else 6,
            bgcolor=tokens["cert_bg"],
            border=ft.Border.all(2, tokens["primary"]),
            border_radius=Radius.CARD,
            content=inner_diploma,
        )

        is_game_mode = self.active_category_id in ("blitz", "eco_pairs", "detective")
        retry_label = (
            ("Сыграть снова" if is_ru else "Згуляць нанова")
            if is_game_mode
            else ("Пройти тему снова" if is_ru else "Прайсці тэму нанова")
        )

        actions_row = ft.Row(
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=12,
            wrap=True,
            run_spacing=8,
            controls=[
                ft.OutlinedButton(
                    content=ft.Text("К списку тестов" if is_ru else "Да спісу тэстаў"),
                    icon=ft.Icons.GRID_VIEW,
                    style=ft.ButtonStyle(
                        color=tokens["primary"],
                        side=ft.BorderSide(1, tokens["border_subtle"]),
                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                    ),
                    on_click=self._return_to_categories,
                ),
                self._primary_button(
                    retry_label,
                    ft.Icons.REFRESH,
                    on_click=self._restart_current_category,
                    tokens=tokens,
                ),
            ],
        )

        return ft.ListView(
            expand=True,
            padding=ft.Padding.only(left=h_pad, right=h_pad, top=10, bottom=24),
            spacing=18 if is_mobile else 20,
            controls=[
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    content=ft.Container(
                        max_width=720,
                        content=ft.Column(
                            spacing=16 if is_mobile else 18,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                outer_diploma,
                                actions_row,
                            ],
                        ),
                    ),
                )
            ],
        )

    def _build_stat_tile(self, icon: str, label: str, value: str, accent: str, tokens: Dict[str, Any]) -> ft.Control:
        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=10),
            border_radius=Radius.INPUT,
            bgcolor=tokens["surface_card"],
            border=ft.Border.all(1, tokens["border_subtle"]),
            alignment=ft.Alignment.CENTER,
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=4,
                controls=[
                    ft.Icon(icon, size=20, color=accent),
                    ft.Text(label, size=11, color=tokens["text_secondary"], text_align=ft.TextAlign.CENTER),
                    ft.Text(
                        value,
                        size=14,
                        weight=ft.FontWeight.BOLD,
                        color=tokens["text_primary"],
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
            ),
        )

    # =========================================================================
    # ОБРАБОТЧИКИ СОБЫТИЙ И НАВИГАЦИИ
    # =========================================================================
    def _start_category(self, category_id: str):
        if category_id in ("blitz", "eco_pairs", "detective"):
            self._start_game(category_id)
            return
        self.active_mode_tab = "tests"
        self.active_category_id = category_id
        self.session_quizzes = self.session.start(category_id, limit=10)
        self.current_index = 0
        self.selected_option = None
        self.answer_checked = False
        self.last_result = None
        self.view_state = "question"
        self._build_ui()
        self._safe_update()

    def _start_game(self, game_id: str):
        self.active_mode_tab = game_id
        self.active_category_id = game_id
        self.current_index = 0
        self.selected_option = None
        self.answer_checked = False
        self.last_result = None
        self.session_quizzes = []

        if game_id == "blitz":
            self.blitz_rounds = self.session.start_blitz(count=10)
            self.blitz_user_choice = None
            self.view_state = "blitz"
        elif game_id == "eco_pairs":
            self.pairs_rounds = self.session.start_eco_pairs(rounds_count=3)
            self.pairs_selected_left = None
            self.pairs_matched = set()
            self.pairs_failed_once = set()
            self.pairs_feedback_error = False
            self.view_state = "eco_pairs"
        elif game_id == "detective":
            self.detective_cases = self.session.start_detective(count=5)
            self.detective_revealed_clues = 1
            self.detective_earned_points = 0
            self.view_state = "detective"

        self._build_ui()
        self._safe_update()

    # --- Обработчики Игры 1 (Блиц) ---
    def _answer_blitz(self, choice_is_redbook: bool):
        if self.answer_checked or not self.blitz_rounds:
            return
        lang = self.get_language()
        item = self.blitz_rounds[self.current_index]
        is_ok = bool(choice_is_redbook) == bool(item["is_redbook"])
        self.blitz_user_choice = choice_is_redbook
        self.answer_checked = True
        self.session.record_game_step(1 if is_ok else 0, streak_ok=is_ok)
        self.last_result = {
            "is_correct": is_ok,
            "explanation": item["explanation_be"] if lang == "be" else item["explanation_ru"],
            "related_species_id": item.get("related_species_id"),
        }
        self._build_ui()
        self._safe_update()

    def _next_blitz_round(self, e=None):
        if self.current_index + 1 >= len(self.blitz_rounds):
            self.view_state = "certificate"
        else:
            self.current_index += 1
            self.blitz_user_choice = None
            self.answer_checked = False
            self.last_result = None
        self._build_ui()
        self._safe_update()

    # --- Обработчики Игры 2 (Экологические пары) ---
    def _select_left_pair(self, pair_id: str):
        if pair_id in self.pairs_matched:
            return
        self.pairs_selected_left = pair_id
        self.pairs_feedback_error = False
        self._build_ui()
        self._safe_update()

    def _try_match_eco_pair(self, right_pair_id: str):
        if not self.pairs_selected_left or right_pair_id in self.pairs_matched:
            return
        left_pid = self.pairs_selected_left
        if left_pid == right_pair_id:
            self.pairs_matched.add(left_pid)
            self.pairs_selected_left = None
            self.pairs_feedback_error = False
            if left_pid not in self.pairs_failed_once:
                self.session.record_game_step(1, streak_ok=True)
        else:
            self.pairs_feedback_error = True
            if left_pid not in self.pairs_failed_once:
                self.pairs_failed_once.add(left_pid)
                self.session.record_game_step(0, streak_ok=False)
        self._build_ui()
        self._safe_update()

    def _next_eco_pairs_round(self, e=None):
        if self.current_index + 1 >= len(self.pairs_rounds):
            self.view_state = "certificate"
        else:
            self.current_index += 1
            self.pairs_selected_left = None
            self.pairs_matched = set()
            self.pairs_failed_once = set()
            self.pairs_feedback_error = False
        self._build_ui()
        self._safe_update()

    # --- Обработчики Игры 3 (Полевой детектив) ---
    def _reveal_next_clue(self, e=None):
        if not self.answer_checked and self.detective_revealed_clues < 3:
            self.detective_revealed_clues += 1
            self._build_ui()
            self._safe_update()

    def _handle_detective_action(self, e=None):
        lang = self.get_language()
        if not self.answer_checked:
            if self.selected_option is None or not self.detective_cases:
                return
            case = self.detective_cases[self.current_index]
            is_ok = self.selected_option == case["correct_index"]
            pts = max(1, 4 - self.detective_revealed_clues) if is_ok else 0
            self.detective_earned_points = pts
            self.session.record_game_step(pts, streak_ok=is_ok)
            self.answer_checked = True
            self.last_result = {
                "is_correct": is_ok,
                "explanation": case["explanation_be"] if lang == "be" else case["explanation_ru"],
                "related_species_id": case.get("related_species_id"),
            }
        else:
            if self.current_index + 1 >= len(self.detective_cases):
                self.view_state = "certificate"
            else:
                self.current_index += 1
                self.selected_option = None
                self.answer_checked = False
                self.last_result = None
                self.detective_revealed_clues = 1
                self.detective_earned_points = 0
        self._build_ui()
        self._safe_update()

    def _return_to_categories(self, e=None):
        if self.active_mode_tab != "tests":
            self._tab_snapshots[self.active_mode_tab] = self._capture_current_tab_snapshot()
            self.active_mode_tab = "tests"
            if "tests" in self._tab_snapshots:
                self._apply_tab_snapshot(self._tab_snapshots["tests"])
                if self.view_state == "certificate":
                    self.view_state = "categories"
                self._build_ui()
                self._safe_update()
                return

        self.session = quiz_service.create_session()
        self.session_quizzes = []
        self.active_category_id = "tournament"
        self.current_index = 0
        self.selected_option = None
        self.answer_checked = False
        self.last_result = None
        self.view_state = "categories"
        self._build_ui()
        self._safe_update()

    def _restart_current_category(self, e=None):
        if self.active_category_id in ("blitz", "eco_pairs", "detective"):
            self._start_game(self.active_category_id)
        else:
            self._start_category(self.active_category_id)

    def _select_option(self, idx: int):
        if self.answer_checked:
            return
        self.selected_option = idx
        page = self._get_page()
        if page is not None and self._live_option_items:
            tokens = self._tokens()
            for opt_i, (opt_box, letter_box, letter_txt) in enumerate(self._live_option_items):
                sel = opt_i == idx
                opt_box.bgcolor = tokens["primary_container"] if sel else tokens["surface_card"]
                opt_box.border = ft.Border.all(
                    1.5 if sel else 1.0,
                    tokens["primary"] if sel else tokens["border_subtle"],
                )
                letter_box.bgcolor = tokens["primary"] if sel else tokens["bg_canvas"]
                letter_txt.color = tokens["on_primary"] if sel else tokens["text_secondary"]
                try:
                    opt_box.update()
                except RuntimeError:
                    pass
            if self._live_submit_btn is not None and self._live_submit_btn.disabled:
                self._live_submit_btn.disabled = False
                try:
                    self._live_submit_btn.update()
                except RuntimeError:
                    pass
            return

        self._build_ui()
        self._safe_update()

    def _handle_action_btn(self, e):
        lang = self.get_language()
        if not self.answer_checked:
            if self.selected_option is None:
                return
            current_quiz = self.session_quizzes[self.current_index]
            res = self.session.check_answer(current_quiz["id"], self.selected_option, lang)
            self.last_result = res
            self.answer_checked = True
        else:
            if self.current_index + 1 >= len(self.session_quizzes):
                self.view_state = "certificate"
            else:
                self.current_index += 1
                self.selected_option = None
                self.answer_checked = False
                self.last_result = None

        self._build_ui()
        self._safe_update()

    def _update_student_name(self, e):
        self.student_name = e.control.value

    def _open_species(self, species_id: str):
        if self.on_select_species and species_id:
            self.on_select_species(species_id)

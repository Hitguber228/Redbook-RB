import flet as ft
from typing import Callable, Optional, Dict, Any, List
from ...services.quiz_service import quiz_service
from ..theme import (
    Fonts,
    Radius,
    get_tokens,
    get_card_shadow,
    get_card_border,
)

CATEGORY_ICONS = {
    "MILITARY_TECH": ft.Icons.MILITARY_TECH,
    "PHOTO_CAMERA": ft.Icons.PHOTO_CAMERA,
    "PETS": ft.Icons.PETS,
    "LOCAL_FLORIST": ft.Icons.LOCAL_FLORIST,
    "EXPLORE": ft.Icons.EXPLORE,
    "VOLUME_UP": ft.Icons.VOLUME_UP,
    "SHIELD": ft.Icons.SHIELD,
}


class QuizView(ft.Container):
    def __init__(
        self,
        get_language: Callable[[], str],
        on_select_species: Optional[Callable[[str], None]] = None,
        is_dark_mode: Optional[Callable[[], bool]] = None,
    ):
        super().__init__()
        self.expand = True
        self.get_language = get_language
        self.on_select_species = on_select_species
        self.is_dark_mode_fn = is_dark_mode

        # Состояния экрана: "categories" | "question" | "certificate"
        self.view_state: str = "categories"
        self.active_category_id: str = "tournament"
        self.current_index: int = 0
        self.selected_option: Optional[int] = None
        self.answer_checked: bool = False
        self.last_result: Optional[Dict[str, Any]] = None
        self.session_quizzes: List[Dict[str, Any]] = []
        self.student_name: str = ""

        self._switcher = ft.AnimatedSwitcher(
            content=ft.Container(),
            expand=True,
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=240,
            reverse_duration=180,
            switch_in_curve=ft.AnimationCurve.EASE_OUT,
            switch_out_curve=ft.AnimationCurve.EASE_IN,
        )
        self.content = self._switcher
        self._build_ui()

    def _is_dark(self) -> bool:
        if self.is_dark_mode_fn:
            return self.is_dark_mode_fn()
        try:
            if self.page:
                return self.page.theme_mode == ft.ThemeMode.DARK
        except RuntimeError:
            pass
        return False

    def _tokens(self) -> Dict[str, Any]:
        return get_tokens(self._is_dark())

    @staticmethod
    def _category_accent(cat_id: str, tokens: Dict[str, Any]) -> str:
        mapping = {
            "photo": tokens["accent_slate"],
            "animals": tokens["accent_earth"],
            "plants": tokens["primary"],
            "tracks": tokens["accent_amber"],
            "voice": tokens["accent_voice"],
            "law": tokens["accent_crimson"],
            "tournament": tokens["primary"],
        }
        return mapping.get(cat_id, tokens["primary"])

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

        if self.view_state == "categories":
            screen = self._build_categories_hub(lang, tokens)
        elif self.view_state == "question":
            screen = self._build_question_flow(lang, tokens)
        else:
            screen = self._build_certificate_view(lang, tokens)

        self._switcher.content = screen

    # =========================================================================
    # ЭКРАН 1: ХАБ КАТЕГОРИЙ И ТЕМ ВИКТОРИН
    # =========================================================================
    def _build_categories_hub(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = (lang == "ru")
        is_dark = tokens["is_dark"]
        categories = quiz_service.get_categories(lang)

        # Заголовок раздела
        header_card = ft.Container(
            padding=ft.Padding.symmetric(horizontal=24, vertical=20),
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            shadow=get_card_shadow(is_dark),
            content=ft.Column(
                spacing=14,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.START,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=14,
                        controls=[
                            ft.Container(
                                width=48,
                                height=48,
                                border_radius=14,
                                bgcolor=tokens["primary_container"],
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(ft.Icons.SCHOOL, color=tokens["primary"], size=26),
                            ),
                            ft.Column(
                                spacing=3,
                                expand=True,
                                controls=[
                                    ft.Text(
                                        "Экологические викторины" if is_ru else "Экалагічныя віктарыны",
                                        font_family=Fonts.SERIF,
                                        size=24,
                                        weight=ft.FontWeight.BOLD,
                                        color=tokens["text_primary"],
                                    ),
                                    ft.Text(
                                        "Тематические и олимпиадные тесты по Красной книге Республики Беларусь" if is_ru else "Тэматычныя і алімпіядныя тэсты па Чырвонай кнізе Рэспублікі Беларусь",
                                        size=14,
                                        color=tokens["text_secondary"],
                                    ),
                                ],
                            ),
                        ],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.START,
                        spacing=10,
                        wrap=True,
                        controls=[
                            self._build_mini_info_chip(
                                ft.Icons.HELP_OUTLINE,
                                "515 видов + 40 вопросов" if is_ru else "515 відаў + 40 пытанняў",
                                tokens["primary"],
                                tokens,
                            ),
                            self._build_mini_info_chip(
                                ft.Icons.CATEGORY,
                                "7 направлений" if is_ru else "7 напрамкаў",
                                tokens["accent_slate"],
                                tokens,
                            ),
                            self._build_mini_info_chip(
                                ft.Icons.WORKSPACE_PREMIUM,
                                "Академический диплом" if is_ru else "Акадэмічны дыплом",
                                tokens["accent_amber"],
                                tokens,
                            ),
                        ],
                    ),
                ],
            ),
        )

        # Баннер «Большой эко-турнир»: сплошной primary (в Dark primary_container), без градиента и мяты
        tournament_cat = next((c for c in categories if c["id"] == "tournament"), None)
        thematic_cats = [c for c in categories if c["id"] != "tournament"]

        featured_card = ft.Container()
        if tournament_cat:
            banner_bg = tokens["primary_container"] if is_dark else tokens["primary"]
            banner_fg = tokens["text_primary"] if is_dark else tokens["on_primary"]
            banner_sub = tokens["text_secondary"] if is_dark else ft.Colors.with_opacity(0.85, tokens["on_primary"])

            featured_card = ft.Container(
                padding=ft.Padding.symmetric(horizontal=24, vertical=20),
                border_radius=Radius.BANNER,
                bgcolor=banner_bg,
                border=ft.Border.all(1, tokens["border_subtle"]) if is_dark else None,
                ink=True,
                on_click=lambda e, cid=tournament_cat["id"]: self._start_category(cid),
                content=ft.ResponsiveRow(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=16,
                    controls=[
                        ft.Container(
                            col={"xs": 12, "md": 8},
                            content=ft.Row(
                                spacing=16,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Container(
                                        width=52,
                                        height=52,
                                        border_radius=26,
                                        bgcolor=tokens["accent_amber"],
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Icon(
                                            ft.Icons.MILITARY_TECH,
                                            color=tokens["text_primary"] if not is_dark else "#0A1A13",
                                            size=28,
                                        ),
                                    ),
                                    ft.Column(
                                        spacing=4,
                                        expand=True,
                                        controls=[
                                            ft.Row(
                                                spacing=8,
                                                wrap=True,
                                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                                controls=[
                                                    ft.Text(
                                                        tournament_cat["title"],
                                                        font_family=Fonts.SERIF,
                                                        size=20,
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
                                                size=13,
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
                                    padding=ft.Padding.symmetric(horizontal=20, vertical=13),
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                ),
                                on_click=lambda e, cid=tournament_cat["id"]: self._start_category(cid),
                            ),
                        ),
                    ],
                ),
            )

        # Сетка 6 тематических карточек с индивидуальными природными акцентами
        cards = [self._build_category_card(cat, is_ru, tokens) for cat in thematic_cats]
        grid_row = ft.ResponsiveRow(
            spacing=18,
            run_spacing=18,
            controls=cards,
        )

        return ft.ListView(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=20, vertical=24),
            spacing=20,
            controls=[
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    content=ft.Container(
                        max_width=1080,
                        content=ft.Column(
                            spacing=20,
                            controls=[
                                header_card,
                                featured_card,
                                grid_row,
                            ],
                        ),
                    ),
                )
            ],
        )

    def _build_category_card(self, cat: Dict[str, Any], is_ru: bool, tokens: Dict[str, Any]) -> ft.Control:
        is_dark = tokens["is_dark"]
        accent = self._category_accent(cat["id"], tokens)
        material_icon = CATEGORY_ICONS.get(cat.get("icon", "HELP_OUTLINE"), ft.Icons.HELP_OUTLINE)

        # Нейтральная плоская карточка с полосой 3px слева и иконкой в круге акцента 12%
        card_container = ft.Container(
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            animate=ft.Animation(120, ft.AnimationCurve.EASE_OUT),
            ink=True,
            on_click=lambda e, cid=cat["id"]: self._start_category(cid),
            content=ft.Container(
                padding=18,
                border=ft.Border.only(left=ft.BorderSide(3, accent)),
                content=ft.Column(
                    spacing=12,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Container(
                                    width=44,
                                    height=44,
                                    border_radius=22,
                                    bgcolor=ft.Colors.with_opacity(0.12, accent),
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Icon(material_icon, color=accent, size=22),
                                ),
                                ft.Container(
                                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                    border_radius=Radius.CHIP,
                                    bgcolor=ft.Colors.with_opacity(0.12, accent),
                                    content=ft.Text(
                                        cat["badge"],
                                        size=11,
                                        weight=ft.FontWeight.W_600,
                                        color=tokens["text_primary"] if accent == tokens["accent_amber"] else accent,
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
                                    size=18,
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
                            height=52,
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
                            on_click=lambda e, cid=cat["id"]: self._start_category(cid),
                            accent=accent,
                        ),
                    ],
                ),
            ),
        )

        def _on_hover(e: ft.HoverEvent):
            hovered = (e.data == "true")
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

    def _build_mini_info_chip(self, icon: str, text: str, accent: str, tokens: Dict[str, Any]) -> ft.Control:
        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
            border_radius=Radius.CHIP,
            bgcolor=ft.Colors.with_opacity(0.10, accent),
            content=ft.Row(
                tight=True,
                spacing=6,
                controls=[
                    ft.Icon(icon, size=14, color=accent),
                    ft.Text(text, size=12, weight=ft.FontWeight.W_500, color=tokens["text_primary"]),
                ],
            ),
        )

    @staticmethod
    def _normalize_image_src(media_url: Optional[str]) -> Optional[str]:
        if not media_url or not isinstance(media_url, str):
            return None
        lower = media_url.lower()
        if lower.endswith((".mp3", ".wav", ".ogg")):
            return None
        if media_url.startswith("assets/"):
            return "/" + media_url[len("assets/"):]
        return media_url

    # =========================================================================
    # ЭКРАН 2: ПРОХОЖДЕНИЕ ТЕСТА (АКТИВНЫЙ ВОПРОС)
    # =========================================================================
    def _build_question_flow(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = (lang == "ru")
        if not self.session_quizzes or self.current_index >= len(self.session_quizzes):
            self.view_state = "certificate"
            return self._build_certificate_view(lang, tokens)

        current_quiz = self.session_quizzes[self.current_index]
        total_q = len(self.session_quizzes)
        quiz_type = current_quiz.get("quiz_type", "general")
        media_src = self._normalize_image_src(current_quiz.get("media_url"))

        top_bar = self._build_question_header(lang, is_ru, tokens)
        progress_block = self._build_segmented_progress(total_q, is_ru, tokens)
        question_card = self._build_question_card(current_quiz, quiz_type, media_src, lang, is_ru, tokens)
        options_col = self._build_options_column(current_quiz, lang, tokens)
        explanation_card = self._build_explanation_card(quiz_type, media_src, is_ru, tokens)
        action_btn = self._build_question_action_btn(total_q, is_ru, tokens)

        return ft.ListView(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=16, vertical=20),
            spacing=16,
            controls=[
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    content=ft.Container(
                        max_width=760,
                        content=ft.Column(
                            spacing=16,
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

    def _build_question_header(self, lang: str, is_ru: bool, tokens: Dict[str, Any]) -> ft.Control:
        active_cat = next((c for c in quiz_service.get_categories(lang) if c["id"] == self.active_category_id), None)
        cat_title = active_cat["title"] if active_cat else ("Викторина" if is_ru else "Віктарына")
        cat_accent = self._category_accent(self.active_category_id, tokens)

        return ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
            spacing=8,
            controls=[
                ft.Row(
                    spacing=8,
                    tight=True,
                    controls=[
                        ft.TextButton(
                            content=ft.Text("К разделам" if is_ru else "Да раздзелаў", weight=ft.FontWeight.W_600),
                            icon=ft.Icons.ARROW_BACK,
                            style=ft.ButtonStyle(color=tokens["primary"]),
                            on_click=self._return_to_categories,
                        ),
                        ft.Container(
                            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                            border_radius=Radius.CHIP,
                            bgcolor=ft.Colors.with_opacity(0.14, cat_accent),
                            content=ft.Text(
                                cat_title,
                                size=11,
                                weight=ft.FontWeight.W_600,
                                color=cat_accent,
                            ),
                        ),
                    ],
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.Container(
                            visible=(quiz_service.current_streak > 1),
                            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                            border_radius=Radius.CHIP,
                            bgcolor=ft.Colors.with_opacity(0.16, tokens["accent_amber"]),
                            content=ft.Row(
                                spacing=4,
                                tight=True,
                                controls=[
                                    ft.Icon(ft.Icons.BOLT, size=15, color=tokens["accent_amber"]),
                                    ft.Text(
                                        f"Серия: {quiz_service.current_streak}" if is_ru else f"Серыя: {quiz_service.current_streak}",
                                        size=11,
                                        weight=ft.FontWeight.BOLD,
                                        color=tokens["accent_amber"],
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
                                        f"Баллы: {quiz_service.current_score}" if is_ru else f"Балы: {quiz_service.current_score}",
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
                    animate=ft.Animation(300, ft.AnimationCurve.EASE_IN_OUT),
                )
            )

        progress_pct = int(((self.current_index + 1) / max(total_q, 1)) * 100)
        return ft.Column(
            spacing=6,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(
                            f"Вопрос {self.current_index + 1} из {total_q}" if is_ru else f"Пытанне {self.current_index + 1} з {total_q}",
                            size=13,
                            weight=ft.FontWeight.BOLD,
                            color=tokens["primary"],
                        ),
                        ft.Text(
                            f"{progress_pct}%",
                            size=12,
                            weight=ft.FontWeight.W_600,
                            color=tokens["text_secondary"],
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
        q_text = current_quiz["question_be"] if lang == "be" else current_quiz["question_ru"]
        question_media_controls: List[ft.Control] = []

        if quiz_type == "voice":
            question_media_controls.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    border_radius=Radius.CHIP,
                    bgcolor=ft.Colors.with_opacity(0.14, tokens["accent_voice"]),
                    content=ft.Row(
                        spacing=8,
                        controls=[
                            ft.Icon(ft.Icons.VOLUME_UP, size=18, color=tokens["accent_voice"]),
                            ft.Text(
                                "Биоакустический вопрос: проанализируйте голосовые сигналы и биотоп" if is_ru else "Біяакустычнае пытанне: прааналізуйце галасавыя сігналы і біятоп",
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=tokens["accent_voice"],
                                expand=True,
                            ),
                        ],
                    ),
                )
            )
        elif quiz_type == "photo" and media_src:
            question_media_controls.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                    border_radius=Radius.CHIP,
                    bgcolor=ft.Colors.with_opacity(0.14, tokens["accent_slate"]),
                    content=ft.Row(
                        spacing=6,
                        alignment=ft.MainAxisAlignment.START,
                        tight=True,
                        controls=[
                            ft.Icon(ft.Icons.PHOTO_CAMERA, size=15, color=tokens["accent_slate"]),
                            ft.Text(
                                "Фото-определитель: узнайте вид по изображению" if is_ru else "Фота-азначнік: пазнайце від па выяве",
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=tokens["accent_slate"],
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
                        height=230,
                        width=float("inf"),
                        border_radius=Radius.PHOTO,
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Image(
                            src=media_src,
                            height=230,
                            width=float("inf"),
                            fit="contain",
                            error_content=ft.Container(
                                height=230,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Column(
                                    alignment=ft.MainAxisAlignment.CENTER,
                                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                    spacing=6,
                                    controls=[
                                        ft.Icon(ft.Icons.IMAGE_NOT_SUPPORTED, size=36, color=tokens["text_secondary"]),
                                        ft.Text(
                                            "Изображение временно недоступно" if is_ru else "Выява часова недаступная",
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
            padding=22,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            border_radius=Radius.CARD,
            shadow=get_card_shadow(is_dark),
            content=ft.Column(
                spacing=14,
                controls=[
                    *question_media_controls,
                    ft.Text(
                        q_text,
                        font_family=Fonts.SERIF,
                        size=18,
                        weight=ft.FontWeight.W_600,
                        color=tokens["text_primary"],
                    ),
                ],
            ),
        )

    def _build_options_column(self, current_quiz: Dict[str, Any], lang: str, tokens: Dict[str, Any]) -> ft.Control:
        options = current_quiz["options_be"] if lang == "be" else current_quiz["options_ru"]
        option_letters = ["A", "B", "C", "D"]
        option_buttons = []

        for i, opt_text in enumerate(options):
            is_selected = (self.selected_option == i)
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
                    letter_fg = ft.Colors.WHITE
                    trailing_icon = ft.Icon(ft.Icons.CHECK_CIRCLE, color=ok_color, size=22)
                elif is_selected:
                    err_color = tokens["accent_crimson"]
                    btn_bg = ft.Colors.with_opacity(0.14, err_color)
                    border_color = err_color
                    border_width = 1.5
                    letter_bg = err_color
                    letter_fg = ft.Colors.WHITE
                    trailing_icon = ft.Icon(ft.Icons.CANCEL, color=err_color, size=22)
                else:
                    text_color = tokens["text_secondary"]

            option_buttons.append(
                ft.Container(
                    min_height=56,
                    padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                    border_radius=Radius.ANSWER,
                    bgcolor=btn_bg,
                    border=ft.Border.all(border_width, border_color),
                    animate=ft.Animation(160, ft.AnimationCurve.EASE_OUT),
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
                                controls=[
                                    ft.Container(
                                        width=30,
                                        height=30,
                                        border_radius=Radius.CHIP,
                                        bgcolor=letter_bg,
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Text(
                                            letter,
                                            size=12,
                                            weight=ft.FontWeight.BOLD,
                                            color=letter_fg,
                                        ),
                                    ),
                                    ft.Text(
                                        opt_text,
                                        size=15,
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
            )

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
                            "Правильно!" if is_ok else ("Не совсем так..." if is_ru else "Не зусім так..."),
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
                            content=ft.Image(src=media_src, width=72, height=72, fit="cover"),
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
                            "Паспорт вида в Красной книге Беларуси" if is_ru else "Пашпарт віду ў Чырвонай кнізе Беларусі"
                        ),
                        icon=ft.Icons.AUTO_STORIES,
                        style=ft.ButtonStyle(
                            color=tokens["primary"],
                            side=ft.BorderSide(1, tokens["primary"]),
                            shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                        ),
                        on_click=lambda e, sid=species_id: self._open_species(sid),
                    ),
                )
            )

        return ft.Container(
            padding=16,
            border_radius=Radius.CARD,
            bgcolor=ft.Colors.with_opacity(0.10, slate_color),
            border=ft.Border.only(left=ft.BorderSide(3, slate_color)),
            animate=ft.Animation(260, ft.AnimationCurve.EASE_OUT),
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
        is_last = (self.current_index + 1 >= total_q)
        if not self.answer_checked:
            return self._primary_button(
                "Проверить ответ" if is_ru else "Праверыць адказ",
                ft.Icons.CHECK,
                on_click=self._handle_action_btn,
                tokens=tokens,
                disabled=(self.selected_option is None),
            )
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
    # ЭКРАН 3: АКАДЕМИЧЕСКИЙ СЕРТИФИКАТ И ИТОГИ
    # =========================================================================
    def _build_certificate_view(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        is_ru = (lang == "ru")
        is_dark = tokens["is_dark"]
        total_count = len(self.session_quizzes) if self.session_quizzes else quiz_service.total_answered
        cert = quiz_service.get_certificate_data(
            user_name=self.student_name,
            total_count=total_count,
            language=lang,
        )

        # Нижняя орнаментная кайма в духе белорусского рушника (12px, crimson на primary)
        rushnyk_blocks = []
        for idx_r in range(18):
            rushnyk_blocks.append(
                ft.Container(
                    expand=True,
                    height=12,
                    bgcolor=tokens["accent_crimson"] if idx_r % 2 == 0 else tokens["primary"],
                )
            )

        # Бумажный сертификат (#F5F2E8), двойная рамка (внешняя 2px primary, внутренняя 1px crimson, зазор 6)
        inner_diploma = ft.Container(
            bgcolor=tokens["cert_bg"],
            border=ft.Border.all(1, tokens["accent_crimson"]),
            border_radius=10,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            content=ft.Column(
                spacing=0,
                controls=[
                    ft.Container(
                        padding=28,
                        content=ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=18,
                            controls=[
                                ft.Container(
                                    width=64,
                                    height=64,
                                    border_radius=32,
                                    bgcolor=ft.Colors.with_opacity(0.12, tokens["accent_crimson"]),
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Icon(ft.Icons.WORKSPACE_PREMIUM, size=36, color=tokens["accent_crimson"]),
                                ),
                                ft.Column(
                                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                    spacing=4,
                                    controls=[
                                        ft.Text(
                                            "Республика Беларусь • Национальная система охраны природы" if is_ru else "Рэспубліка Беларусь • Нацыянальная сістэма аховы прыроды",
                                            size=12,
                                            weight=ft.FontWeight.W_500,
                                            color=tokens["text_secondary"],
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        ft.Text(
                                            "Сертификат знаний" if is_ru else "Сертыфікат ведаў",
                                            font_family=Fonts.SERIF,
                                            size=32,
                                            weight=ft.FontWeight.BOLD,
                                            color=tokens["primary"],
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        ft.Text(
                                            "по результатам экологического тестирования Красной книги Беларуси" if is_ru else "па выніках экалагічнага тэсціравання Чырвонай кнігі Беларусі",
                                            size=14,
                                            color=tokens["text_secondary"],
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                    ],
                                ),
                                ft.Container(
                                    width=380,
                                    content=ft.TextField(
                                        label="ФИО исследователя / учащегося" if is_ru else "Прозвішча і імя даследчыка",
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
                                            size=20,
                                            color=tokens["text_primary"],
                                        ),
                                        on_change=self._update_student_name,
                                    ),
                                ),
                                ft.Container(
                                    padding=ft.Padding.symmetric(horizontal=20, vertical=14),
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
                                                size=18,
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
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.CENTER,
                                    spacing=14,
                                    wrap=True,
                                    controls=[
                                        self._build_stat_tile(
                                            ft.Icons.CHECK_CIRCLE_OUTLINE,
                                            "Результат" if is_ru else "Вынік",
                                            cert["score"],
                                            tokens["primary"],
                                            tokens,
                                        ),
                                        self._build_stat_tile(
                                            ft.Icons.PERCENT,
                                            "Точность" if is_ru else "Дакладнасць",
                                            cert["percentage"],
                                            tokens["accent_slate"],
                                            tokens,
                                        ),
                                        self._build_stat_tile(
                                            ft.Icons.BOLT,
                                            "Макс. серия" if is_ru else "Макс. серыя",
                                            f"{cert['streak']} подряд" if is_ru else f"{cert['streak']} запар",
                                            tokens["accent_amber"],
                                            tokens,
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    ),
                    ft.Row(spacing=0, controls=rushnyk_blocks),
                ],
            ),
        )

        outer_diploma = ft.Container(
            padding=6,
            bgcolor=tokens["cert_bg"],
            border=ft.Border.all(2, tokens["primary"]),
            border_radius=Radius.CARD,
            content=inner_diploma,
        )

        # Кнопки управления под сертификатом (не поверх него)
        actions_row = ft.Row(
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=12,
            wrap=True,
            controls=[
                ft.OutlinedButton(
                    content=ft.Text("Все разделы" if is_ru else "Усе раздзелы"),
                    icon=ft.Icons.GRID_VIEW,
                    style=ft.ButtonStyle(
                        color=tokens["primary"],
                        side=ft.BorderSide(1, tokens["border_subtle"]),
                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                    ),
                    on_click=self._return_to_categories,
                ),
                self._primary_button(
                    "Пройти тему снова" if is_ru else "Прайсці тэму нанова",
                    ft.Icons.REFRESH,
                    on_click=self._restart_current_category,
                    tokens=tokens,
                ),
            ],
        )

        return ft.ListView(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=16, vertical=24),
            spacing=20,
            controls=[
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    content=ft.Container(
                        max_width=720,
                        content=ft.Column(
                            spacing=18,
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
            width=154,
            padding=ft.Padding.symmetric(horizontal=12, vertical=12),
            border_radius=Radius.INPUT,
            bgcolor=tokens["surface_card"],
            border=ft.Border.all(1, tokens["border_subtle"]),
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=4,
                controls=[
                    ft.Icon(icon, size=20, color=accent),
                    ft.Text(label, size=11, color=tokens["text_secondary"]),
                    ft.Text(value, size=15, weight=ft.FontWeight.BOLD, color=tokens["text_primary"]),
                ],
            ),
        )

    # =========================================================================
    # ОБРАБОТЧИКИ СОБЫТИЙ И НАВИГАЦИИ
    # =========================================================================
    def _safe_update(self):
        try:
            self.update()
        except RuntimeError:
            pass

    def _start_category(self, category_id: str):
        self.active_category_id = category_id
        self.session_quizzes = quiz_service.start_session(category_id, limit=10)
        self.current_index = 0
        self.selected_option = None
        self.answer_checked = False
        self.last_result = None
        self.view_state = "question"
        self._build_ui()
        self._safe_update()

    def _return_to_categories(self, e):
        self.view_state = "categories"
        self._build_ui()
        self._safe_update()

    def _restart_current_category(self, e):
        self._start_category(self.active_category_id)

    def _select_option(self, idx: int):
        self.selected_option = idx
        self._build_ui()
        self._safe_update()

    def _handle_action_btn(self, e):
        lang = self.get_language()
        if not self.answer_checked:
            if self.selected_option is None:
                return
            current_quiz = self.session_quizzes[self.current_index]
            res = quiz_service.check_answer(current_quiz["id"], self.selected_option, lang)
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

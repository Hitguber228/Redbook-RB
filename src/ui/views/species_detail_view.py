import flet as ft
from typing import Callable, Optional, Dict, Any
from ...database.db import db_manager
from ...database.species_be_data import (
    SPECIES_BE_TRANSLATIONS,
    REGION_TRANSLATIONS_BE,
    PARK_TRANSLATIONS_BE,
    TAXON_TRANSLATIONS,
)
from ...utils import open_target
from ..base_view import BaseViewMixin
from ..theme import (
    Fonts,
    Radius,
    get_card_border,
    get_category_color,
    get_category_style,
    get_category_label,
)

class SpeciesDetailView(BaseViewMixin, ft.Container):
    def __init__(
        self,
        species_id: str,
        on_back: Callable[[], None],
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
        back_label_ru: str = "Назад в каталог",
        back_label_be: str = "Назад у каталог",
        on_open_map: Optional[Callable[[str], None]] = None,
        on_bookmark_changed: Optional[Callable[[str, bool], None]] = None,
        initial_width: Optional[float] = None,
    ):
        super().__init__()
        self._init_scroll_tracker()
        self.expand = True
        self.species_id = species_id
        self.on_back = on_back
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self.back_label_ru = back_label_ru
        self.back_label_be = back_label_be
        self.on_open_map = on_open_map
        self.on_bookmark_changed = on_bookmark_changed
        self._viewport_width = float(initial_width) if initial_width else None
        self._bookmark_pill: Optional[ft.Container] = None

        self._build_ui()

    def _render_bookmark_pill_state(self, is_bm: bool) -> None:
        if self._bookmark_pill is None:
            return
        lang = self.get_language()
        tokens = self._tokens()
        self._bookmark_pill.bgcolor = tokens["primary_container"] if is_bm else tokens["surface_card"]
        self._bookmark_pill.border = ft.Border.all(1, tokens["primary"] if is_bm else tokens["border_subtle"])
        self._bookmark_pill.content = ft.Row(
            tight=True,
            spacing=6,
            controls=[
                ft.Icon(
                    ft.Icons.BOOKMARK if is_bm else ft.Icons.BOOKMARK_BORDER,
                    size=16,
                    color=tokens["primary"],
                ),
                ft.Text(
                    ("В избранном" if is_bm else "В избранное")
                    if lang == "ru"
                    else ("У абраным" if is_bm else "У абранае"),
                    size=13,
                    weight=ft.FontWeight.W_600,
                    color=tokens["primary"] if is_bm else tokens["text_primary"],
                ),
            ],
        )

    def _toggle_bookmark(self, e=None):
        new_state = db_manager.toggle_bookmark(self.species_id)
        self._render_bookmark_pill_state(new_state)
        if self._bookmark_pill is not None and self._get_page() is not None:
            try:
                self._bookmark_pill.update()
            except RuntimeError:
                pass
        if self.on_bookmark_changed is not None:
            self.on_bookmark_changed(self.species_id, new_state)

    def _build_ui(self):
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.bgcolor = tokens["bg_canvas"]

        sp = db_manager.get_species_by_id(self.species_id)
        if not sp:
            self.content = ft.Container(
                alignment=ft.Alignment.CENTER,
                padding=40,
                content=ft.Text("Вид не найден в базе данных", size=18, weight=ft.FontWeight.BOLD, color=tokens["text_primary"])
            )
            return

        lang = self.get_language()
        cat_color = get_category_color(sp["category"], is_dark)
        title = sp["name_be"] if lang == "be" else sp["name_ru"]
        subtitle_other_lang = sp["name_ru"] if lang == "be" else sp["name_be"]
        desc = sp["description_be"] if lang == "be" else sp["description_ru"]

        # Аутентичные белорусские переводы
        be_info = SPECIES_BE_TRANSLATIONS.get(self.species_id, {})
        morphology_text = be_info.get("morphology", sp["morphology"]) if lang == "be" else sp["morphology"]
        look_alike_text = be_info.get("look_alike_species", sp.get("look_alike_species", "")) if lang == "be" else sp.get("look_alike_species", "")
        habitat_text = be_info.get("habitat", sp["habitat"]) if lang == "be" else sp["habitat"]
        limiting_text = be_info.get("limiting_factors", sp["limiting_factors"]) if lang == "be" else sp["limiting_factors"]
        protection_text = be_info.get("protection_measures", sp["protection_measures"]) if lang == "be" else sp["protection_measures"]

        # Названия царств и таксонов
        k_dict = TAXON_TRANSLATIONS.get(sp["kingdom"], {})
        kingdom_name = k_dict.get(lang, sp["kingdom"].capitalize())
        t_dict = TAXON_TRANSLATIONS.get(sp["taxon_group"], {})
        taxon_name = t_dict.get(lang, sp["taxon_group"].capitalize())

        # Месяцы активности (фенологический календарь)
        months_names_ru = ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"]
        months_names_be = ["Сту", "Лют", "Сак", "Кра", "Май", "Чэр", "Ліп", "Жні", "Вер", "Кас", "Ліс", "Сне"]
        m_names = months_names_be if lang == "be" else months_names_ru

        is_mobile = self._is_mobile()
        h_pad = self._page_h_padding(24)
        c_pad = self._card_padding(20)
        hero_img_h = 220 if is_mobile else 320

        # Фенологическая полоса из 12 месяцев (2x6 на смартфонах <576px, 1x12 на планшетах и ПК)
        phenology_chips = []
        for i in range(1, 13):
            is_active = i in sp["phenology_months"]
            phenology_chips.append(
                ft.Container(
                    col={"xs": 2, "sm": 1},
                    height=36,
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["primary"] if is_active else tokens["bg_canvas"],
                    border=ft.Border.all(1, tokens["primary"] if is_active else tokens["border_subtle"]),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        m_names[i - 1],
                        size=11,
                        no_wrap=True,
                        weight=ft.FontWeight.BOLD if is_active else ft.FontWeight.NORMAL,
                        color=tokens["on_primary"] if is_active else tokens["text_secondary"],
                    ),
                )
            )

        # Фильтрация типовых заглушек, чтобы не показывать пустые шаблонные фразы
        is_stub_morph = (
            not morphology_text
            or morphology_text.startswith("Характерные морфологические и биологические признаки вида")
        )
        is_stub_look = (
            not look_alike_text
            or look_alike_text.startswith("Сходные широко распространенные виды")
        )

        # Блок «Как не перепутать» по warn-токенам (без оранжевого свечения, только с реальным текстом)
        doubles_section = ft.Container()
        if not is_stub_look:
            doubles_section = ft.Container(
                padding=16,
                border_radius=Radius.CARD,
                bgcolor=tokens["warn_bg"],
                border=ft.Border.only(left=ft.BorderSide(4, tokens["warn_border"])),
                content=ft.Column(
                    spacing=8,
                    controls=[
                        ft.Row(
                            spacing=8,
                            controls=[
                                ft.Icon(ft.Icons.COMPARE_ARROWS, color=tokens["warn_text"], size=20),
                                ft.Text(
                                    "Как не перепутать" if lang == "ru" else "Як не пераблытаць",
                                    font_family=Fonts.SERIF,
                                    weight=ft.FontWeight.W_600,
                                    color=tokens["warn_text"],
                                    size=16,
                                    expand=True,
                                ),
                            ],
                        ),
                        ft.Text(
                            look_alike_text,
                            size=14,
                            color=tokens["warn_text"],
                        ),
                    ],
                ),
            )

        # Чипы областей в едином нейтральном стиле (без радуги)
        region_chips = []
        for reg in sp["distribution_rb"]:
            reg_display = REGION_TRANSLATIONS_BE.get(reg, reg) if lang == "be" else reg
            region_chips.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["surface_elevated"],
                    border=ft.Border.all(1, tokens["border_subtle"]),
                    content=ft.Row(
                        tight=True,
                        spacing=5,
                        controls=[
                            ft.Icon(ft.Icons.LOCATION_ON, size=15, color=tokens["text_secondary"]),
                            ft.Text(reg_display, size=12, weight=ft.FontWeight.W_500, color=tokens["text_primary"]),
                        ],
                    ),
                )
            )

        # Чипы нацпарков (первые 6 + «ещё N»)
        park_chips = []
        parks_list = sp["national_parks"] or []
        for park in parks_list[:6]:
            park_display = PARK_TRANSLATIONS_BE.get(park, park) if lang == "be" else park
            park_chips.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["primary_container"],
                    content=ft.Row(
                        tight=True,
                        spacing=5,
                        controls=[
                            ft.Icon(ft.Icons.PARK, size=14, color=tokens["primary"]),
                            ft.Text(park_display, size=12, weight=ft.FontWeight.W_500, color=tokens["primary"]),
                        ],
                    ),
                )
            )
        if len(parks_list) > 6:
            extra = len(parks_list) - 6
            park_chips.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["bg_canvas"],
                    border=ft.Border.all(1, tokens["border_subtle"]),
                    content=ft.Text(
                        f"ещё {extra}" if lang == "ru" else f"яшчэ {extra}",
                        size=12,
                        weight=ft.FontWeight.W_500,
                        color=tokens["text_secondary"],
                    ),
                )
            )

        # Верхняя панель навигации (кнопка возврата, избранное, кнопка карты)
        is_bm = db_manager.is_bookmarked(self.species_id)
        map_target = f"/map/index.html?theme={'dark' if is_dark else 'light'}&lang={lang}&species={self.species_id}"
        self._bookmark_pill = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            border_radius=Radius.BUTTON,
            ink=True,
            on_click=self._toggle_bookmark,
        )
        self._render_bookmark_pill_state(is_bm)

        header_nav = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            wrap=True,
            spacing=8,
            run_spacing=8,
            controls=[
                ft.OutlinedButton(
                    icon=ft.Icons.ARROW_BACK,
                    content=ft.Text(self.back_label_ru if lang == "ru" else self.back_label_be),
                    style=ft.ButtonStyle(
                        color=tokens["primary"],
                        side=ft.BorderSide(1, tokens["border_subtle"]),
                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                    ),
                    on_click=lambda e: self.on_back(),
                ),
                ft.Row(
                    tight=True,
                    spacing=8,
                    wrap=True,
                    run_spacing=8,
                    controls=[
                        self._bookmark_pill,
                        ft.Container(
                            padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                            border_radius=Radius.BUTTON,
                            bgcolor=tokens["primary_container"],
                            ink=True,
                            on_click=lambda e, tgt=map_target: (
                                self.on_open_map(tgt) if self.on_open_map is not None else open_target(tgt, self._get_page())
                            ),
                            content=ft.Row(
                                tight=True,
                                spacing=6,
                                controls=[
                                    ft.Icon(ft.Icons.MAP_OUTLINED, size=16, color=tokens["primary"]),
                                    ft.Text(
                                        "Показать на карте" if lang == "ru" else "Паказаць на карце",
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=tokens["primary"],
                                    ),
                                ],
                            ),
                        ),
                    ],
                ),
            ],
        )

        # Краткое объяснение охранного статуса (1 предложение)
        status_hints_ru = {
            "I": "Вид на грани исчезновения: любое изъятие, беспокойство или разрушение мест обитания строго запрещено.",
            "II": "Исчезающий вид: численность быстро сокращается, требуется строгая охрана биотопов.",
            "III": "Уязвимый вид: сбор, отлов и повреждение в дикой природе запрещены законом.",
            "IV": "Вид под контролем: состояние популяции требует постоянного научного мониторинга.",
        }
        status_hints_be = {
            "I": "Від на мяжы знікнення: любое выманне ці разбурэнне месцаў пражывання строга забаронена.",
            "II": "Знікаючы від: колькасць хутка скарачаецца, патрабуецца строгая ахова біятопаў.",
            "III": "Уразлівы від: збор, адлоў і пашкоджанне ў дзікай прыродзе забаронены законам.",
            "IV": "Від пад кантролем: стан папуляцыі патрабуе пастаяннага навуковага маніторынгу.",
        }
        status_hint = (status_hints_be if lang == "be" else status_hints_ru).get(sp["category"], "")

        cat_style = get_category_style(sp["category"], is_dark)

        # Блок «Охранный статус» по токенам v2.1: tint-фон, полоса 4px слева, заголовок on_tint
        status_banner = ft.Container(
            width=float("inf"),
            border_radius=Radius.CARD,
            bgcolor=cat_style["tint"],
            border=ft.Border.only(left=ft.BorderSide(4, cat_style["solid"])),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            content=ft.Column(
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Text(
                        get_category_label(sp["category"], lang),
                        size=14,
                        weight=ft.FontWeight.BOLD,
                        color=cat_style["on_tint"],
                    ),
                    ft.Text(
                        status_hint,
                        size=13,
                        color=tokens["text_primary"],
                    ),
                ],
            ),
        )

        # Защита от шаблонного описания «Редкий вид флоры и фауны»
        clean_desc = desc
        if not desc or desc.startswith("Редкий вид флоры и фауны"):
            clean_desc = (
                f"{taxon_name}, включённый в Красную книгу Республики Беларусь (ред. 2025)."
                if lang == "ru"
                else f"{taxon_name}, уключаны ў Чырвоную кнігу Рэспублікі Беларусь (рэд. 2025)."
            )

        # Двухколоночный блок: 5/12 чистое фото-плашка слева, 7/12 текст справа
        hero_section = ft.ResponsiveRow(
            spacing=20,
            controls=[
                ft.Container(
                    col={"sm": 12, "md": 5},
                    padding=8,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=get_card_border(is_dark),
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Container(
                                border_radius=Radius.PHOTO,
                                border=ft.Border.all(1, tokens["border_subtle"]),
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                content=ft.Image(
                                    src=sp["image_url"],
                                    height=hero_img_h,
                                    width=float("inf"),
                                    fit="cover",
                                    cache_width=800,
                                    error_content=ft.Container(
                                        height=hero_img_h,
                                        bgcolor=ft.Colors.with_opacity(0.40, tokens["border_subtle"]),
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Column(
                                            alignment=ft.MainAxisAlignment.CENTER,
                                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                            spacing=8,
                                            controls=[
                                                ft.Icon(ft.Icons.ECO, size=44, color=ft.Colors.with_opacity(0.40, cat_color)),
                                                ft.Text("Фото нет" if lang == "ru" else "Фота няма", size=13, color=tokens["text_secondary"]),
                                            ],
                                        ),
                                    ),
                                ),
                            ),
                            ft.Text(
                                "Фото: Красная книга РБ" if lang == "ru" else "Фота: Чырвоная кніга РБ",
                                size=12,
                                color=tokens["text_secondary"],
                            ),
                        ],
                    ),
                ),
                ft.Container(
                    col={"sm": 12, "md": 7},
                    padding=c_pad,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=get_card_border(is_dark),
                    content=ft.Column(
                        spacing=10,
                        horizontal_alignment=ft.CrossAxisAlignment.START,
                        controls=[
                            status_banner,
                            ft.Text(
                                title,
                                font_family=Fonts.SERIF,
                                size=22 if is_mobile else 28,
                                weight=ft.FontWeight.BOLD,
                                color=tokens["text_primary"],
                            ),
                            ft.Text(
                                sp["name_lat"],
                                font_family=Fonts.SERIF,
                                size=15,
                                italic=True,
                                color=tokens["text_secondary"],
                            ),
                            ft.Text(
                                subtitle_other_lang,
                                size=14,
                                color=tokens["text_secondary"],
                            ),
                            ft.Row(
                                spacing=8,
                                wrap=True,
                                controls=[
                                    ft.Container(
                                        padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                        border_radius=Radius.CHIP,
                                        bgcolor=tokens["bg_canvas"],
                                        border=ft.Border.all(1, tokens["border_subtle"]),
                                        content=ft.Text(kingdom_name, size=12, weight=ft.FontWeight.W_500, color=tokens["text_primary"]),
                                    ),
                                    ft.Container(
                                        padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                        border_radius=Radius.CHIP,
                                        bgcolor=tokens["bg_canvas"],
                                        border=ft.Border.all(1, tokens["border_subtle"]),
                                        content=ft.Text(taxon_name, size=12, weight=ft.FontWeight.W_500, color=tokens["text_primary"]),
                                    ),
                                ],
                            ),
                            ft.Text(clean_desc, size=15, color=tokens["text_primary"]),
                            ft.Text(
                                "Источник: Постановление Минприроды РБ № 10 от 14.03.2025" if lang == "ru" else "Крыніца: Пастанова Мінпрыроды РБ № 10 ад 14.03.2025",
                                size=12,
                                color=tokens["text_secondary"],
                            ),
                        ],
                    ),
                ),
            ],
        )

        # Двухколоночный блок деталей на десктопе (плоские карточки)
        details_grid = ft.ResponsiveRow(
            spacing=18,
            run_spacing=18,
            controls=[
                # Левая колонка: Морфология (если не заглушка) и Двойники
                ft.Container(
                    col={"sm": 12, "md": 6},
                    visible=(not is_stub_morph or not is_stub_look),
                    content=ft.Column(
                        spacing=16,
                        controls=[
                            *(
                                [
                                    ft.Container(
                                        padding=c_pad,
                                        border_radius=Radius.CARD,
                                        bgcolor=tokens["surface_card"],
                                        border=get_card_border(is_dark),
                                        content=ft.Column(
                                            spacing=10,
                                            horizontal_alignment=ft.CrossAxisAlignment.START,
                                            controls=[
                                                ft.Row(
                                                    spacing=8,
                                                    controls=[
                                                        ft.Icon(ft.Icons.SCIENCE, color=tokens["primary"], size=20),
                                                        ft.Text(
                                                            "Морфологические признаки" if lang == "ru" else "Марфалагічныя прыкметы",
                                                            font_family=Fonts.SERIF,
                                                            weight=ft.FontWeight.W_600,
                                                            size=17 if is_mobile else 18,
                                                            color=tokens["text_primary"],
                                                            expand=True,
                                                        ),
                                                    ],
                                                ),
                                                ft.Divider(height=1, color=tokens["border_subtle"]),
                                                ft.Text(morphology_text, size=15, color=tokens["text_primary"]),
                                            ],
                                        ),
                                    )
                                ]
                                if not is_stub_morph
                                else []
                            ),
                            doubles_section,
                        ],
                    ),
                ),
                # Правая колонка: Ареал, Фенология, Охрана
                ft.Container(
                    col={"sm": 12, "md": 6},
                    content=ft.Column(
                        spacing=16,
                        controls=[
                            ft.Container(
                                padding=c_pad,
                                border_radius=Radius.CARD,
                                bgcolor=tokens["surface_card"],
                                border=get_card_border(is_dark),
                                content=ft.Column(
                                    spacing=10,
                                    horizontal_alignment=ft.CrossAxisAlignment.START,
                                    controls=[
                                        ft.Row(
                                            spacing=8,
                                            controls=[
                                                ft.Icon(ft.Icons.FOREST, color=tokens["accent_earth"], size=20),
                                                ft.Text(
                                                    "Места обитания и ареал" if lang == "ru" else "Месцы пражывання і арэал",
                                                    font_family=Fonts.SERIF,
                                                    weight=ft.FontWeight.W_600,
                                                    size=17 if is_mobile else 18,
                                                    color=tokens["text_primary"],
                                                    expand=True,
                                                ),
                                            ],
                                        ),
                                        ft.Text(habitat_text, size=15, color=tokens["text_primary"]),
                                        ft.Text("Области обитания:" if lang == "ru" else "Вобласці пражывання:", weight=ft.FontWeight.BOLD, size=12, color=tokens["text_secondary"]),
                                        ft.Row(wrap=True, spacing=6, run_spacing=6, controls=region_chips),
                                        ft.Text("Заказники и нацпарки:" if lang == "ru" else "Заказнікі і нацпаркі:", weight=ft.FontWeight.BOLD, size=12, color=tokens["text_secondary"]),
                                        ft.Row(wrap=True, spacing=6, run_spacing=6, controls=park_chips),
                                    ],
                                ),
                            ),
                            ft.Container(
                                padding=c_pad,
                                border_radius=Radius.CARD,
                                bgcolor=tokens["surface_card"],
                                border=get_card_border(is_dark),
                                content=ft.Column(
                                    spacing=10,
                                    horizontal_alignment=ft.CrossAxisAlignment.START,
                                    controls=[
                                        ft.Row(
                                            spacing=8,
                                            controls=[
                                                ft.Icon(ft.Icons.CALENDAR_MONTH, color=tokens["primary"], size=20),
                                                ft.Text(
                                                    "Фенологический календарь" if lang == "ru" else "Феналагічны каляндар",
                                                    font_family=Fonts.SERIF,
                                                    weight=ft.FontWeight.W_600,
                                                    size=17 if is_mobile else 18,
                                                    color=tokens["text_primary"],
                                                    expand=True,
                                                ),
                                            ],
                                        ),
                                        ft.Text(
                                            "Месяцы активности в Беларуси (выделены активные):" if lang == "ru" else "Месяцы актыўнасці ў Беларусі (вылучаны актыўныя):",
                                            size=12,
                                            color=tokens["text_secondary"],
                                        ),
                                        ft.ResponsiveRow(columns=12, spacing=4, run_spacing=4, controls=phenology_chips),
                                    ],
                                ),
                            ),
                            ft.Container(
                                padding=c_pad,
                                border_radius=Radius.CARD,
                                bgcolor=ft.Colors.with_opacity(0.10, tokens["accent_crimson"]),
                                border=ft.Border.all(1, ft.Colors.with_opacity(0.35, tokens["accent_crimson"])),
                                content=ft.Column(
                                    spacing=8,
                                    horizontal_alignment=ft.CrossAxisAlignment.START,
                                    controls=[
                                        ft.Row(
                                            spacing=8,
                                            controls=[
                                                ft.Icon(ft.Icons.GAVEL, color=tokens["accent_crimson"], size=20),
                                                ft.Text(
                                                    "Охрана и закон (ст. 16.8 КоАП РБ)" if lang == "ru" else "Ахова і закон (арт. 16.8 КаАП РБ)",
                                                    font_family=Fonts.SERIF,
                                                    weight=ft.FontWeight.W_600,
                                                    color=tokens["accent_crimson"],
                                                    size=16,
                                                    expand=True,
                                                ),
                                            ],
                                        ),
                                        ft.Text(
                                            f"• Причины редкости: {limiting_text}" if lang == "ru" else f"• Прычыны рэдкасці: {limiting_text}",
                                            size=13,
                                            color=tokens["text_primary"],
                                        ),
                                        ft.Text(
                                            f"• Охранные меры: {protection_text}" if lang == "ru" else f"• Ахоўныя захады: {protection_text}",
                                            size=13,
                                            color=tokens["text_primary"],
                                        ),
                                        ft.Container(
                                            padding=10,
                                            border_radius=Radius.CHIP,
                                            bgcolor=ft.Colors.with_opacity(0.14, tokens["accent_crimson"]),
                                            content=ft.Row(
                                                tight=True,
                                                spacing=8,
                                                vertical_alignment=ft.CrossAxisAlignment.START,
                                                controls=[
                                                    ft.Icon(ft.Icons.GAVEL, size=15, color=tokens["accent_crimson"]),
                                                    ft.Text(
                                                        "Незаконное изъятие или уничтожение влечет административную ответственность по ст. 16.8 КоАП Республики Беларусь с возмещением вреда в тройном размере." if lang == "ru" else "Незаконнае знішчэнне ці канфіскацыя цягне адказнасць паводле арт. 16.8 КаАП Рэспублікі Беларусь з пакрыццём шкоды ў трохразовым памеры.",
                                                        size=12,
                                                        weight=ft.FontWeight.W_600,
                                                        color=tokens["accent_crimson"],
                                                        expand=True,
                                                    ),
                                                ],
                                            ),
                                        ),
                                    ],
                                ),
                            ),
                        ],
                    ),
                ),
            ],
        )

        self.content = self._bind_scroll_view(
            ft.ListView(
                expand=True,
                padding=ft.Padding.only(left=h_pad, right=h_pad, top=14 if is_mobile else 24, bottom=40),
                spacing=16 if is_mobile else 20,
                controls=[
                    header_nav,
                    hero_section,
                    details_grid,
                ],
            )
        )

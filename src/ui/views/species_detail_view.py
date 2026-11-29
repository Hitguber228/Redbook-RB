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
from ..theme import (
    Fonts,
    Radius,
    get_tokens,
    get_card_shadow,
    get_card_border,
    get_category_color,
    get_category_label,
)

REGION_COLORS = {
    "Брестская": ft.Colors.GREEN_700,
    "Витебская": ft.Colors.BLUE_700,
    "Гомельская": ft.Colors.AMBER_800,
    "Гродненская": ft.Colors.TEAL_700,
    "Минская": ft.Colors.PURPLE_700,
    "Могилевская": ft.Colors.ORANGE_800,
}

class SpeciesDetailView(ft.Container):
    def __init__(
        self,
        species_id: str,
        on_back: Callable[[], None],
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
    ):
        super().__init__()
        self.expand = True
        self.species_id = species_id
        self.on_back = on_back
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode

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

        # Фенологическая полоса из 12 месяцев
        phenology_chips = []
        for i in range(1, 13):
            is_active = i in sp["phenology_months"]
            phenology_chips.append(
                ft.Container(
                    expand=True,
                    height=38,
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["primary"] if is_active else tokens["bg_canvas"],
                    border=ft.Border.all(1, tokens["primary"] if is_active else tokens["border_subtle"]),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        m_names[i - 1],
                        size=11,
                        weight=ft.FontWeight.BOLD if is_active else ft.FontWeight.NORMAL,
                        color=tokens["on_primary"] if is_active else tokens["text_secondary"],
                    ),
                )
            )

        # Аудио плеер в тоне accent_slate
        audio_section = ft.Container()
        if sp.get("sound_url"):
            audio_section = ft.Container(
                padding=14,
                border_radius=Radius.INPUT,
                bgcolor=ft.Colors.with_opacity(0.12, tokens["accent_slate"]),
                border=ft.Border.all(1, ft.Colors.with_opacity(0.30, tokens["accent_slate"])),
                content=ft.Row(
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=44,
                            height=44,
                            border_radius=Radius.CHIP,
                            bgcolor=tokens["accent_slate"],
                            alignment=ft.Alignment.CENTER,
                            ink=True,
                            tooltip="Слушать запись голоса" if lang == "ru" else "Слухаць запіс голасу",
                            on_click=lambda e: self._play_audio(sp.get("sound_url")),
                            content=ft.Icon(ft.Icons.PLAY_ARROW, color=ft.Colors.WHITE, size=24),
                        ),
                        ft.Column(
                            spacing=2,
                            expand=True,
                            controls=[
                                ft.Text(
                                    "Голос вида в дикой природе" if lang == "ru" else "Голас віду ў дзікай прыродзе",
                                    weight=ft.FontWeight.BOLD,
                                    size=13,
                                    color=tokens["accent_slate"],
                                ),
                                ft.Text(
                                    sp.get("sound_title") or ("Аутентичная аудиозапись из лесов Беларуси" if lang == "ru" else "Аўтэнтычны аўдыязапіс з лясоў Беларусі"),
                                    size=12,
                                    color=tokens["text_secondary"],
                                ),
                            ],
                        ),
                    ],
                ),
            )

        # Блок сравнения с видом-двойником (с ярким акцентом для распознавания в природе)
        doubles_section = ft.Container()
        if look_alike_text:
            doubles_section = ft.Card(
                elevation=2,
                bgcolor=ft.Colors.AMBER_50,
                content=ft.Container(
                    padding=16,
                    border_radius=12,
                    border=ft.Border.all(1.5, ft.Colors.AMBER_400),
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Row(
                                spacing=8,
                                controls=[
                                    ft.Icon(ft.Icons.COMPARE_ARROWS, color=ft.Colors.AMBER_900, size=22),
                                    ft.Text(
                                        "Внимание: как отличить от видов-двойников!" if lang == "ru" else "Увага: як адрозніць ад відаў-двайнікоў!",
                                        weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.AMBER_900,
                                        size=14
                                    )
                                ]
                            ),
                            ft.Text(
                                look_alike_text,
                                size=13,
                                color=ft.Colors.AMBER_900,
                                weight=ft.FontWeight.W_500
                            )
                        ]
                    )
                )
            )

        # Чипсы областей с цветовыми маркерами
        region_chips = []
        for reg in sp["distribution_rb"]:
            reg_color = REGION_COLORS.get(reg, tokens["primary"])
            reg_display = REGION_TRANSLATIONS_BE.get(reg, reg) if lang == "be" else reg
            region_chips.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["surface_elevated"],
                    border=ft.Border.all(1, reg_color),
                    content=ft.Row(
                        tight=True,
                        spacing=4,
                        controls=[
                            ft.Icon(ft.Icons.LOCATION_ON, size=13, color=reg_color),
                            ft.Text(reg_display, size=11, weight=ft.FontWeight.BOLD, color=reg_color)
                        ]
                    )
                )
            )

        # Чипсы нацпарков
        park_chips = []
        for park in sp["national_parks"]:
            park_display = PARK_TRANSLATIONS_BE.get(park, park) if lang == "be" else park
            park_chips.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["primary_container"],
                    border=ft.Border.all(1, tokens["primary"]),
                    content=ft.Row(
                        tight=True,
                        spacing=4,
                        controls=[
                            ft.Icon(ft.Icons.PARK, size=13, color=tokens["primary"]),
                            ft.Text(park_display, size=11, weight=ft.FontWeight.W_600, color=tokens["primary"])
                        ]
                    )
                )
            )

        # Верхняя панель навигации
        header_nav = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.OutlinedButton(
                    icon=ft.Icons.ARROW_BACK,
                    content=ft.Text("Назад в каталог" if lang == "ru" else "Назад у каталог"),
                    style=ft.ButtonStyle(
                        color=tokens["primary"],
                        side=ft.BorderSide(1, tokens["border_subtle"]),
                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                    ),
                    on_click=lambda e: self.on_back(),
                ),
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=14, vertical=6),
                    border_radius=Radius.CHIP,
                    bgcolor=cat_color,
                    content=ft.Row(
                        tight=True,
                        spacing=6,
                        controls=[
                            ft.Icon(ft.Icons.SHIELD, size=15, color=ft.Colors.WHITE),
                            ft.Text(
                                get_category_label(sp["category"], lang),
                                color=ft.Colors.WHITE,
                                weight=ft.FontWeight.BOLD,
                                size=12,
                            ),
                        ],
                    ),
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

        # Блок «Охранный статус» с полосой 4px слева и заливкой 10%
        status_banner = ft.Container(
            border_radius=Radius.CARD,
            bgcolor=ft.Colors.with_opacity(0.10, cat_color),
            border=ft.Border.only(left=ft.BorderSide(4, cat_color)),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            content=ft.Column(
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Text(
                        get_category_label(sp["category"], lang),
                        size=14,
                        weight=ft.FontWeight.BOLD,
                        color=cat_color,
                    ),
                    ft.Text(
                        status_hint,
                        size=13,
                        color=tokens["text_primary"],
                    ),
                ],
            ),
        )

        # Двухколоночный блок: 5/12 чистое фото-плашка слева (без текста/градиента), 7/12 текст справа
        hero_section = ft.ResponsiveRow(
            spacing=20,
            controls=[
                ft.Container(
                    col={"sm": 12, "md": 5},
                    padding=8,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=get_card_border(is_dark),
                    content=ft.Container(
                        border_radius=Radius.PHOTO,
                        border=ft.Border.all(1, tokens["border_subtle"]),
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        content=ft.Image(
                            src=sp["image_url"],
                            height=320,
                            width=float("inf"),
                            fit="cover",
                            error_content=ft.Container(
                                height=320,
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
                ),
                ft.Container(
                    col={"sm": 12, "md": 7},
                    padding=20,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=get_card_border(is_dark),
                    content=ft.Column(
                        spacing=12,
                        horizontal_alignment=ft.CrossAxisAlignment.START,
                        controls=[
                            ft.Text(
                                title,
                                font_family=Fonts.SERIF,
                                size=26,
                                weight=ft.FontWeight.BOLD,
                                color=tokens["text_primary"],
                            ),
                            ft.Text(
                                f"{sp['name_lat']} • {subtitle_other_lang}",
                                font_family=Fonts.SERIF,
                                size=14,
                                italic=True,
                                color=tokens["text_secondary"],
                            ),
                            ft.Text(
                                f"{'Царство' if lang == 'ru' else 'Царства'}: {kingdom_name} • {'Группа' if lang == 'ru' else 'Група'}: {taxon_name}",
                                size=12,
                                weight=ft.FontWeight.W_500,
                                color=tokens["text_secondary"],
                            ),
                            status_banner,
                            ft.Text(desc, size=15, color=tokens["text_primary"]),
                            audio_section,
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
                # Левая колонка: Морфология и Двойники
                ft.Container(
                    col={"sm": 12, "md": 6},
                    content=ft.Column(
                        spacing=16,
                        controls=[
                            ft.Container(
                                padding=20,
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
                                                    size=18,
                                                    color=tokens["text_primary"],
                                                ),
                                            ],
                                        ),
                                        ft.Divider(height=1, color=tokens["border_subtle"]),
                                        ft.Text(morphology_text, size=15, color=tokens["text_primary"]),
                                    ],
                                ),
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
                                padding=20,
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
                                                    size=18,
                                                    color=tokens["text_primary"],
                                                ),
                                            ],
                                        ),
                                        ft.Text(habitat_text, size=15, color=tokens["text_primary"]),
                                        ft.Text("Области обитания:" if lang == "ru" else "Вобласці пражывання:", weight=ft.FontWeight.BOLD, size=12, color=tokens["text_secondary"]),
                                        ft.Row(wrap=True, spacing=6, controls=region_chips),
                                        ft.Text("Заказники и нацпарки:" if lang == "ru" else "Заказнікі і нацпаркі:", weight=ft.FontWeight.BOLD, size=12, color=tokens["text_secondary"]),
                                        ft.Row(wrap=True, spacing=6, controls=park_chips),
                                    ],
                                ),
                            ),
                            ft.Container(
                                padding=20,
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
                                                    size=18,
                                                    color=tokens["text_primary"],
                                                ),
                                            ],
                                        ),
                                        ft.Text(
                                            "Месяцы активности в Беларуси (выделены активные):" if lang == "ru" else "Месяцы актыўнасці ў Беларусі (вылучаны актыўныя):",
                                            size=12,
                                            color=tokens["text_secondary"],
                                        ),
                                        ft.Row(spacing=4, controls=phenology_chips),
                                    ],
                                ),
                            ),
                            ft.Container(
                                padding=20,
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

        self.content = ft.ListView(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=20, vertical=20),
            spacing=18,
            controls=[
                header_nav,
                hero_section,
                details_grid,
                ft.Container(height=24),
            ],
        )

    def _play_audio(self, url: Optional[str]):
        if not url:
            return
        open_target(url, self.page)

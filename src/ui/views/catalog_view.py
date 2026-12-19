import asyncio
import math
import flet as ft
from typing import Callable, Optional, Dict, Any, List, Tuple
from ...database.db import db_manager
from ...database.species_be_data import SPECIES_BE_TRANSLATIONS
from ...domain_constants import canonicalize_region, format_region_label
from ..base_view import BaseViewMixin
from ..theme import (
    Fonts,
    Radius,
    get_card_border,
    get_category_color,
    get_category_style,
    get_elevated_shadow,
)


class CatalogView(BaseViewMixin, ft.Container):
    def __init__(
        self,
        on_select_species: Callable[[str], None],
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
        initial_width: Optional[float] = None,
    ):
        super().__init__()
        self._init_scroll_tracker()
        self.expand = True
        self.on_select_species = on_select_species
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self.search_query = ""
        self.selected_category: Optional[str] = None
        self.selected_kingdom: Optional[str] = None
        self.selected_taxon: Optional[str] = None
        self.selected_biotope: Optional[str] = None
        self.selected_region: Optional[str] = None
        self.selected_national_park: Optional[str] = None
        self.sort_by: str = "name_asc"
        self.bookmarks_only: bool = False
        self.visible_count: int = 18
        self._rendered_species_count: int = 0
        self._search_seq: int = 0
        self.filters_expanded: bool = False
        self._viewport_width: Optional[float] = float(initial_width) if initial_width else None
        self._last_tier: Optional[str] = None
        self._total_species_count: int = 515
        self._mobile_sheet_list: Optional[ft.ListView] = None
        self._mobile_sheet_btn_text: Optional[ft.Text] = None

        self._build_ui()

    def will_unmount(self) -> None:
        self._search_seq += 1
        super_unmount = getattr(super(), "will_unmount", None)
        if callable(super_unmount):
            super_unmount()

    def refresh_bookmarks_state(self) -> None:
        """Синхронизирует список и счётчики при изменении избранного на других экранах."""
        if self.bookmarks_only:
            self._build_ui()
            self._safe_update()

    def _get_tier(self, width: Optional[float] = None) -> str:
        w = width if width is not None else self._get_width()
        if w >= 1024:
            return "desktop"
        if w >= 640:
            return "tablet"
        if w >= 480:
            return "mobile_sm"
        return "mobile_xs"

    def on_viewport_resize(self, width: Optional[float]):
        if width is None:
            return
        self._viewport_width = float(width)
        new_tier = self._get_tier(self._viewport_width)
        if new_tier != self._last_tier:
            self._build_ui()
            self._safe_update()

    def _anim_ms(self, ms: int) -> int:
        try:
            if self.page and getattr(self.page, "disable_animations", False):
                return 0
        except RuntimeError:
            pass
        return ms

    def _anim(self, ms: int, curve: ft.AnimationCurve) -> ft.Animation:
        return ft.Animation(self._anim_ms(ms), curve)

    def _build_ui(self):
        lang = self.get_language()
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.bgcolor = tokens["bg_canvas"]

        tier = self._get_tier()
        self._last_tier = tier
        is_desktop = tier == "desktop"
        is_tablet = tier == "tablet"
        is_mobile = tier in ("mobile_sm", "mobile_xs")
        is_narrow_mobile = tier == "mobile_xs"

        body_font_size = 13 if is_mobile else 14
        row_gap = 12

        # Подсчет активных детальных фильтров
        adv_active_count = sum([
            1 if self.selected_taxon else 0,
            1 if self.selected_region else 0,
            1 if self.selected_biotope else 0,
            1 if self.selected_national_park else 0,
            1 if self.bookmarks_only else 0,
            1 if self.sort_by != "name_asc" else 0,
        ])
        total_active_count = (
            adv_active_count
            + (1 if self.selected_kingdom else 0)
            + (1 if self.selected_category else 0)
            + (1 if self.search_query else 0)
        )
        counts = db_manager.get_catalog_counts()
        self._total_species_count = counts["total"]
        k_counts = counts["kingdom"]
        c_counts = counts["category"]
        t_counts = counts["taxon_group"]
        b_counts = counts["biotope"]

        # 1. Поисковая строка (44px, r=10) + кнопка «Фильтры» (44px, r=10)
        self.search_field = ft.TextField(
            hint_text="Поиск по названию или латыни" if lang == "ru" else "Пошук па назве ці латыні",
            hint_style=ft.TextStyle(font_family=Fonts.SANS_400, size=body_font_size, color=tokens["text_secondary"]),
            text_style=ft.TextStyle(font_family=Fonts.SANS_500, size=body_font_size, color=tokens["text_primary"]),
            prefix_icon=ft.Icons.SEARCH,
            height=44,
            border_radius=10,
            filled=True,
            fill_color=tokens["surface_elevated"],
            border_color=tokens["input_border"],
            hover_color=tokens["surface_elevated"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            border_width=1,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            value=self.search_query,
            on_change=self._on_search_change,
            suffix=ft.IconButton(
                icon=ft.Icons.CLOSE,
                icon_size=16,
                icon_color=tokens["text_secondary"],
                tooltip="Очистить поиск" if lang == "ru" else "Ачысціць пошук",
                on_click=self._clear_search,
                visible=bool(self.search_query),
            ),
            expand=True,
        )

        filter_btn_active = (self.filters_expanded and not is_mobile) or (adv_active_count > 0)
        badge_scale = 1.0 if adv_active_count > 0 else 0.8
        filter_badge = ft.Container(
            width=18,
            height=18,
            border_radius=9,
            bgcolor=tokens["primary"],
            alignment=ft.Alignment.CENTER,
            visible=adv_active_count > 0,
            scale=badge_scale,
            animate_scale=self._anim(160, ft.AnimationCurve.EASE_OUT),
            content=ft.Text(
                str(adv_active_count),
                font_family=Fonts.SANS_600,
                size=11,
                color=tokens["on_primary"],
            ),
        )
        chevron_icon = ft.Container(
            rotate=math.pi if (self.filters_expanded and not is_mobile) else 0.0,
            animate_rotation=self._anim(200, ft.AnimationCurve.EASE_IN_OUT),
            content=ft.Icon(
                ft.Icons.KEYBOARD_ARROW_DOWN,
                size=18,
                color=tokens["primary"] if filter_btn_active else tokens["text_secondary"],
            ),
        )

        filter_toggle_btn = ft.Container(
            height=44,
            padding=ft.Padding.symmetric(horizontal=14, vertical=0),
            border_radius=10,
            bgcolor=tokens["primary_container"] if filter_btn_active else tokens["surface_card"],
            border=ft.Border.all(
                1.5 if filter_btn_active else 1,
                tokens["primary"] if filter_btn_active else tokens["border_subtle"],
            ),
            animate=self._anim(160, ft.AnimationCurve.EASE_OUT),
            animate_scale=self._anim(100, ft.AnimationCurve.EASE_OUT),
            ink=True,
            on_hover=lambda e: self._hover_border(e, filter_btn_active, tokens),
            on_click=self._toggle_filters_panel,
            tooltip="Параметры фильтрации" if lang == "ru" else "Параметры фільтрацыі",
            alignment=ft.Alignment.CENTER,
            content=ft.Row(
                tight=True,
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(
                        ft.Icons.TUNE,
                        size=18,
                        color=tokens["primary"] if filter_btn_active else tokens["text_primary"],
                    ),
                    ft.Text(
                        "Фильтры" if lang == "ru" else "Фільтры",
                        font_family=Fonts.SANS_500,
                        size=body_font_size,
                        color=tokens["primary"] if filter_btn_active else tokens["text_primary"],
                    ),
                    *([filter_badge] if adv_active_count > 0 else []),
                    chevron_icon,
                ],
            ),
        )

        top_search_row = ft.Row(
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[self.search_field, filter_toggle_btn],
        )

        # 2. Ряд 1: Сегмент-контрол царств (по центру на вертикальной оси)
        total_sp = counts["total"]
        anim_cnt = k_counts.get("animals", 0)
        plant_cnt = k_counts.get("plants", 0)
        fungi_cnt = k_counts.get("fungi", 0)
        all_label = ("Все" if is_narrow_mobile else "Все виды") if lang == "ru" else ("Усе" if is_narrow_mobile else "Усе віды")
        kingdom_items = [
            (None, all_label, total_sp, ft.Icons.ALL_INCLUSIVE),
            ("animals", "Животные" if lang == "ru" else "Жывёлы", anim_cnt, ft.Icons.PETS),
            ("plants", "Растения" if lang == "ru" else "Расліны", plant_cnt, ft.Icons.ECO),
            ("fungi", "Грибы" if lang == "ru" else "Грыбы", fungi_cnt, ft.Icons.FOREST),
        ]

        segment_height = 48 if is_narrow_mobile else 36
        segment_container_height = 56 if is_narrow_mobile else 44
        kingdom_segments = []
        for k_id, k_name, k_cnt, k_icon in kingdom_items:
            is_sel = self.selected_kingdom == k_id
            count_color = tokens["on_primary_muted"] if is_sel else tokens["text_secondary"]
            name_color = tokens["on_primary"] if is_sel else tokens["text_primary"]

            if is_narrow_mobile:
                seg_content = ft.Column(
                    spacing=1,
                    alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            k_name,
                            font_family=Fonts.SANS_500,
                            size=12,
                            color=name_color,
                            max_lines=1,
                            no_wrap=True,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Text(
                            str(k_cnt),
                            font_family=Fonts.SANS_500,
                            size=11,
                            color=count_color,
                        ),
                    ],
                )
            else:
                seg_content = ft.Row(
                    tight=True,
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(k_icon, size=15, color=name_color),
                        ft.Text(
                            k_name,
                            font_family=Fonts.SANS_500,
                            size=body_font_size,
                            color=name_color,
                            max_lines=1,
                        ),
                        ft.Text(
                            f"({k_cnt})",
                            font_family=Fonts.SANS_500,
                            size=12,
                            color=count_color,
                        ),
                    ],
                )

            kingdom_segments.append(
                ft.Container(
                    height=segment_height,
                    expand=is_narrow_mobile,
                    padding=ft.Padding.symmetric(horizontal=6 if is_narrow_mobile else 12, vertical=0),
                    border_radius=6,
                    bgcolor=tokens["primary"] if is_sel else ft.Colors.TRANSPARENT,
                    animate=self._anim(220, ft.AnimationCurve.EASE_IN_OUT),
                    alignment=ft.Alignment.CENTER,
                    ink=True,
                    on_click=lambda e, k=k_id: self._select_kingdom(k),
                    content=seg_content,
                )
            )

        kingdom_box = ft.Container(
            height=segment_container_height,
            padding=ft.Padding.all(4),
            border_radius=10,
            bgcolor=tokens["surface_card"],
            border=ft.Border.all(1, tokens["border_subtle"]),
            expand=is_narrow_mobile,
            content=ft.Row(
                tight=not is_narrow_mobile,
                spacing=2,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=kingdom_segments,
            ),
        )
        kingdom_row = ft.Row(
            alignment=ft.MainAxisAlignment.CENTER,
            controls=[kingdom_box],
        )

        # 3. Ряд 2: Чипы категорий охраны (строго одна строка, 36px, r=6, закладка 20x20 r=4)
        c1, c2, c3, c4 = c_counts.get("I", 0), c_counts.get("II", 0), c_counts.get("III", 0), c_counts.get("IV", 0)
        cat_specs = [
            (
                None,
                "Все категории" if lang == "ru" else "Усе катэгорыі",
                "Все" if lang == "ru" else "Усе",
                total_sp,
                None,
                "Все категории охраны" if lang == "ru" else "Усе катэгорыі аховы",
            ),
            (
                "I",
                "На грани исчезновения" if lang == "ru" else "На мяжы знікнення",
                "На грани" if lang == "ru" else "На мяжы",
                c1,
                "I",
                "I — На грани исчезновения (CR)" if lang == "ru" else "I — На мяжы знікнення (CR)",
            ),
            (
                "II",
                "Исчезающие" if lang == "ru" else "Знікаючыя",
                "Исчезающие" if lang == "ru" else "Знікаючыя",
                c2,
                "II",
                "II — Исчезающие (EN)" if lang == "ru" else "II — Знікаючыя (EN)",
            ),
            (
                "III",
                "Уязвимые" if lang == "ru" else "Уразлівыя",
                "Уязвимые" if lang == "ru" else "Уразлівыя",
                c3,
                "III",
                "III — Уязвимые (VU)" if lang == "ru" else "III — Уразлівыя (VU)",
            ),
            (
                "IV",
                "Требуют контроля" if lang == "ru" else "Патрабуюць кантролю",
                "Контроль" if lang == "ru" else "Кантроль",
                c4,
                "IV",
                "IV — Требуют контроля (NT)" if lang == "ru" else "IV — Патрабуюць кантролю (NT)",
            ),
        ]

        cat_chips = []
        selected_cat_key = f"cat_{self.selected_category or 'all'}"
        for c_id, full_label, short_label, c_cnt, roman, c_tooltip in cat_specs:
            is_sel = self.selected_category == c_id
            chip_label = full_label if is_desktop else short_label
            chip_pad = 10 if is_desktop else 8

            if c_id is not None:
                c_style = get_category_style(c_id, is_dark)
                solid_bg = c_style["solid"]
                on_solid_color = c_style["on_solid"]
                chip_bg = c_style["tint"] if is_sel else tokens["surface_card"]
                chip_border_color = c_style["solid"] if is_sel else tokens["border_subtle"]
                label_color = c_style["on_tint"] if is_sel else tokens["text_primary"]
                cnt_color = c_style["on_tint"] if is_sel else tokens["text_secondary"]
            else:
                solid_bg = None
                on_solid_color = tokens["on_primary"]
                chip_bg = tokens["primary_container"] if is_sel else tokens["surface_card"]
                chip_border_color = tokens["primary"] if is_sel else tokens["border_subtle"]
                label_color = tokens["primary"] if is_sel else tokens["text_primary"]
                cnt_color = tokens["primary"] if is_sel else tokens["text_secondary"]

            badge_ctrl = []
            if roman and solid_bg:
                badge_ctrl.append(
                    ft.Container(
                        width=20,
                        height=20,
                        border_radius=4,
                        bgcolor=solid_bg,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Text(
                            roman,
                            font_family=Fonts.SANS_600,
                            size=11,
                            color=on_solid_color,
                        ),
                    )
                )

            count_ctrl = []
            if c_id is not None:
                count_ctrl.append(
                    ft.Text(
                        str(c_cnt),
                        font_family=Fonts.SANS_500,
                        size=12,
                        color=cnt_color,
                    )
                )

            chip_btn = ft.Container(
                key=f"cat_{c_id or 'all'}",
                height=36,
                padding=ft.Padding.symmetric(horizontal=chip_pad, vertical=0),
                border_radius=6,
                bgcolor=chip_bg,
                border=ft.Border.all(1.5 if is_sel else 1, chip_border_color),
                animate=self._anim(160, ft.AnimationCurve.EASE_OUT),
                animate_scale=self._anim(100, ft.AnimationCurve.EASE_OUT),
                tooltip=c_tooltip,
                ink=True,
                on_hover=lambda e, sel=is_sel: self._hover_border(e, sel, tokens),
                on_click=lambda e, c=c_id: self._select_category(c),
                alignment=ft.Alignment.CENTER,
                content=ft.Row(
                    tight=True,
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        *badge_ctrl,
                        ft.Text(
                            chip_label,
                            font_family=Fonts.SANS_500,
                            size=body_font_size,
                            color=label_color,
                            max_lines=1,
                        ),
                        *count_ctrl,
                    ],
                ),
            )
            cat_chips.append(
                ft.Container(
                    padding=ft.Padding.symmetric(vertical=4 if is_mobile else 0),
                    content=chip_btn,
                )
            )

        self._category_scroll_row = ft.Row(
            wrap=False,
            tight=not is_mobile,
            scroll=ft.ScrollMode.HIDDEN if is_mobile else ft.ScrollMode.ADAPTIVE,
            spacing=8 if is_desktop else 6,
            alignment=ft.MainAxisAlignment.START if is_mobile else ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=cat_chips,
        )

        if is_mobile:
            fade_left = ft.Container(
                width=16,
                left=0,
                top=0,
                bottom=0,
                ignore_interactions=True,
                gradient=ft.LinearGradient(
                    begin=ft.Alignment.CENTER_LEFT,
                    end=ft.Alignment.CENTER_RIGHT,
                    colors=[tokens["bg_canvas"], ft.Colors.with_opacity(0.0, tokens["bg_canvas"])],
                ),
            )
            fade_right = ft.Container(
                width=16,
                right=0,
                top=0,
                bottom=0,
                ignore_interactions=True,
                gradient=ft.LinearGradient(
                    begin=ft.Alignment.CENTER_RIGHT,
                    end=ft.Alignment.CENTER_LEFT,
                    colors=[tokens["bg_canvas"], ft.Colors.with_opacity(0.0, tokens["bg_canvas"])],
                ),
            )
            category_row = ft.Stack(
                height=44,
                controls=[
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=4),
                        content=self._category_scroll_row,
                    ),
                    fade_left,
                    fade_right,
                ],
            )
        else:
            category_row = ft.Container(
                alignment=ft.Alignment.CENTER,
                content=self._category_scroll_row,
            )

        # 4. Опции детальных фильтров (ПК, планшет, мобильный лист)
        taxon_options_ru = [
            ("all", "Все таксоны"),
            ("mammals", f"Млекопитающие ({t_counts.get('mammals', 0)})"),
            ("birds", f"Птицы ({t_counts.get('birds', 0)})"),
            ("amphibians", f"Земноводные ({t_counts.get('amphibians', 0)})"),
            ("reptiles", f"Пресмыкающиеся ({t_counts.get('reptiles', 0)})"),
            ("fish", f"Рыбы и миноги ({t_counts.get('fish', 0)})"),
            ("insects", f"Насекомые ({t_counts.get('insects', 0)})"),
            ("invertebrates", f"Беспозвоночные ({t_counts.get('invertebrates', 0)})"),
            ("vascular_plants", f"Сосудистые растения ({t_counts.get('vascular_plants', 0)})"),
            ("mosses", f"Мхи ({t_counts.get('mosses', 0)})"),
            ("algae", f"Водоросли ({t_counts.get('algae', 0)})"),
            ("mushrooms", f"Грибы ({t_counts.get('mushrooms', 0)})"),
            ("lichens", f"Лишайники ({t_counts.get('lichens', 0)})"),
        ]
        taxon_options_be = [
            ("all", "Усе таксоны"),
            ("mammals", f"Млекакормячыя ({t_counts.get('mammals', 0)})"),
            ("birds", f"Птушкі ({t_counts.get('birds', 0)})"),
            ("amphibians", f"Земнаводныя ({t_counts.get('amphibians', 0)})"),
            ("reptiles", f"Паўзуны ({t_counts.get('reptiles', 0)})"),
            ("fish", f"Рыбы і міногі ({t_counts.get('fish', 0)})"),
            ("insects", f"Насякомыя ({t_counts.get('insects', 0)})"),
            ("invertebrates", f"Беспазваночныя ({t_counts.get('invertebrates', 0)})"),
            ("vascular_plants", f"Сасудзістыя расліны ({t_counts.get('vascular_plants', 0)})"),
            ("mosses", f"Мохі ({t_counts.get('mosses', 0)})"),
            ("algae", f"Водарасці ({t_counts.get('algae', 0)})"),
            ("mushrooms", f"Грыбы ({t_counts.get('mushrooms', 0)})"),
            ("lichens", f"Лішайнікі ({t_counts.get('lichens', 0)})"),
        ]
        t_opts = taxon_options_ru if lang == "ru" else taxon_options_be
        current_taxon_val = self.selected_taxon if self.selected_taxon else "all"

        self.selected_region = canonicalize_region(self.selected_region)
        region_options_ru = [
            ("all", "Все области Беларуси"),
            ("Брестская", "Брестская область"),
            ("Витебская", "Витебская область"),
            ("Гомельская", "Гомельская область"),
            ("Гродненская", "Гродненская область"),
            ("Минская", "Минская область"),
            ("Могилевская", "Могилёвская область"),
        ]
        region_options_be = [
            ("all", "Усе вобласці Беларусі"),
            ("Брестская", "Брэсцкая вобласць"),
            ("Витебская", "Віцебская вобласць"),
            ("Гомельская", "Гомельская вобласць"),
            ("Гродненская", "Гродзенская вобласць"),
            ("Минская", "Мінская вобласць"),
            ("Могилевская", "Магілёўская вобласць"),
        ]
        reg_opts = region_options_ru if lang == "ru" else region_options_be
        current_reg_val = self.selected_region if self.selected_region else "all"

        biotope_options_ru = [
            ("all", "Все биотопы"),
            ("forest", f"Леса и дубравы ({b_counts.get('forest', 0)})"),
            ("aquatic", f"Водотоки и озёра ({b_counts.get('aquatic', 0)})"),
            ("wetland", f"Болота и торфяники ({b_counts.get('wetland', 0)})"),
            ("meadow", f"Пойменные луга ({b_counts.get('meadow', 0)})"),
        ]
        biotope_options_be = [
            ("all", "Усе біятопы"),
            ("forest", f"Лясы і дубровы ({b_counts.get('forest', 0)})"),
            ("aquatic", f"Вадатокі і азёры ({b_counts.get('aquatic', 0)})"),
            ("wetland", f"Балоты і тарфянікі ({b_counts.get('wetland', 0)})"),
            ("meadow", f"Поймавыя лугі ({b_counts.get('meadow', 0)})"),
        ]
        b_opts = biotope_options_ru if lang == "ru" else biotope_options_be
        current_biotope_val = self.selected_biotope if self.selected_biotope else "all"

        park_options_ru = [
            ("all", "Все ООПТ и нацпарки"),
            ("Беловежская пуща", "НП «Беловежская пуща»"),
            ("Березинский", "Березинский биосферный заповедник"),
            ("Припятский", "НП «Припятский»"),
            ("Браславские", "НП «Браславские озера»"),
            ("Нарочанский", "НП «Нарочанский»"),
            ("Споровский", "Заказник «Споровский»"),
            ("Налибокская", "Заказник «Налибокская пуща»"),
            ("Красный Бор", "Заказник «Красный Бор»"),
            ("Званец", "Заказник «Званец»"),
            ("Освейский", "Заказник «Освейский»"),
            ("Полесский радиационно", "Полесский радиац.-экол. зап."),
        ]
        park_options_be = [
            ("all", "Усе АПТ і нацпаркі"),
            ("Беловежская пуща", "НП «Белавежская пушча»"),
            ("Березинский", "Бярэзінскі запаведнік"),
            ("Припятский", "НП «Прыпяцкі»"),
            ("Браславские", "НП «Браслаўскія азёры»"),
            ("Нарочанский", "НП «Нарачанскі»"),
            ("Споровский", "Заказнік «Спораўскі»"),
            ("Налибокская", "Заказнік «Налібоцкая пушча»"),
            ("Красный Бор", "Заказнік «Чырвоны Бор»"),
            ("Званец", "Заказнік «Званец»"),
            ("Освейский", "Заказнік «Асвейскі»"),
            ("Полесский радиационно", "Палескі радыяц.-экал. зап."),
        ]
        p_opts = park_options_ru if lang == "ru" else park_options_be
        current_park_val = self.selected_national_park if self.selected_national_park else "all"

        sort_options_ru = [
            ("name_asc", "По алфавиту (А–Я)"),
            ("name_desc", "В обратном порядке (Я–А)"),
            ("category_asc", "По степени угрозы (I → IV)"),
            ("category_desc", "По степени угрозы (IV → I)"),
            ("regions_desc", "По широте ареала (числу обл.)"),
        ]
        sort_options_be = [
            ("name_asc", "Па алфавіце (А–Я)"),
            ("name_desc", "У адваротным парадку (Я–А)"),
            ("category_asc", "Па ўзроўні пагрозы (I → IV)"),
            ("category_desc", "Па ўзроўні пагрозы (IV → I)"),
            ("regions_desc", "Па шырыні арэала (колькасці вобл.)"),
        ]
        s_opts = sort_options_ru if lang == "ru" else sort_options_be

        # Сохраняем ссылки на кастомные селекты (и поддерживаем обратную совместимость атрибутов)
        self.taxon_dropdown = self._build_select_field(
            label="Таксономическая группа" if lang == "ru" else "Таксанамічная група",
            icon=ft.Icons.CATEGORY_OUTLINED,
            options=t_opts,
            value=current_taxon_val,
            default_value="all",
            on_select_value=self._select_taxon_value,
            on_clear=self._clear_taxon,
            searchable=True,
            tokens=tokens,
            is_mobile=is_mobile,
            lang=lang,
        )
        self.region_dropdown = self._build_select_field(
            label="Область" if lang == "ru" else "Вобласць",
            icon=ft.Icons.MAP_OUTLINED,
            options=reg_opts,
            value=current_reg_val,
            default_value="all",
            on_select_value=self._select_region_value,
            on_clear=self._clear_region,
            searchable=False,
            tokens=tokens,
            is_mobile=is_mobile,
            lang=lang,
        )
        self.biotope_dropdown = self._build_select_field(
            label="Биотоп" if lang == "ru" else "Біятоп",
            icon=ft.Icons.FOREST_OUTLINED,
            options=b_opts,
            value=current_biotope_val,
            default_value="all",
            on_select_value=self._select_biotope_value,
            on_clear=self._clear_biotope,
            searchable=False,
            tokens=tokens,
            is_mobile=is_mobile,
            lang=lang,
        )
        self.park_dropdown = self._build_select_field(
            label="Заповедник или парк" if lang == "ru" else "Запаведнік ці парк",
            icon=ft.Icons.PARK_OUTLINED,
            options=p_opts,
            value=current_park_val,
            default_value="all",
            on_select_value=self._select_park_value,
            on_clear=self._clear_park,
            searchable=True,
            tokens=tokens,
            is_mobile=is_mobile,
            lang=lang,
        )
        self.sort_dropdown = self._build_select_field(
            label="Сортировка" if lang == "ru" else "Сартаванне",
            icon=ft.Icons.SORT,
            options=s_opts,
            value=self.sort_by,
            default_value="name_asc",
            on_select_value=self._select_sort_value,
            on_clear=lambda: self._select_sort_value("name_asc"),
            searchable=False,
            tokens=tokens,
            is_mobile=is_mobile,
            lang=lang,
        )

        # Тумблер Row 2 (48px, r=10, подпись 12/500 сверху для выравнивания в линию)
        bookmark_toggle = self._build_toggle_field(
            label="Показать только" if lang == "ru" else "Паказаць толькі",
            text="Избранное" if lang == "ru" else "Абранае",
            icon=ft.Icons.BOOKMARK if self.bookmarks_only else ft.Icons.BOOKMARK_BORDER,
            active=self.bookmarks_only,
            on_click=self._toggle_bookmarks_filter,
            tokens=tokens,
            body_font_size=body_font_size,
        )

        panel_col_gap = 16 if (is_desktop or is_tablet) else 12
        panel_padding = 20 if is_desktop else 16
        self._panel_fields_col = ft.Column(
            spacing=panel_col_gap,
            controls=[
                ft.ResponsiveRow(
                    spacing=panel_col_gap,
                    run_spacing=panel_col_gap,
                    controls=[
                        ft.Container(col={"sm": 12, "md": 6, "lg": 3}, content=self.taxon_dropdown),
                        ft.Container(col={"sm": 12, "md": 6, "lg": 3}, content=self.region_dropdown),
                        ft.Container(col={"sm": 12, "md": 6, "lg": 3}, content=self.biotope_dropdown),
                        ft.Container(col={"sm": 12, "md": 6, "lg": 3}, content=self.park_dropdown),
                    ],
                ),
                ft.ResponsiveRow(
                    spacing=panel_col_gap,
                    run_spacing=panel_col_gap,
                    vertical_alignment=ft.CrossAxisAlignment.END,
                    controls=[
                        ft.Container(col={"sm": 12, "md": 6, "lg": 3}, content=self.sort_dropdown),
                        ft.Container(col={"sm": 12, "md": 6, "lg": 3}, content=bookmark_toggle),
                    ],
                ),
            ],
        )

        # На ПК/планшете панель раскрывается под статус-строкой, на мобильном открывается в BottomSheet
        filter_panel = ft.Container(
            visible=self.filters_expanded and not is_mobile,
            padding=panel_padding,
            border_radius=12,
            bgcolor=tokens["surface_card"],
            border=ft.Border.all(1, tokens["border_subtle"]),
            animate=self._anim(260 if self.filters_expanded else 220, ft.AnimationCurve.EASE_IN_OUT),
            content=None if is_mobile else self._panel_fields_col,
        )
        self._sync_open_mobile_sheet()

        # 5. Статус-строка: Найдено N из 515 + выбранная категория + чипы применённых детальных фильтров + Сбросить всё
        self.count_text = ft.Text(
            "",
            font_family=Fonts.SANS_500,
            size=13,
            color=tokens["text_secondary"],
        )
        self._count_switcher = ft.AnimatedSwitcher(
            content=self.count_text,
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=self._anim_ms(150),
            reverse_duration=self._anim_ms(150),
        )

        status_items: List[ft.Control] = [self._count_switcher]

        if self.selected_category:
            cat_full_map = {
                "I": "I — На грани исчезновения" if lang == "ru" else "I — На мяжы знікнення",
                "II": "II — Исчезающие" if lang == "ru" else "II — Знікаючыя",
                "III": "III — Уязвимые" if lang == "ru" else "III — Уразлівыя",
                "IV": "IV — Требуют контроля" if lang == "ru" else "IV — Патрабуюць кантролю",
            }
            status_items.append(
                ft.Text(
                    f"• {cat_full_map.get(self.selected_category, self.selected_category)}",
                    font_family=Fonts.SANS_400,
                    size=13,
                    color=tokens["text_secondary"],
                )
            )

        applied_chips: List[ft.Control] = []
        if self.selected_taxon:
            t_label = dict(t_opts).get(self.selected_taxon, self.selected_taxon).split(" (")[0]
            applied_chips.append(self._create_active_tag(t_label, lambda e: self._clear_taxon(), tokens))
        if self.selected_region:
            reg_chip_txt = format_region_label(self.selected_region, lang, with_suffix=True)
            applied_chips.append(self._create_active_tag(reg_chip_txt, lambda e: self._clear_region(), tokens))
        if self.selected_biotope:
            b_dict = {"forest": "Леса", "aquatic": "Водные", "wetland": "Болота", "meadow": "Луга"} if lang == "ru" else {"forest": "Лясы", "aquatic": "Водныя", "wetland": "Балоты", "meadow": "Лугі"}
            applied_chips.append(self._create_active_tag(b_dict.get(self.selected_biotope, self.selected_biotope), lambda e: self._clear_biotope(), tokens))
        if self.selected_national_park:
            p_label = dict(p_opts).get(self.selected_national_park, self.selected_national_park)
            applied_chips.append(self._create_active_tag(p_label, lambda e: self._clear_park(), tokens))
        if self.sort_by != "name_asc":
            s_label = dict(s_opts).get(self.sort_by, self.sort_by)
            applied_chips.append(self._create_active_tag(s_label, lambda e: self._select_sort_value("name_asc"), tokens))
        if self.bookmarks_only:
            applied_chips.append(self._create_active_tag("Избранное" if lang == "ru" else "Абранае", self._toggle_bookmarks_filter, tokens))

        status_items.extend(applied_chips)

        self.reset_all_btn = ft.Container(
            visible=total_active_count > 0,
            padding=ft.Padding.symmetric(horizontal=6, vertical=4),
            border_radius=6,
            ink=True,
            on_click=self._reset_all_filters,
            content=ft.Text(
                "Сбросить всё" if lang == "ru" else "Скінуць усё",
                font_family=Fonts.SANS_500,
                size=13,
                color=tokens["primary"],
            ),
        )

        status_row = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(
                    expand=True,
                    content=ft.Row(
                        wrap=True,
                        spacing=8,
                        run_spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=status_items,
                    ),
                ),
                self.reset_all_btn,
            ],
        )

        # 6. Сетка карточек видов
        self.grid_container = ft.ResponsiveRow(
            spacing=18,
            run_spacing=18,
            animate_opacity=self._anim(150, ft.AnimationCurve.EASE_OUT),
        )

        self._refresh_species_list()

        registry_gap = 20 if is_mobile else 24

        self.content = self._bind_scroll_view(ft.ListView(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=16 if is_mobile else 20, vertical=16 if is_mobile else 20),
            spacing=0,
            controls=[
                top_search_row,
                ft.Container(height=row_gap),
                kingdom_row,
                ft.Container(height=row_gap),
                category_row,
                ft.Container(height=row_gap),
                status_row,
                ft.Container(height=row_gap if (self.filters_expanded and not is_mobile) else 0),
                filter_panel,
                ft.Container(height=registry_gap),
                ft.Text(
                    "Реестр Красной книги Республики Беларусь (ред. 2025)" if lang == "ru" else "Рэестр Чырвонай кнігі Рэспублікі Беларусь (рэд. 2025)",
                    font_family=Fonts.SERIF,
                    size=15,
                    weight=ft.FontWeight.BOLD,
                    color=tokens["text_primary"],
                ),
                ft.Container(height=14),
                self.grid_container,
                ft.Container(height=32),
            ],
        ))

        # Автопрокрутка активного чипа категории в видимую область на мобильном
        if is_mobile and self.selected_category:
            self._schedule_scroll_to_key(
                self._category_scroll_row,
                selected_cat_key,
                duration_ms=self._anim_ms(240),
            )

    def _hover_border(self, e: ft.HoverEvent, is_active: bool, tokens: Dict[str, Any]):
        if is_active:
            return
        hovered = str(e.data).lower() == "true"
        e.control.border = ft.Border.all(
            1,
            tokens["input_border_hover"] if hovered else tokens["input_border"],
        )
        try:
            e.control.update()
        except RuntimeError:
            pass

    def _build_select_field(
        self,
        label: str,
        icon: Any,
        options: List[Tuple[str, str]],
        value: str,
        default_value: str,
        on_select_value: Callable[[str], None],
        on_clear: Callable[[], None],
        searchable: bool,
        tokens: Dict[str, Any],
        is_mobile: bool,
        lang: str,
    ) -> ft.Column:
        is_active = value != default_value
        display_text = dict(options).get(value, options[0][1] if options else "")
        font_sz = 13 if is_mobile else 14
        is_dark = tokens["is_dark"]

        box_bg = tokens["primary_container"] if is_active else tokens["surface_elevated"]
        box_border = ft.Border.all(
            1.5 if is_active else 1,
            tokens["primary"] if is_active else tokens["input_border"],
        )
        text_color = tokens["primary"] if is_active else tokens["text_primary"]
        icon_color = tokens["primary"] if is_active else tokens["text_secondary"]

        clear_ctrl = (
            ft.Container(
                width=32,
                height=32,
                border_radius=6,
                alignment=ft.Alignment.CENTER,
                ink=True,
                tooltip="Сбросить" if lang == "ru" else "Скінуць",
                on_click=lambda e: on_clear(),
                content=ft.Icon(ft.Icons.CLOSE, size=16, color=tokens["primary"]),
            )
            if is_active
            else None
        )

        trigger_row = ft.Row(
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(icon, size=18, color=icon_color),
                ft.Text(
                    display_text,
                    font_family=Fonts.SANS_500,
                    size=font_sz,
                    color=text_color,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    expand=True,
                ),
                ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=18, color=icon_color),
            ],
        )

        use_modal_picker = is_mobile or searchable
        if use_modal_picker:
            main_trigger = ft.Container(
                expand=True,
                height=48,
                padding=ft.Padding.only(left=12, right=4 if is_active else 12),
                alignment=ft.Alignment.CENTER_LEFT,
                ink=True,
                on_click=lambda e: self._open_select_picker(
                    label=label,
                    options=options,
                    current_value=value,
                    searchable=searchable,
                    on_select_value=on_select_value,
                    is_mobile=is_mobile,
                    lang=lang,
                ),
                content=trigger_row,
            )
        else:
            menu_items = []
            for opt_val, opt_label in options:
                opt_sel = opt_val == value
                menu_items.append(
                    ft.PopupMenuItem(
                        height=44,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=0),
                        on_click=lambda e, v=opt_val: on_select_value(v),
                        content=ft.Row(
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    opt_label,
                                    font_family=Fonts.SANS_500,
                                    size=font_sz,
                                    color=tokens["primary"] if opt_sel else tokens["text_primary"],
                                    expand=True,
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                *(
                                    [ft.Icon(ft.Icons.CHECK, size=18, color=tokens["primary"])]
                                    if opt_sel
                                    else []
                                ),
                            ],
                        ),
                    )
                )
            main_trigger = ft.PopupMenuButton(
                expand=True,
                bgcolor=tokens["surface_elevated"],
                shadow_color=ft.Colors.BLACK if is_dark else tokens["text_primary"],
                elevation=8,
                menu_position=ft.PopupMenuPosition.UNDER,
                shape=ft.RoundedRectangleBorder(radius=12),
                items=menu_items,
                content=ft.Container(
                    height=48,
                    padding=ft.Padding.only(left=12, right=4 if is_active else 12),
                    alignment=ft.Alignment.CENTER_LEFT,
                    content=trigger_row,
                ),
            )

        field_box = ft.Container(
            height=48,
            border_radius=10,
            bgcolor=box_bg,
            border=box_border,
            animate=self._anim(160, ft.AnimationCurve.EASE_OUT),
            on_hover=lambda e, active=is_active: self._hover_border(e, active, tokens),
            content=ft.Row(
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    main_trigger,
                    *([ft.Container(padding=ft.Padding.only(right=6), content=clear_ctrl)] if clear_ctrl else []),
                ],
            ),
        )

        return ft.Column(
            spacing=6,
            controls=[
                ft.Text(
                    label,
                    font_family=Fonts.SANS_500,
                    size=12,
                    color=tokens["text_secondary"],
                ),
                field_box,
            ],
        )

    def _build_toggle_field(
        self,
        label: str,
        text: str,
        icon: Any,
        active: bool,
        on_click: Callable,
        tokens: Dict[str, Any],
        body_font_size: int,
    ) -> ft.Column:
        box = ft.Container(
            height=48,
            padding=ft.Padding.symmetric(horizontal=12, vertical=0),
            border_radius=10,
            bgcolor=tokens["primary_container"] if active else tokens["surface_elevated"],
            border=ft.Border.all(
                1.5 if active else 1,
                tokens["primary"] if active else tokens["input_border"],
            ),
            animate=self._anim(160, ft.AnimationCurve.EASE_OUT),
            animate_scale=self._anim(100, ft.AnimationCurve.EASE_OUT),
            ink=True,
            on_hover=lambda e, is_act=active: self._hover_border(e, is_act, tokens),
            on_click=on_click,
            alignment=ft.Alignment.CENTER_LEFT,
            content=ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(
                        icon,
                        size=18,
                        color=tokens["primary"] if active else tokens["text_secondary"],
                    ),
                    ft.Text(
                        text,
                        font_family=Fonts.SANS_500,
                        size=body_font_size,
                        color=tokens["primary"] if active else tokens["text_primary"],
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        expand=True,
                    ),
                    *([ft.Icon(ft.Icons.CHECK, size=18, color=tokens["primary"])] if active else []),
                ],
            ),
        )
        return ft.Column(
            spacing=6,
            controls=[
                ft.Text(
                    label,
                    font_family=Fonts.SANS_500,
                    size=12,
                    color=tokens["text_secondary"],
                ),
                box,
            ],
        )

    def _open_select_picker(
        self,
        label: str,
        options: List[Tuple[str, str]],
        current_value: str,
        searchable: bool,
        on_select_value: Callable[[str], None],
        is_mobile: bool,
        lang: str,
    ):
        try:
            page = self.page
        except RuntimeError:
            page = None
        if not page:
            return

        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        font_sz = 13 if is_mobile else 14
        list_view = ft.ListView(spacing=2, expand=is_mobile, height=None if is_mobile else 300)

        def close_picker(e=None):
            try:
                page.pop_dialog()
            except RuntimeError:
                pass

        def render_options(query: str = ""):
            q = query.strip().lower()
            list_view.controls.clear()
            for opt_val, opt_label in options:
                if q and q not in opt_label.lower():
                    continue
                opt_sel = opt_val == current_value
                list_view.controls.append(
                    ft.Container(
                        height=44,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=0),
                        border_radius=8,
                        bgcolor=tokens["primary_container"] if opt_sel else ft.Colors.TRANSPARENT,
                        ink=True,
                        on_click=lambda e, v=opt_val: (close_picker(), on_select_value(v)),
                        alignment=ft.Alignment.CENTER_LEFT,
                        content=ft.Row(
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    opt_label,
                                    font_family=Fonts.SANS_500,
                                    size=font_sz,
                                    color=tokens["primary"] if opt_sel else tokens["text_primary"],
                                    expand=True,
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                *([ft.Icon(ft.Icons.CHECK, size=18, color=tokens["primary"])] if opt_sel else []),
                            ],
                        ),
                    )
                )

        render_options()

        def on_search_filter(e):
            render_options(e.control.value or "")
            try:
                list_view.update()
            except RuntimeError:
                pass

        search_box = (
            ft.TextField(
                height=40,
                border_radius=8,
                filled=True,
                fill_color=tokens["surface_card"],
                border_color=tokens["input_border"],
                focused_border_color=tokens["primary"],
                focused_border_width=1.5,
                prefix_icon=ft.Icons.SEARCH,
                hint_text="Поиск..." if lang == "ru" else "Пошук...",
                hint_style=ft.TextStyle(font_family=Fonts.SANS_400, size=13, color=tokens["text_secondary"]),
                text_style=ft.TextStyle(font_family=Fonts.SANS_500, size=13, color=tokens["text_primary"]),
                content_padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                on_change=on_search_filter,
            )
            if searchable
            else None
        )

        body = ft.Column(
            spacing=10,
            tight=not is_mobile,
            expand=is_mobile,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(label, font_family=Fonts.SANS_600, size=15, color=tokens["text_primary"]),
                        ft.IconButton(
                            icon=ft.Icons.CLOSE,
                            icon_size=18,
                            icon_color=tokens["text_secondary"],
                            on_click=close_picker,
                        ),
                    ],
                ),
                *([search_box] if search_box else []),
                list_view,
            ],
        )

        if is_mobile:
            page_h = float(getattr(page, "height", 760) or 760)
            sheet = ft.BottomSheet(
                bgcolor=tokens["surface_elevated"],
                show_drag_handle=True,
                shape=ft.RoundedRectangleBorder(radius=ft.BorderRadius.only(top_left=16, top_right=16)),
                content=ft.Container(
                    height=min(page_h * 0.7, 560),
                    padding=ft.Padding.symmetric(horizontal=16, vertical=8),
                    content=body,
                ),
            )
            page.show_dialog(sheet)
        else:
            dlg = ft.AlertDialog(
                bgcolor=tokens["surface_elevated"],
                shape=ft.RoundedRectangleBorder(radius=12),
                content_padding=ft.Padding.all(16),
                content=ft.Container(width=360, content=body),
            )
            page.show_dialog(dlg)

    def _sync_open_mobile_sheet(self) -> None:
        if self._mobile_sheet_list is not None:
            self._mobile_sheet_list.controls = [self._panel_fields_col]
            try:
                self._mobile_sheet_list.update()
            except RuntimeError:
                pass
        if self._mobile_sheet_btn_text is not None:
            lang = self.get_language()
            cnt = len(self._get_filtered_species())
            self._mobile_sheet_btn_text.value = (
                f"Показать {cnt} видов" if lang == "ru" else f"Паказаць {cnt} відаў"
            )
            try:
                self._mobile_sheet_btn_text.update()
            except RuntimeError:
                pass

    def _open_mobile_filters_sheet(self):
        page = self._get_page()
        if not page:
            self.filters_expanded = not self.filters_expanded
            self._build_ui()
            self._safe_update()
            return

        lang = self.get_language()
        tokens = self._tokens()
        page_h = float(getattr(page, "height", 780) or 780)

        def close_sheet(e=None):
            self._mobile_sheet_list = None
            self._mobile_sheet_btn_text = None
            try:
                page.pop_dialog()
            except RuntimeError:
                pass

        current_total = len(self._get_filtered_species())
        self._mobile_sheet_list = ft.ListView(
            expand=True,
            spacing=12,
            controls=[self._panel_fields_col],
        )
        self._mobile_sheet_btn_text = ft.Text(
            f"Показать {current_total} видов" if lang == "ru" else f"Паказаць {current_total} відаў",
            font_family=Fonts.SANS_500,
            size=13,
            color=tokens["on_primary"],
        )

        sheet = ft.BottomSheet(
            bgcolor=tokens["surface_card"],
            show_drag_handle=True,
            scrollable=False,
            on_dismiss=lambda e: setattr(self, "_mobile_sheet_list", None),
            shape=ft.RoundedRectangleBorder(radius=ft.BorderRadius.only(top_left=16, top_right=16)),
            content=ft.Container(
                height=page_h * 0.88,
                padding=ft.Padding.symmetric(horizontal=16, vertical=8),
                content=ft.Column(
                    spacing=12,
                    expand=True,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    "Фильтры" if lang == "ru" else "Фільтры",
                                    font_family=Fonts.SERIF,
                                    size=18,
                                    weight=ft.FontWeight.W_600,
                                    color=tokens["text_primary"],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.CLOSE,
                                    icon_size=20,
                                    icon_color=tokens["text_secondary"],
                                    on_click=close_sheet,
                                ),
                            ],
                        ),
                        ft.Container(
                            expand=True,
                            content=self._mobile_sheet_list,
                        ),
                        ft.Container(
                            padding=ft.Padding.only(top=8, bottom=8),
                            border=ft.Border.only(top=ft.BorderSide(1, tokens["border_subtle"])),
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.TextButton(
                                        content=ft.Text(
                                            "Сбросить" if lang == "ru" else "Скінуць",
                                            font_family=Fonts.SANS_500,
                                            size=13,
                                            color=tokens["primary"],
                                        ),
                                        on_click=lambda e: self._reset_all_filters(e),
                                    ),
                                    ft.Container(
                                        height=44,
                                        padding=ft.Padding.symmetric(horizontal=18),
                                        border_radius=10,
                                        bgcolor=tokens["primary"],
                                        alignment=ft.Alignment.CENTER,
                                        ink=True,
                                        on_click=close_sheet,
                                        content=self._mobile_sheet_btn_text,
                                    ),
                                ],
                            ),
                        ),
                    ],
                ),
            ),
        )
        page.show_dialog(sheet)

    def _create_active_tag(self, label: str, on_remove: Callable, tokens: Dict[str, Any]):
        return ft.Container(
            height=30,
            padding=ft.Padding.only(left=10, right=6, top=0, bottom=0),
            border_radius=6,
            bgcolor=tokens["primary_container"],
            animate=self._anim(200, ft.AnimationCurve.EASE_OUT),
            alignment=ft.Alignment.CENTER,
            content=ft.Row(
                tight=True,
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(
                        label,
                        font_family=Fonts.SANS_500,
                        size=13,
                        color=tokens["primary"],
                    ),
                    ft.Container(
                        width=20,
                        height=20,
                        border_radius=4,
                        alignment=ft.Alignment.CENTER,
                        ink=True,
                        tooltip="Удалить фильтр",
                        on_click=on_remove,
                        content=ft.Icon(ft.Icons.CLOSE, size=14, color=tokens["primary"]),
                    ),
                ],
            ),
        )

    def _toggle_filters_panel(self, e):
        if self._get_tier() in ("mobile_sm", "mobile_xs"):
            self._open_mobile_filters_sheet()
            return
        self.filters_expanded = not self.filters_expanded
        self._build_ui()
        self._safe_update()

    def _select_category(self, cat: Optional[str]):
        self.selected_category = cat
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _select_kingdom(self, k: Optional[str]):
        self.selected_kingdom = k
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _select_taxon_value(self, val: str):
        self.selected_taxon = None if val == "all" else val
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _clear_taxon(self):
        self.selected_taxon = None
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _select_biotope_value(self, val: str):
        self.selected_biotope = None if val == "all" else val
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _clear_biotope(self):
        self.selected_biotope = None
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _select_park_value(self, val: str):
        self.selected_national_park = None if val == "all" else val
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _clear_park(self):
        self.selected_national_park = None
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _select_region_value(self, val: str):
        self.selected_region = None if val == "all" else canonicalize_region(val)
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _clear_region(self):
        self.selected_region = None
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _select_sort_value(self, val: str):
        self.sort_by = val
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _toggle_bookmarks_filter(self, e):
        self.bookmarks_only = not self.bookmarks_only
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _clear_search(self, e):
        self._search_seq += 1
        self.search_query = ""
        self.search_field.value = ""
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _reset_all_filters(self, e):
        self._search_seq += 1
        self.search_query = ""
        self.selected_category = None
        self.selected_kingdom = None
        self.selected_taxon = None
        self.selected_biotope = None
        self.selected_region = None
        self.selected_national_park = None
        self.bookmarks_only = False
        self.sort_by = "name_asc"
        self.visible_count = 18
        self._build_ui()
        self._safe_update()

    def _apply_debounced_search(self):
        self.visible_count = 18
        self._refresh_species_list()
        if self._get_page() is not None:
            try:
                self.grid_container.update()
                self._count_switcher.update()
            except RuntimeError:
                pass

    async def _debounced_search_coro(self, seq: int) -> None:
        await asyncio.sleep(0.18)
        if seq != self._search_seq or self._get_page() is None:
            return
        self._apply_debounced_search()

    def _on_search_change(self, e):
        self.search_query = e.control.value
        if self.search_field.suffix:
            self.search_field.suffix.visible = bool(self.search_query)
            try:
                self.search_field.update()
            except RuntimeError:
                pass
        if hasattr(self, "reset_all_btn"):
            any_active = any([
                self.search_query,
                self.selected_category,
                self.selected_kingdom,
                self.selected_taxon,
                self.selected_biotope,
                self.selected_region,
                self.selected_national_park,
                self.bookmarks_only,
                self.sort_by != "name_asc",
            ])
            self.reset_all_btn.visible = any_active
            try:
                self.reset_all_btn.update()
            except RuntimeError:
                pass
        self._search_seq += 1
        page = self._get_page()
        if page is not None and hasattr(page, "run_task"):
            page.run_task(self._debounced_search_coro, self._search_seq)
        else:
            self._apply_debounced_search()

    def _load_more(self, e):
        self.visible_count += 18
        self._refresh_species_list(append_only=True)
        if self._get_page() is not None:
            try:
                self.grid_container.update()
                self._count_switcher.update()
            except RuntimeError:
                pass

    def _get_filtered_species(self):
        lang = self.get_language()
        species_list = db_manager.get_species(
            query=self.search_query,
            category=self.selected_category,
            kingdom=self.selected_kingdom,
            taxon_group=self.selected_taxon,
            biotope=self.selected_biotope,
            region=self.selected_region,
            national_park=self.selected_national_park,
            sort_by=self.sort_by,
            language=lang,
        )
        if self.bookmarks_only:
            bm_ids = set(db_manager.get_bookmarked_ids())
            species_list = [s for s in species_list if s["id"] in bm_ids]
        return species_list

    def _refresh_species_list(self, append_only: bool = False):
        lang = self.get_language()
        tokens = self._tokens()
        species_list = self._get_filtered_species()

        total_found = len(species_list)
        total_sp = self._total_species_count

        self.count_text.value = (
            f"Найдено {total_found} из {total_sp}"
            if lang == "ru"
            else f"Знойдзена {total_found} з {total_sp}"
        )

        if not species_list:
            self._rendered_species_count = 0
            self.grid_container.controls.clear()
            self.grid_container.controls.append(
                ft.Container(
                    col={"sm": 12},
                    padding=32,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                        controls=[
                            ft.Icon(ft.Icons.SEARCH_OFF, size=56, color=tokens["text_secondary"]),
                            ft.Text("Виды не найдены" if lang == "ru" else "Віды не знойдзены", size=18, weight=ft.FontWeight.W_600, color=tokens["text_primary"]),
                            ft.Text(
                                "Попробуйте сбросить фильтры или ввести другое название" if lang == "ru" else "Паспрабуйце скінуць фільтры ці ўвесці іншую назву",
                                color=tokens["text_secondary"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.OutlinedButton(
                                icon=ft.Icons.RESTART_ALT,
                                content=ft.Text("Сбросить все фильтры" if lang == "ru" else "Скінуць усе фільтры"),
                                style=ft.ButtonStyle(
                                    color=tokens["primary"],
                                    side=ft.BorderSide(1, tokens["border_subtle"]),
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                ),
                                on_click=self._reset_all_filters,
                            ),
                        ],
                    ),
                )
            )
            return

        if append_only and self._rendered_species_count > 0 and len(self.grid_container.controls) >= self._rendered_species_count:
            # Удаляем старую кнопку «Показать ещё» в конце списка и добавляем только новые карточки
            if len(self.grid_container.controls) > self._rendered_species_count:
                del self.grid_container.controls[self._rendered_species_count:]
            new_slice = species_list[self._rendered_species_count:self.visible_count]
            for sp in new_slice:
                self.grid_container.controls.append(self._create_species_card(sp, lang))
            self._rendered_species_count += len(new_slice)
        else:
            self.grid_container.controls.clear()
            displayed = species_list[:self.visible_count]
            for sp in displayed:
                self.grid_container.controls.append(self._create_species_card(sp, lang))
            self._rendered_species_count = len(displayed)

        if total_found > self.visible_count:
            remaining = total_found - self.visible_count
            next_batch = min(18, remaining)
            btn_label = (
                f"Показать ещё {next_batch} (осталось {remaining})"
                if lang == "ru"
                else f"Паказаць яшчэ {next_batch} (засталося {remaining})"
            )
            load_more_btn = ft.Container(
                col={"sm": 12},
                alignment=ft.Alignment.CENTER,
                padding=ft.Padding.symmetric(vertical=16),
                content=ft.FilledButton(
                    icon=ft.Icons.EXPAND_MORE,
                    content=ft.Text(btn_label, weight=ft.FontWeight.W_600),
                    style=ft.ButtonStyle(
                        bgcolor=tokens["primary"],
                        color=tokens["on_primary"],
                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                        padding=ft.Padding.symmetric(horizontal=18, vertical=12),
                    ),
                    on_click=self._load_more,
                ),
            )
            self.grid_container.controls.append(load_more_btn)

    def _create_species_card(self, sp: dict, lang: str) -> ft.Control:
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        cat_color = get_category_color(sp["category"], is_dark)
        title = sp["name_be"] if lang == "be" else sp["name_ru"]

        if sp["kingdom"] == "animals":
            k_icon_ctrl = ft.Icon(ft.Icons.PETS, size=14, color=tokens["text_secondary"])
        elif sp["kingdom"] == "plants":
            k_icon_ctrl = ft.Icon(ft.Icons.ECO, size=14, color=tokens["text_secondary"])
        else:
            k_icon_ctrl = ft.Icon(ft.Icons.FOREST, size=14, color=tokens["text_secondary"])

        # Карточка как гербарная этикетка: плоская, surface_card + 1px border_subtle, радиус 12
        card = ft.Container(
            col={"sm": 12, "md": 6, "lg": 4},
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            animate=ft.Animation(120, ft.AnimationCurve.EASE_OUT),
            ink=True,
            on_click=lambda e, sid=sp["id"]: self.on_select_species(sid),
            content=ft.Column(
                spacing=0,
                controls=[
                    # Поле 8px вокруг фото («лист гербария»)
                    ft.Container(
                        padding=ft.Padding.only(left=8, right=8, top=8, bottom=0),
                        content=ft.Stack(
                            controls=[
                                ft.Container(
                                    border_radius=Radius.PHOTO,
                                    border=ft.Border.all(1, tokens["border_subtle"]),
                                    clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                    content=ft.Image(
                                        src=sp["image_url"],
                                        height=196,
                                        width=float("inf"),
                                        fit="cover",
                                        cache_width=420,
                                        error_content=ft.Container(
                                            height=196,
                                            bgcolor=ft.Colors.with_opacity(0.40, tokens["border_subtle"]),
                                            alignment=ft.Alignment.CENTER,
                                            content=ft.Column(
                                                alignment=ft.MainAxisAlignment.CENTER,
                                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                                spacing=6,
                                                controls=[
                                                    ft.Icon(
                                                        ft.Icons.ECO,
                                                        size=36,
                                                        color=ft.Colors.with_opacity(0.40, cat_color),
                                                    ),
                                                    ft.Text(
                                                        "Фото нет" if lang == "ru" else "Фота няма",
                                                        size=12,
                                                        color=tokens["text_secondary"],
                                                    ),
                                                ],
                                            ),
                                        ),
                                    ),
                                ),
                                # Бейдж-закладка категории в левом верхнем углу (0 сверху, 6 снизу)
                                ft.Container(
                                    top=0,
                                    left=10,
                                    padding=ft.Padding.symmetric(horizontal=9, vertical=5),
                                    border_radius=ft.BorderRadius.only(
                                        top_left=0,
                                        top_right=0,
                                        bottom_left=6,
                                        bottom_right=6,
                                    ),
                                    bgcolor=cat_color,
                                    content=ft.Text(
                                        sp["category"],
                                        size=12,
                                        color=get_category_style(sp["category"], is_dark)["on_solid"],
                                        weight=ft.FontWeight.BOLD,
                                    ),
                                ),
                                # Небольшой значок царства 20px без чёрного круга
                                ft.Container(
                                    top=8,
                                    right=8,
                                    width=22,
                                    height=22,
                                    border_radius=Radius.CHIP,
                                    bgcolor=ft.Colors.with_opacity(0.85, tokens["surface_card"]),
                                    alignment=ft.Alignment.CENTER,
                                    content=k_icon_ctrl,
                                ),
                            ]
                        ),
                    ),
                    # Описание карточки (фиксированная высота названия и латыни)
                    ft.Container(
                        padding=16,
                        content=ft.Column(
                            spacing=6,
                            horizontal_alignment=ft.CrossAxisAlignment.START,
                            controls=[
                                ft.Text(
                                    title,
                                    font_family=Fonts.SERIF,
                                    size=18,
                                    weight=ft.FontWeight.W_600,
                                    color=tokens["text_primary"],
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Text(
                                    sp["name_lat"],
                                    font_family=Fonts.SERIF,
                                    size=14,
                                    italic=True,
                                    color=tokens["text_secondary"],
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Container(
                                    height=38,
                                    content=ft.Text(
                                        SPECIES_BE_TRANSLATIONS.get(sp["id"], {}).get("habitat", sp["habitat"]) if lang == "be" else sp["habitat"],
                                        size=12,
                                        max_lines=2,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                        color=tokens["text_secondary"],
                                    ),
                                ),
                                ft.Divider(height=1, color=tokens["border_subtle"]),
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    controls=[
                                        ft.Row(
                                            tight=True,
                                            spacing=4,
                                            controls=[
                                                ft.Icon(ft.Icons.LOCATION_ON, size=14, color=tokens["primary"]),
                                                ft.Text(
                                                    f"{len(sp['distribution_rb'])} обл." if lang == "ru" else f"{len(sp['distribution_rb'])} вобл.",
                                                    size=12,
                                                    weight=ft.FontWeight.W_500,
                                                    color=tokens["text_secondary"],
                                                ),
                                            ],
                                        ),
                                        ft.Text(
                                            "Паспорт вида" if lang == "ru" else "Пашпарт віду",
                                            size=12,
                                            weight=ft.FontWeight.W_600,
                                            color=tokens["primary"],
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    ),
                ],
            ),
        )

        def _on_hover(e: ft.HoverEvent):
            hovered = (e.data == "true")
            card.border = get_card_border(is_dark, hovered=hovered)
            try:
                card.update()
            except RuntimeError:
                pass

        card.on_hover = _on_hover
        return card

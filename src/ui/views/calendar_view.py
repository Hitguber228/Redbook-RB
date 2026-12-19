import asyncio
import datetime
from typing import Any, Callable, Dict, List, Optional
import flet as ft

from ...database.db import db_manager
from ...domain_constants import BIOTOPE_LABELS
from ...services import phenology_service as ps
from ..base_view import BaseViewMixin, viewport_tier
from ..theme import (
    Fonts,
    Radius,
    get_category_style,
)


_EVENT_ICON_MAP: Dict[str, Any] = {
    "pets": ft.Icons.PETS,
    "flutter_dash": ft.Icons.FLUTTER_DASH,
    "park": ft.Icons.PARK,
    "local_florist": ft.Icons.LOCAL_FLORIST,
    "eco": ft.Icons.ECO,
    "warning_amber": ft.Icons.WARNING_AMBER,
    "volume_off": ft.Icons.VOLUME_OFF,
    "spa": ft.Icons.SPA,
    "water": ft.Icons.WATER,
    "flight_takeoff": ft.Icons.FLIGHT_TAKEOFF,
    "forest": ft.Icons.FOREST,
    "bedtime": ft.Icons.BEDTIME,
}


class CalendarView(BaseViewMixin, ft.Container):
    def __init__(
        self,
        on_select_species: Callable[[str], None],
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
        today: Optional[datetime.date] = None,
        initial_width: Optional[float] = None,
    ):
        super().__init__()
        self._init_scroll_tracker()
        self.expand = True
        self.on_select_species = on_select_species
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self.today: datetime.date = today or datetime.date.today()
        self.selected_month: int = self.today.month
        self.kingdom_filter: Optional[str] = None
        self.active_event_id: Optional[str] = None
        self.search_query: str = ""
        self.visible_count: int = 24
        self._viewport_width: Optional[float] = (
            float(initial_width) if initial_width is not None and float(initial_width) > 0 else None
        )
        self._last_tier: Optional[str] = None
        self._base_tier: Optional[str] = None
        self._search_seq: int = 0
        self._filtered_species: List[Dict[str, Any]] = []
        self._rendered_cards_count: int = 0
        self._load_more_tile: Optional[ft.Container] = None

        self._build_ui()

    def will_unmount(self) -> None:
        self._search_seq += 1
        super().will_unmount()

    def _get_tier(self, width: Optional[float] = None) -> str:
        w = float(width) if width is not None else self._get_width()
        if w >= 1024:
            return "desktop"
        if w >= 640:
            return "tablet"
        return "mobile"

    def on_viewport_resize(self, width: Optional[float]) -> None:
        if width is None or float(width) <= 0:
            return
        new_w = float(width)
        old_tier = self._last_tier
        old_base = self._base_tier
        self._viewport_width = new_w
        new_tier = self._get_tier(new_w)
        new_base = viewport_tier(new_w)
        self._base_tier = new_base
        if new_tier != old_tier or new_base != old_base:
            self._build_ui()
            self._safe_update()

    def _get_all_species(self, lang: str) -> List[Dict[str, Any]]:
        return db_manager.get_species(language=lang)

    def _get_active_event(self) -> Optional[Dict[str, Any]]:
        if not self.active_event_id:
            return None
        for ev in ps.EVENTS.get(self.selected_month, []):
            if ev["id"] == self.active_event_id:
                return ev
        return None

    def _select_month(self, month: int):
        self.selected_month = ((month - 1) % 12) + 1
        self.active_event_id = None
        self.visible_count = 24
        self._build_ui()
        self._safe_update()

    def _shift_month(self, delta: int):
        self._select_month(self.selected_month + delta)

    def _go_today(self, e=None):
        self._select_month(self.today.month)

    def _select_kingdom(self, kingdom: Optional[str]):
        self.kingdom_filter = kingdom
        self.visible_count = 24
        self._build_ui()
        self._safe_update()

    def _apply_event(self, event_id: str):
        if self.active_event_id == event_id:
            self.active_event_id = None
        else:
            self.active_event_id = event_id
        self.visible_count = 24
        self._build_ui()
        self._safe_update()

    def _clear_event(self, e=None):
        self.active_event_id = None
        self.visible_count = 24
        self._build_ui()
        self._safe_update()

    def _reset_filters(self, e=None):
        self._search_seq += 1
        self.kingdom_filter = None
        self.active_event_id = None
        self.search_query = ""
        if hasattr(self, "search_field"):
            self.search_field.value = ""
        self.visible_count = 24
        self._build_ui()
        self._safe_update()

    async def _debounced_search(self, seq: int):
        await asyncio.sleep(0.18)
        if seq != self._search_seq or self._get_page() is None:
            return
        self._apply_search_refresh()

    def _apply_search_refresh(self):
        self.visible_count = 24
        self._refresh_species_grid()
        if self._get_page() is not None:
            try:
                self.grid_container.update()
                self.counter_text.update()
            except RuntimeError:
                pass

    def _on_search_change(self, e):
        self.search_query = e.control.value or ""
        if hasattr(self, "search_clear_btn"):
            self.search_clear_btn.visible = bool(self.search_query)
            if self._get_page() is not None:
                try:
                    self.search_clear_btn.update()
                except RuntimeError:
                    pass
        self._search_seq += 1
        page = self._get_page()
        if page is not None:
            page.run_task(self._debounced_search, self._search_seq)
        else:
            self._apply_search_refresh()

    def _clear_search(self, e=None):
        self._search_seq += 1
        self.search_query = ""
        if hasattr(self, "search_field"):
            self.search_field.value = ""
        self.visible_count = 24
        self._build_ui()
        self._safe_update()

    def _build_load_more_tile(self, remaining: int, lang: str, tokens: Dict[str, Any]) -> ft.Container:
        batch = min(24, remaining)
        lbl = (
            f"Показать ещё {batch} (осталось {remaining})"
            if lang == "ru"
            else f"Паказаць яшчэ {batch} (засталося {remaining})"
        )
        return ft.Container(
            col={"sm": 12},
            alignment=ft.Alignment.CENTER,
            padding=ft.Padding.only(top=8),
            content=ft.Container(
                height=42,
                padding=ft.Padding.symmetric(horizontal=20),
                border_radius=Radius.BUTTON,
                bgcolor=tokens["primary_container"],
                border=ft.Border.all(1, tokens["primary"]),
                alignment=ft.Alignment.CENTER,
                ink=True,
                on_click=self._load_more,
                content=ft.Text(
                    lbl,
                    font_family=Fonts.SANS_500,
                    size=13,
                    color=tokens["primary"],
                ),
            ),
        )

    def _update_counter_label(self, shown_count: int, total_found: int, month: int, lang: str):
        month_prep = ps.MONTHS_PREPOSITIONAL[lang][month - 1]
        self.counter_text.value = (
            f"Показано {shown_count} из {total_found} активных видов {month_prep}"
            if lang == "ru"
            else f"Паказана {shown_count} з {total_found} актыўных відаў {month_prep}"
        )

    def _load_more(self, e=None):
        self.visible_count += 24
        total_found = len(self._filtered_species)
        if total_found == 0 or self._rendered_cards_count >= total_found:
            return

        lang = self.get_language()
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        m = self.selected_month

        new_end = min(self.visible_count, total_found)
        new_slice = self._filtered_species[self._rendered_cards_count : new_end]

        if self._load_more_tile in self.grid_container.controls:
            self.grid_container.controls.remove(self._load_more_tile)
        self._load_more_tile = None

        for sp in new_slice:
            self.grid_container.controls.append(self._create_calendar_card(sp, m, lang, tokens, is_dark))
        self._rendered_cards_count = new_end

        if total_found > new_end:
            self._load_more_tile = self._build_load_more_tile(total_found - new_end, lang, tokens)
            self.grid_container.controls.append(self._load_more_tile)

        self._update_counter_label(new_end, total_found, m, lang)
        if self._get_page() is not None:
            try:
                self.grid_container.update()
                self.counter_text.update()
            except RuntimeError:
                pass

    def _build_ui(self):
        lang = self.get_language()
        tokens = self._tokens()
        self.bgcolor = tokens["bg_canvas"]

        w = self._get_width()
        tier = self._get_tier(w)
        self._last_tier = tier
        self._base_tier = viewport_tier(w)
        is_mobile = tier == "mobile"
        card_pad = self._card_padding(20)
        h_pad = self._page_h_padding(20)

        all_species = self._get_all_species(lang)
        m = self.selected_month
        k_counts = ps.kingdom_counts(all_species, m)
        m_counts = ps.month_counts(all_species, kingdom=self.kingdom_filter)
        today_season = ps.season_of(self.today.month)
        today_season_label = ps.SEASON_LABELS[today_season][lang]
        today_month_gen = ps.MONTHS_GENITIVE[lang][self.today.month - 1]
        phase_title = ps.PHASE_TITLES[m][lang]

        # Блок 1: Герой-шапка «Сегодня в природе Беларуси»
        today_btn = ft.Container(
            visible=(m != self.today.month),
            height=36,
            padding=ft.Padding.symmetric(horizontal=12),
            border_radius=Radius.BUTTON,
            bgcolor=tokens["primary_container"],
            border=ft.Border.all(1, tokens["primary"]),
            alignment=ft.Alignment.CENTER,
            ink=True,
            on_click=self._go_today,
            content=ft.Row(
                tight=True,
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.TODAY, size=16, color=tokens["primary"]),
                    ft.Text(
                        "Сегодня" if lang == "ru" else "Сёння",
                        font_family=Fonts.SANS_500,
                        size=13,
                        color=tokens["primary"],
                    ),
                ],
            ),
        )

        def _stat_pill(label: str, count: int) -> ft.Container:
            return ft.Container(
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                border_radius=Radius.CHIP,
                bgcolor=tokens["primary_container"],
                content=ft.Text(
                    f"{label}: {count}",
                    font_family=Fonts.SANS_500,
                    size=12,
                    color=tokens["primary"],
                ),
            )

        hero_card = ft.Container(
            padding=card_pad,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=ft.Border.all(1, tokens["border_subtle"]),
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        controls=[
                            ft.Column(
                                spacing=4,
                                expand=True,
                                controls=[
                                    ft.Text(
                                        "Сегодня в природе Беларуси" if lang == "ru" else "Сёння ў прыродзе Беларусі",
                                        font_family=Fonts.SERIF,
                                        size=18 if is_mobile else 20,
                                        weight=ft.FontWeight.W_600,
                                        color=tokens["text_primary"],
                                    ),
                                    ft.Text(
                                        f"{self.today.day} {today_month_gen} · {today_season_label}",
                                        font_family=Fonts.SANS_400,
                                        size=13,
                                        color=tokens["text_secondary"],
                                    ),
                                ],
                            ),
                            today_btn,
                        ],
                    ),
                    ft.Text(
                        f"{ps.MONTHS_FULL[lang][m - 1]}: {phase_title}",
                        font_family=Fonts.SANS_500,
                        size=14 if is_mobile else 15,
                        color=tokens["primary"],
                    ),
                    ft.Row(
                        wrap=True,
                        spacing=8,
                        run_spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text(
                                (
                                    f"{k_counts['total']} из {len(all_species)} видов активны"
                                    if lang == "ru"
                                    else f"{k_counts['total']} з {len(all_species)} відаў актыўныя"
                                ),
                                font_family=Fonts.SANS_600,
                                size=14,
                                color=tokens["text_primary"],
                            ),
                            _stat_pill("Животные" if lang == "ru" else "Жывёлы", k_counts["animals"]),
                            _stat_pill("Растения" if lang == "ru" else "Расліны", k_counts["plants"]),
                            _stat_pill("Грибы" if lang == "ru" else "Грыбы", k_counts["fungi"]),
                        ],
                    ),
                ],
            ),
        )

        # Блок 3: Интерактивный годовой график активности (12 столбцов)
        max_cnt = max(max(m_counts) if m_counts else 1, 1)
        chart_cols: List[ft.Control] = []
        for idx in range(12):
            cm = idx + 1
            cnt = m_counts[idx]
            is_sel = cm == m
            bar_h = max(6, int(108 * cnt / max_cnt))
            short_lbl = ps.MONTHS_SHORT[lang][idx]
            chart_cols.append(
                ft.Container(
                    expand=True,
                    ink=True,
                    tooltip=f"{ps.MONTHS_FULL[lang][idx]}: {cnt}",
                    on_click=lambda e, month_num=cm: self._select_month(month_num),
                    content=ft.Column(
                        spacing=4,
                        alignment=ft.MainAxisAlignment.END,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text(
                                str(cnt) if is_sel else "",
                                font_family=Fonts.SANS_600,
                                size=9 if is_mobile else 11,
                                no_wrap=True,
                                max_lines=1,
                                color=tokens["primary"],
                            ),
                            ft.Container(
                                width=12 if is_mobile else 18,
                                height=bar_h,
                                border_radius=ft.BorderRadius.only(top_left=4, top_right=4),
                                bgcolor=tokens["primary"] if is_sel else tokens["primary_container"],
                                animate=ft.Animation(220, ft.AnimationCurve.EASE_IN_OUT),
                            ),
                            ft.Text(
                                short_lbl[0] if is_mobile else short_lbl,
                                font_family=Fonts.SANS_600 if is_sel else Fonts.SANS_400,
                                size=10 if is_mobile else 11,
                                no_wrap=True,
                                color=tokens["primary"] if is_sel else tokens["text_secondary"],
                            ),
                        ],
                    ),
                )
            )

        chart_card = ft.Container(
            padding=card_pad,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=ft.Border.all(1, tokens["border_subtle"]),
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        wrap=True,
                        spacing=8,
                        run_spacing=4,
                        controls=[
                            ft.Text(
                                "Активность видов по месяцам" if lang == "ru" else "Актыўнасць відаў па месяцах",
                                font_family=Fonts.SANS_600,
                                size=15,
                                color=tokens["text_primary"],
                            ),
                            ft.Text(
                                "Нажмите на столбец" if lang == "ru" else "Націсніце на слупок",
                                font_family=Fonts.SANS_400,
                                size=12,
                                color=tokens["text_secondary"],
                            ),
                        ],
                    ),
                    ft.Container(
                        height=154,
                        alignment=ft.Alignment.BOTTOM_CENTER,
                        content=ft.Row(
                            spacing=2 if is_mobile else 4,
                            vertical_alignment=ft.CrossAxisAlignment.END,
                            controls=chart_cols,
                        ),
                    ),
                ],
            ),
        )

        top_section = ft.ResponsiveRow(
            spacing=16,
            run_spacing=16,
            controls=[
                ft.Container(col={"sm": 12, "lg": 6}, content=hero_card),
                ft.Container(col={"sm": 12, "lg": 6}, content=chart_card),
            ],
        )

        # Блок 2: Интерактивная лента 12 месяцев (Timeline)
        all_month_counts = ps.month_counts(all_species)
        timeline_cards: List[ft.Control] = []
        for idx in range(12):
            cm = idx + 1
            is_sel = cm == m
            is_now = cm == self.today.month
            season_key = ps.season_of(cm)
            season_color = tokens[ps.SEASON_TOKEN[season_key]]
            card_bg = tokens["primary"] if is_sel else tokens["surface_card"]
            card_border = ft.Border.all(
                1.5 if is_sel else 1,
                tokens["primary"] if is_sel else tokens["border_subtle"],
            )
            title_color = tokens["on_primary"] if is_sel else tokens["text_primary"]
            cnt_color = tokens["on_primary_muted"] if is_sel else tokens["text_secondary"]

            now_badge = (
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=5, vertical=1),
                    border_radius=4,
                    bgcolor=tokens["on_primary"] if is_sel else tokens["primary_container"],
                    content=ft.Text(
                        "Сейчас" if lang == "ru" else "Цяпер",
                        font_family=Fonts.SANS_600,
                        size=9,
                        color=tokens["primary"],
                    ),
                )
                if is_now
                else ft.Container(height=14)
            )

            timeline_cards.append(
                ft.Container(
                    key=f"month_{cm}",
                    width=72 if is_mobile else 76,
                    height=74 if is_mobile else 76,
                    border_radius=10,
                    bgcolor=card_bg,
                    border=card_border,
                    animate=ft.Animation(160, ft.AnimationCurve.EASE_OUT),
                    ink=True,
                    on_click=lambda e, month_num=cm: self._select_month(month_num),
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    content=ft.Column(
                        spacing=3,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(height=4, bgcolor=season_color),
                            now_badge,
                            ft.Text(
                                ps.MONTHS_SHORT[lang][idx],
                                font_family=Fonts.SANS_500,
                                size=14,
                                color=title_color,
                            ),
                            ft.Text(
                                str(all_month_counts[idx]),
                                font_family=Fonts.SANS_500,
                                size=12,
                                color=cnt_color,
                            ),
                        ],
                    ),
                )
            )

        self._timeline_row = ft.Row(
            scroll=ft.ScrollMode.HIDDEN if is_mobile else ft.ScrollMode.AUTO,
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=timeline_cards,
        )

        if is_mobile:
            timeline_section: ft.Control = ft.Container(content=self._timeline_row)
        else:
            timeline_section = ft.Row(
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.CHEVRON_LEFT,
                        icon_size=20,
                        icon_color=tokens["text_secondary"],
                        tooltip="Предыдущий месяц" if lang == "ru" else "Папярэдні месяц",
                        on_click=lambda e: self._shift_month(-1),
                    ),
                    ft.Container(expand=True, content=self._timeline_row),
                    ft.IconButton(
                        icon=ft.Icons.CHEVRON_RIGHT,
                        icon_size=20,
                        icon_color=tokens["text_secondary"],
                        tooltip="Следующий месяц" if lang == "ru" else "Наступны месяц",
                        on_click=lambda e: self._shift_month(1),
                    ),
                ],
            )

        # Блок 4: Природные события и правила месяца
        month_events = ps.EVENTS.get(m, [])
        event_cards: List[ft.Control] = []
        for ev in month_events:
            ev_active = self.active_event_id == ev["id"]
            ev_icon = _EVENT_ICON_MAP.get(ev["icon"], ft.Icons.ECO)
            ev_title = ev["title_be"] if lang == "be" else ev["title_ru"]
            ev_text = ev["text_be"] if lang == "be" else ev["text_ru"]
            ev_do = ev["do_be"] if lang == "be" else ev["do_ru"]
            ev_dont = ev["dont_be"] if lang == "be" else ev["dont_ru"]

            action_btn = ft.Container(
                height=36,
                padding=ft.Padding.symmetric(horizontal=12),
                border_radius=Radius.BUTTON,
                bgcolor=tokens["primary_container"] if ev_active else ft.Colors.TRANSPARENT,
                border=ft.Border.all(
                    1.5 if ev_active else 1,
                    tokens["primary"] if ev_active else tokens["border_subtle"],
                ),
                ink=True,
                on_click=lambda e, eid=ev["id"]: self._apply_event(eid),
                content=ft.Row(
                    tight=True,
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            ft.Icons.FILTER_ALT if ev_active else ft.Icons.VISIBILITY_OUTLINED,
                            size=15,
                            color=tokens["primary"],
                        ),
                        ft.Text(
                            (
                                ("Фильтр включён" if lang == "ru" else "Фільтр уключаны")
                                if ev_active
                                else ("Показать виды события" if lang == "ru" else "Паказаць віды падзеі")
                            ),
                            font_family=Fonts.SANS_500,
                            size=12,
                            color=tokens["primary"],
                        ),
                        *([ft.Icon(ft.Icons.CLOSE, size=14, color=tokens["primary"])] if ev_active else []),
                    ],
                ),
            )

            event_cards.append(
                ft.Container(
                    col={"sm": 12, "md": 6, "lg": 4},
                    padding=14 if is_mobile else 16,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=ft.Border.all(
                        1.5 if ev_active else 1,
                        tokens["primary"] if ev_active else tokens["border_subtle"],
                    ),
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                spacing=10,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Container(
                                        width=36,
                                        height=36,
                                        border_radius=18,
                                        bgcolor=tokens["primary_container"],
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Icon(ev_icon, size=18, color=tokens["primary"]),
                                    ),
                                    ft.Text(
                                        ev_title,
                                        font_family=Fonts.SANS_600,
                                        size=15,
                                        color=tokens["text_primary"],
                                        expand=True,
                                    ),
                                ],
                            ),
                            ft.Text(
                                ev_text,
                                font_family=Fonts.SANS_400,
                                size=13,
                                color=tokens["text_secondary"],
                            ),
                            ft.Row(
                                spacing=6,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                controls=[
                                    ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=16, color=tokens["primary"]),
                                    ft.Text(
                                        ev_do,
                                        font_family=Fonts.SANS_400,
                                        size=12,
                                        color=tokens["text_primary"],
                                        expand=True,
                                    ),
                                ],
                            ),
                            ft.Row(
                                spacing=6,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                controls=[
                                    ft.Icon(ft.Icons.BLOCK, size=16, color=tokens["accent_crimson"]),
                                    ft.Text(
                                        ev_dont,
                                        font_family=Fonts.SANS_400,
                                        size=12,
                                        color=tokens["text_primary"],
                                        expand=True,
                                    ),
                                ],
                            ),
                            action_btn,
                        ],
                    ),
                )
            )

        events_section = ft.Column(
            spacing=12,
            controls=[
                ft.Text(
                    "События и правила месяца" if lang == "ru" else "Падзеі і правілы месяца",
                    font_family=Fonts.SERIF,
                    size=17,
                    weight=ft.FontWeight.W_600,
                    color=tokens["text_primary"],
                ),
                ft.ResponsiveRow(spacing=14, run_spacing=14, controls=event_cards),
            ],
        )

        # Блок 5: Витрина видов выбранного месяца
        k_items = [
            (None, "Все" if lang == "ru" else "Усе", k_counts["total"]),
            ("animals", "Животные" if lang == "ru" else "Жывёлы", k_counts["animals"]),
            ("plants", "Растения" if lang == "ru" else "Расліны", k_counts["plants"]),
            ("fungi", "Грибы" if lang == "ru" else "Грыбы", k_counts["fungi"]),
        ]
        k_segs: List[ft.Control] = []
        for k_id, k_lbl, k_cnt in k_items:
            is_sel = self.kingdom_filter == k_id
            k_segs.append(
                ft.Container(
                    height=34,
                    padding=ft.Padding.symmetric(horizontal=9 if is_mobile else 12),
                    border_radius=6,
                    bgcolor=tokens["primary"] if is_sel else ft.Colors.TRANSPARENT,
                    animate=ft.Animation(180, ft.AnimationCurve.EASE_IN_OUT),
                    alignment=ft.Alignment.CENTER,
                    ink=True,
                    on_click=lambda e, kv=k_id: self._select_kingdom(kv),
                    content=ft.Row(
                        tight=True,
                        spacing=4,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text(
                                k_lbl,
                                font_family=Fonts.SANS_500,
                                size=12 if is_mobile else 13,
                                color=tokens["on_primary"] if is_sel else tokens["text_primary"],
                            ),
                            ft.Text(
                                str(k_cnt),
                                font_family=Fonts.SANS_500,
                                size=11 if is_mobile else 12,
                                color=tokens["on_primary_muted"] if is_sel else tokens["text_secondary"],
                            ),
                        ],
                    ),
                )
            )

        kingdom_segment = ft.Container(
            height=42,
            padding=ft.Padding.all(4),
            border_radius=10,
            bgcolor=tokens["surface_card"],
            border=ft.Border.all(1, tokens["border_subtle"]),
            content=ft.Row(
                tight=True,
                spacing=2,
                scroll=ft.ScrollMode.HIDDEN if is_mobile else None,
                controls=k_segs,
            ),
        )

        self.search_clear_btn = ft.IconButton(
            icon=ft.Icons.CLOSE,
            icon_size=16,
            icon_color=tokens["text_secondary"],
            on_click=self._clear_search,
            visible=bool(self.search_query),
        )

        self.search_field = ft.TextField(
            hint_text="Поиск среди видов месяца..." if lang == "ru" else "Пошук сярод відаў месяца...",
            hint_style=ft.TextStyle(font_family=Fonts.SANS_400, size=13, color=tokens["text_secondary"]),
            text_style=ft.TextStyle(font_family=Fonts.SANS_500, size=13, color=tokens["text_primary"]),
            prefix_icon=ft.Icons.SEARCH,
            height=44,
            border_radius=10,
            filled=True,
            fill_color=tokens["surface_elevated"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            border_width=1,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            value=self.search_query,
            on_change=self._on_search_change,
            suffix=self.search_clear_btn,
            expand=True,
        )

        active_ev = self._get_active_event()
        ev_chip = (
            ft.Container(
                height=32,
                padding=ft.Padding.only(left=10, right=6),
                border_radius=Radius.CHIP,
                bgcolor=tokens["primary_container"],
                ink=True,
                on_click=self._clear_event,
                content=ft.Row(
                    tight=True,
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            active_ev["title_be"] if lang == "be" else active_ev["title_ru"],
                            font_family=Fonts.SANS_500,
                            size=12,
                            color=tokens["primary"],
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Icon(ft.Icons.CLOSE, size=14, color=tokens["primary"]),
                    ],
                ),
            )
            if active_ev
            else None
        )

        self.counter_text = ft.Text(
            "",
            font_family=Fonts.SANS_500,
            size=13,
            color=tokens["text_secondary"],
        )

        self.grid_container = ft.ResponsiveRow(spacing=16, run_spacing=16)
        self._refresh_species_grid()

        showcase_controls: List[ft.Control] = [
            ft.Text(
                "Виды месяца" if lang == "ru" else "Віды месяца",
                font_family=Fonts.SERIF,
                size=17,
                weight=ft.FontWeight.W_600,
                color=tokens["text_primary"],
            ),
            ft.ResponsiveRow(
                spacing=12,
                run_spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(col={"sm": 12, "md": 7, "lg": 7}, content=kingdom_segment),
                    ft.Container(col={"sm": 12, "md": 5, "lg": 5}, content=self.search_field),
                ],
            ),
            ft.Row(
                wrap=True,
                spacing=10,
                run_spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    self.counter_text,
                    *([ev_chip] if ev_chip else []),
                ],
            ),
            self.grid_container,
        ]

        self.content = self._bind_scroll_view(
            ft.ListView(
                expand=True,
                padding=ft.Padding.symmetric(horizontal=h_pad, vertical=14 if is_mobile else 20),
                spacing=0,
                controls=[
                    top_section,
                    ft.Container(height=16),
                    timeline_section,
                    ft.Container(height=20),
                    events_section,
                    ft.Container(height=24),
                    *showcase_controls,
                    ft.Container(height=32),
                ],
            )
        )

        if is_mobile:
            self._schedule_scroll_to_key(self._timeline_row, f"month_{m}", duration_ms=240)

    def _refresh_species_grid(self):
        lang = self.get_language()
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        all_species = self._get_all_species(lang)
        m = self.selected_month
        active_ev = self._get_active_event()

        filtered = ps.filter_species(
            all_species,
            month=m,
            kingdom=self.kingdom_filter,
            event=active_ev,
            query=self.search_query,
            lang=lang,
        )
        self._filtered_species = filtered
        total_found = len(filtered)
        displayed = filtered[: self.visible_count]
        self._rendered_cards_count = len(displayed)
        self._load_more_tile = None
        self._update_counter_label(len(displayed), total_found, m, lang)

        self.grid_container.controls.clear()
        if not displayed:
            has_active_filters = bool(self.kingdom_filter or self.active_event_id or self.search_query)
            empty_controls: List[ft.Control] = [
                ft.Icon(ft.Icons.EVENT_BUSY, size=48, color=tokens["text_secondary"]),
                ft.Text(
                    "Подходящие виды не найдены" if lang == "ru" else "Падыходныя віды не знойдзены",
                    font_family=Fonts.SANS_600,
                    size=16,
                    color=tokens["text_primary"],
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    "Попробуйте выбрать другой месяц или сбросить фильтр"
                    if lang == "ru"
                    else "Паспрабуйце выбраць іншы месяц ці скінуць фільтр",
                    font_family=Fonts.SANS_400,
                    size=13,
                    color=tokens["text_secondary"],
                    text_align=ft.TextAlign.CENTER,
                ),
            ]
            if has_active_filters:
                empty_controls.append(
                    ft.Container(
                        margin=ft.Margin.only(top=6),
                        height=38,
                        padding=ft.Padding.symmetric(horizontal=16),
                        border_radius=Radius.BUTTON,
                        bgcolor=tokens["primary_container"],
                        border=ft.Border.all(1, tokens["primary"]),
                        alignment=ft.Alignment.CENTER,
                        ink=True,
                        on_click=self._reset_filters,
                        content=ft.Text(
                            "Сбросить фильтры" if lang == "ru" else "Скінуць фільтры",
                            font_family=Fonts.SANS_500,
                            size=13,
                            color=tokens["primary"],
                        ),
                    )
                )
            self.grid_container.controls.append(
                ft.Container(
                    col={"sm": 12},
                    padding=28,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=ft.Border.all(1, tokens["border_subtle"]),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                        controls=empty_controls,
                    ),
                )
            )
            return

        for sp in displayed:
            self.grid_container.controls.append(self._create_calendar_card(sp, m, lang, tokens, is_dark))

        if total_found > self.visible_count:
            self._load_more_tile = self._build_load_more_tile(total_found - self.visible_count, lang, tokens)
            self.grid_container.controls.append(self._load_more_tile)

    def _create_calendar_card(
        self,
        sp: Dict[str, Any],
        month: int,
        lang: str,
        tokens: Dict[str, Any],
        is_dark: bool,
    ) -> ft.Container:
        cat_style = get_category_style(sp.get("category", "III"), is_dark)
        title = sp.get("name_be") if lang == "be" else sp.get("name_ru")
        biotope_key = sp.get("biotope", "forest")
        biotope_pair = BIOTOPE_LABELS.get(biotope_key)
        biotope_lbl = biotope_pair[1 if lang == "be" else 0] if biotope_pair else biotope_key
        role_lbl = ps.season_role(sp, month, lang)
        sp_months = set(sp.get("phenology_months") or [])

        # Мини-шкала из 12 месяцев
        scale_segments: List[ft.Control] = []
        for idx in range(12):
            cm = idx + 1
            active_m = cm in sp_months
            is_sel_m = cm == month
            scale_segments.append(
                ft.Container(
                    expand=True,
                    height=10 if is_sel_m else 6,
                    border_radius=2,
                    bgcolor=tokens["primary"] if active_m else tokens["border_subtle"],
                    border=ft.Border.all(1.5, tokens["text_primary"]) if is_sel_m else None,
                    tooltip=ps.MONTHS_FULL[lang][idx],
                )
            )

        return ft.Container(
            col={"sm": 12, "md": 6, "lg": 4},
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=ft.Border.all(1, tokens["border_subtle"]),
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            ink=True,
            on_click=lambda e, sid=sp["id"]: self.on_select_species(sid),
            content=ft.Column(
                spacing=0,
                controls=[
                    ft.Stack(
                        height=140,
                        controls=[
                            ft.Image(
                                src=sp.get("image_url", ""),
                                width=600,
                                height=140,
                                fit=ft.BoxFit.COVER,
                                cache_width=420,
                            ),
                            ft.Container(
                                left=10,
                                top=10,
                                width=24,
                                height=24,
                                border_radius=4,
                                bgcolor=cat_style["solid"],
                                alignment=ft.Alignment.CENTER,
                                content=ft.Text(
                                    sp.get("category", ""),
                                    font_family=Fonts.SANS_600,
                                    size=11,
                                    color=cat_style["on_solid"],
                                ),
                            ),
                        ],
                    ),
                    ft.Container(
                        padding=14,
                        content=ft.Column(
                            spacing=6,
                            controls=[
                                ft.Text(
                                    title or "",
                                    font_family=Fonts.SERIF,
                                    weight=ft.FontWeight.W_600,
                                    size=15,
                                    color=tokens["text_primary"],
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Text(
                                    sp.get("name_lat", ""),
                                    font_family=Fonts.SANS_400,
                                    size=12,
                                    italic=True,
                                    color=tokens["text_secondary"],
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Row(
                                    spacing=6,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    controls=[
                                        ft.Container(
                                            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                                            border_radius=Radius.CHIP,
                                            bgcolor=tokens["primary_container"],
                                            content=ft.Text(
                                                role_lbl,
                                                font_family=Fonts.SANS_500,
                                                size=11,
                                                color=tokens["primary"],
                                            ),
                                        ),
                                        ft.Text(
                                            biotope_lbl,
                                            font_family=Fonts.SANS_400,
                                            size=11,
                                            color=tokens["text_secondary"],
                                            max_lines=1,
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                            expand=True,
                                        ),
                                    ],
                                ),
                                ft.Container(
                                    padding=ft.Padding.only(top=4),
                                    content=ft.Row(
                                        spacing=2,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=scale_segments,
                                    ),
                                ),
                            ],
                        ),
                    ),
                ],
            ),
        )

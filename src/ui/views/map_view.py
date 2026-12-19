import asyncio
import math
import socket
from typing import Any, Callable, Dict, List, Optional
import flet as ft

from ...database.db import db_manager
from ...utils import open_target
from ..base_view import BaseViewMixin
from ..theme import (
    Fonts,
    Radius,
    get_card_border,
    get_category_color,
    get_category_style,
    get_elevated_shadow,
)

LOCATIONS_PRESETS = [
    {"id": "minsk", "name_ru": "Минск", "name_be": "Мінск", "coords": (53.9006, 27.5590), "type": "city"},
    {"id": "pushcha", "name_ru": "Беловежская пуща", "name_be": "Белавежская пушча", "coords": (52.5724, 23.8016), "type": "park"},
    {"id": "pripyat", "name_ru": "НП Припятский (Полесье)", "name_be": "НП Прыпяцкі (Палессе)", "coords": (52.0210, 27.8100), "type": "park"},
    {"id": "berezina", "name_ru": "Березинский биосферный", "name_be": "Бярэзінскі запаведнік", "coords": (54.7300, 28.3500), "type": "park"},
    {"id": "braslav", "name_ru": "Браславские озёра", "name_be": "Браслаўскія азёры", "coords": (55.6300, 27.0500), "type": "park"},
    {"id": "naroch", "name_ru": "НП Нарочанский", "name_be": "НП Нарачанскі", "coords": (54.8500, 26.8500), "type": "park"},
    {"id": "sporovo", "name_ru": "Заказник Споровский", "name_be": "Заказнік Спораўскі", "coords": (52.4167, 25.1667), "type": "reserve"},
    {"id": "nesvizh", "name_ru": "Несвиж (Крапчатый суслик)", "name_be": "Нясвіж (Крапчаты хоўлік)", "coords": (53.2200, 26.6800), "type": "city"},
    {"id": "brest", "name_ru": "Брест", "name_be": "Брэст", "coords": (52.0976, 23.7341), "type": "city"},
    {"id": "grodno", "name_ru": "Гродно", "name_be": "Гродна", "coords": (53.6884, 23.8258), "type": "city"},
    {"id": "vitebsk", "name_ru": "Витебск", "name_be": "Віцебск", "coords": (55.1904, 30.2049), "type": "city"},
    {"id": "gomel", "name_ru": "Гомель", "name_be": "Гомель", "coords": (52.4345, 30.9754), "type": "city"},
    {"id": "mogilev", "name_ru": "Могилёв", "name_be": "Магілёў", "coords": (53.8938, 30.3353), "type": "city"},
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_earth = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r_earth * c


def check_internet_available(timeout: float = 0.65) -> bool:
    """Быстрая проверка доступности интернета для загрузки спутниковых тайлов карты."""
    for host, port in (("1.1.1.1", 53), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


class MapView(BaseViewMixin, ft.Container):
    def __init__(
        self,
        on_select_species: Callable[[str], None],
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
        check_online_fn: Optional[Callable[[], bool]] = None,
        on_open_map: Optional[Callable[[str], None]] = None,
        initial_width: Optional[float] = None,
    ):
        super().__init__()
        self._init_scroll_tracker()
        self.expand = True
        self.on_select_species = on_select_species
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self._check_online_fn = check_online_fn or check_internet_available
        self.on_open_map = on_open_map
        self._viewport_width = float(initial_width) if initial_width else None
        self.is_offline: Optional[bool] = None
        self.offline_dismissed: bool = False
        self._connectivity_checked: bool = False
        self.selected_radius_km = 25
        self.selected_location = LOCATIONS_PRESETS[1]
        self.visible_radius_count: int = 24

        self._build_ui()

    def did_mount(self) -> None:
        super().did_mount()
        if not self._connectivity_checked:
            self._connectivity_checked = True
            self._check_connectivity_async()

    async def _check_connectivity_coro(self, force_show_banner: bool = False) -> None:
        online = await asyncio.to_thread(self._check_online_fn)
        if self._get_page() is None:
            return
        new_offline = not online
        if force_show_banner or self.is_offline != new_offline:
            self.is_offline = new_offline
            if new_offline or force_show_banner:
                self.offline_dismissed = False
            self._build_ui()
            self._safe_update()

    def _check_connectivity_async(self) -> None:
        page = self._get_page()
        if page is not None and hasattr(page, "run_task"):
            page.run_task(self._check_connectivity_coro, False)

    def _recheck_internet(self, e=None) -> None:
        page = self._get_page()
        if page is not None and hasattr(page, "run_task"):
            page.run_task(self._check_connectivity_coro, True)
            return
        online = self._check_online_fn()
        self.is_offline = not online
        self.offline_dismissed = False
        self._build_ui()
        self._safe_update()

    def _dismiss_offline_banner(self, e=None) -> None:
        self.offline_dismissed = True
        self._build_ui()
        self._safe_update()

    def _open_map_path(self, path: str, page_ref: Optional[ft.Page]) -> None:
        if self.on_open_map is not None:
            self.on_open_map(path)
        else:
            open_target(path, page_ref)

    def _apply_open_gis_with_status(self, online: bool, page_ref: Optional[ft.Page]) -> None:
        lang = self.get_language()
        th = "dark" if self._is_dark() else "light"
        self.is_offline = not online
        if not online:
            self.offline_dismissed = False
            self._build_ui()
            self._safe_update()
            try:
                if page_ref:
                    tokens = self._tokens()
                    msg = (
                        "Нет подключения к интернету: карта открыта в зелёном офлайн-режиме."
                        if lang == "ru"
                        else "Няма падключэння да інтэрнэту: карта адкрыта ў зялёным афлайн-рэжыме."
                    )
                    page_ref.show_dialog(
                        ft.SnackBar(
                            bgcolor=tokens["warn_bg"],
                            content=ft.Text(msg, color=tokens["warn_text"], font_family=Fonts.SANS_500),
                        )
                    )
            except Exception:
                pass
            self._open_map_path(f"/map/index.html?theme={th}&lang={lang}&offline=1&v=5", page_ref)
        else:
            self._open_map_path(f"/map/index.html?theme={th}&lang={lang}&v=5", page_ref)

    def _on_open_gis_map(self, e=None) -> None:
        page_ref = self._get_page()
        if page_ref is not None and hasattr(page_ref, "run_task"):
            async def _open_coro():
                online = await asyncio.to_thread(self._check_online_fn)
                self._apply_open_gis_with_status(online, self._get_page())

            page_ref.run_task(_open_coro)
            return

        online = self._check_online_fn()
        self._apply_open_gis_with_status(online, page_ref)

    def _build_ui(self) -> None:
        lang = self.get_language()
        is_ru = lang == "ru"
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.bgcolor = tokens["bg_canvas"]
        is_mobile = self._is_mobile()
        h_pad = self._page_h_padding(20)
        c_pad = self._card_padding(20)

        all_species = db_manager.get_species()

        banner_bg = tokens["primary_container"] if is_dark else tokens["primary"]
        banner_fg = tokens["text_primary"] if is_dark else tokens["on_primary"]
        banner_sub = tokens["text_secondary"] if is_dark else ft.Colors.with_opacity(0.85, tokens["on_primary"])

        # 1. Заголовок и запуск интерактивной ГИС-карты
        gis_header = ft.Container(
            padding=c_pad,
            border_radius=Radius.PANEL,
            bgcolor=banner_bg,
            border=ft.Border.all(1, tokens["border_subtle"]) if is_dark else None,
            shadow=get_elevated_shadow(is_dark),
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        controls=[
                            ft.Icon(ft.Icons.PUBLIC, color=banner_fg, size=24),
                            ft.Column(
                                spacing=4,
                                expand=True,
                                controls=[
                                    ft.Text(
                                        "Интерактивная ГИС-карта Беларуси" if is_ru else "Інтэрактыўная ГІС-карта Беларусі",
                                        font_family=Fonts.SERIF,
                                        size=18 if is_mobile else 20,
                                        weight=ft.FontWeight.BOLD,
                                        color=banner_fg,
                                    ),
                                    ft.Text(
                                        (
                                            "Кликните в любую точку страны для сканирования радиуса на редкие виды (10–100 км)."
                                            if is_ru
                                            else "Клікніце ў любы пункт краіны для сканавання радыуса на рэдкія віды (10–100 км)."
                                        ),
                                        size=13,
                                        color=banner_sub,
                                    ),
                                ],
                            ),
                        ],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.START,
                        controls=[
                            ft.FilledButton(
                                icon=ft.Icons.OPEN_IN_NEW,
                                content=ft.Text(
                                    "Открыть ГИС-карту" if (is_mobile and is_ru)
                                    else ("Адкрыць ГІС-карту" if is_mobile
                                    else ("Открыть интерактивную ГИС-карту" if is_ru else "Адкрыць інтэрактыўную ГІС-карту")),
                                    weight=ft.FontWeight.W_600,
                                ),
                                style=ft.ButtonStyle(
                                    bgcolor=tokens["surface_card"],
                                    color=tokens["primary"],
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    padding=ft.Padding.symmetric(horizontal=16, vertical=11),
                                ),
                                on_click=self._on_open_gis_map,
                            ),
                        ],
                    ),
                ],
            ),
        )

        # 2. Выбор радиуса поиска (10, 25, 50, 100 км)
        km_unit = "км"
        radius_buttons: List[ft.Control] = []
        for r_val in (10, 25, 50, 100):
            is_active = self.selected_radius_km == r_val
            radius_buttons.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                    border_radius=Radius.BUTTON,
                    bgcolor=tokens["primary"] if is_active else tokens["surface_card"],
                    border=ft.Border.all(1, tokens["primary"] if is_active else tokens["border_subtle"]),
                    animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
                    ink=True,
                    on_click=lambda e, val=r_val: self._change_radius(val),
                    content=ft.Text(
                        f"{r_val} {km_unit}",
                        size=12,
                        weight=ft.FontWeight.W_600 if is_active else ft.FontWeight.W_500,
                        color=tokens["on_primary"] if is_active else tokens["text_primary"],
                    ),
                )
            )

        # 3. Быстрый выбор локации (Города и Заповедники)
        location_chips: List[ft.Control] = []
        for loc in LOCATIONS_PRESETS:
            is_loc_active = loc["id"] == self.selected_location["id"]
            loc_title = loc["name_be"] if not is_ru else loc["name_ru"]
            loc_icon = (
                ft.Icons.PARK
                if loc["type"] == "park"
                else (ft.Icons.GRASS if loc["type"] == "reserve" else ft.Icons.LOCATION_CITY)
            )

            location_chips.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["primary_container"] if is_loc_active else tokens["surface_card"],
                    border=ft.Border.all(1, tokens["primary"] if is_loc_active else tokens["border_subtle"]),
                    animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
                    ink=True,
                    on_click=lambda e, l=loc: self._select_location(l),
                    content=ft.Row(
                        tight=True,
                        spacing=5,
                        controls=[
                            ft.Icon(loc_icon, size=13, color=tokens["primary"] if is_loc_active else tokens["text_secondary"]),
                            ft.Text(
                                loc_title,
                                size=12,
                                weight=ft.FontWeight.W_600 if is_loc_active else ft.FontWeight.W_500,
                                color=tokens["primary"] if is_loc_active else tokens["text_primary"],
                            ),
                        ],
                    ),
                )
            )

        # 4. Расчет видов в радиусе вокруг выбранной локации (из уже распарсенного in-memory кэша БД)
        center_lat, center_lon = self.selected_location["coords"]
        species_in_radius = []

        for sp in all_species:
            coords_list = sp.get("coordinates") or []
            min_dist = float("inf")
            for c in coords_list:
                dist = haversine_km(center_lat, center_lon, c[0], c[1])
                if dist < min_dist:
                    min_dist = dist

            if min_dist <= self.selected_radius_km:
                species_in_radius.append({"species": sp, "distance_km": min_dist})

        species_in_radius.sort(key=lambda x: x["distance_km"])
        total_in_radius = len(species_in_radius)

        # Пагинированный рендер карточек (чтобы при 50-100 км не декодировать 300+ фото разом)
        species_result_cards: List[ft.Control] = []
        for item in species_in_radius[: self.visible_radius_count]:
            sp = item["species"]
            dist_val = item["distance_km"]
            cat_color = get_category_color(sp["category"], is_dark)
            cat_on_solid = get_category_style(sp["category"], is_dark)["on_solid"]
            sp_name = sp["name_be"] if not is_ru else sp["name_ru"]
            cat_prefix = "Кат." if is_ru else "Кат."

            species_result_cards.append(
                ft.Container(
                    col={"sm": 12, "md": 6, "lg": 4},
                    padding=12,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=get_card_border(is_dark),
                    ink=True,
                    on_click=lambda e, sid=sp["id"]: self.on_select_species(sid),
                    content=ft.Row(
                        spacing=10,
                        controls=[
                            ft.Container(
                                width=60,
                                height=60,
                                border_radius=Radius.PHOTO,
                                border=ft.Border.all(1, tokens["border_subtle"]),
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                content=ft.Image(src=sp["image_url"], fit="cover", cache_width=140),
                            ),
                            ft.Column(
                                spacing=3,
                                expand=True,
                                controls=[
                                    ft.Text(
                                        sp_name,
                                        font_family=Fonts.SERIF,
                                        weight=ft.FontWeight.W_600,
                                        size=14,
                                        color=tokens["text_primary"],
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        sp["name_lat"],
                                        font_family=Fonts.SERIF,
                                        italic=True,
                                        size=12,
                                        color=tokens["text_secondary"],
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        controls=[
                                            ft.Container(
                                                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                                border_radius=Radius.CHIP,
                                                bgcolor=cat_color,
                                                content=ft.Text(
                                                    f"{cat_prefix} {sp['category']}",
                                                    size=10,
                                                    color=cat_on_solid,
                                                    weight=ft.FontWeight.BOLD,
                                                ),
                                            ),
                                            ft.Container(
                                                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                                border_radius=Radius.CHIP,
                                                bgcolor=tokens["primary_container"],
                                                content=ft.Text(
                                                    f"~{dist_val:.1f} {km_unit}",
                                                    size=11,
                                                    color=tokens["primary"],
                                                    weight=ft.FontWeight.W_600,
                                                ),
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )

        if total_in_radius > self.visible_radius_count:
            rem = total_in_radius - self.visible_radius_count
            next_n = min(24, rem)
            species_result_cards.append(
                ft.Container(
                    col={"sm": 12},
                    alignment=ft.Alignment.CENTER,
                    padding=ft.Padding.symmetric(vertical=8),
                    content=ft.OutlinedButton(
                        icon=ft.Icons.EXPAND_MORE,
                        content=ft.Text(
                            f"Показать ещё {next_n} (осталось {rem})"
                            if is_ru
                            else f"Паказаць яшчэ {next_n} (засталося {rem})"
                        ),
                        style=ft.ButtonStyle(
                            color=tokens["primary"],
                            side=ft.BorderSide(1, tokens["border_subtle"]),
                            shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                        ),
                        on_click=self._load_more_radius,
                    ),
                )
            )

        # 5. Раздел легенды карты (полная локализация RU/BE + адаптивный перенос)
        legend_content = ft.Container(
            padding=c_pad,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        wrap=True,
                        spacing=8,
                        run_spacing=4,
                        controls=[
                            ft.Row(
                                tight=True,
                                spacing=8,
                                controls=[
                                    ft.Icon(ft.Icons.LAYERS, color=tokens["primary"], size=20),
                                    ft.Text(
                                        "Официальная легенда карты" if is_ru else "Афіцыйная легенда карты",
                                        font_family=Fonts.SERIF,
                                        weight=ft.FontWeight.W_600,
                                        size=16,
                                        color=tokens["text_primary"],
                                    ),
                                ],
                            ),
                            ft.Text(
                                "4 категории охраны РБ" if is_ru else "4 катэгорыі аховы РБ",
                                size=12,
                                color=tokens["text_secondary"],
                            ),
                        ],
                    ),
                    ft.ResponsiveRow(
                        spacing=12,
                        run_spacing=8,
                        controls=[
                            ft.Container(
                                col={"xs": 12, "sm": 6, "md": 3},
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Container(width=12, height=12, border_radius=2, bgcolor=tokens["cat_i"]),
                                        ft.Text(
                                            "I — На грани исчезновения" if is_ru else "I — На мяжы знікнення",
                                            size=12,
                                            color=tokens["text_primary"],
                                            expand=True,
                                        ),
                                    ],
                                ),
                            ),
                            ft.Container(
                                col={"xs": 12, "sm": 6, "md": 3},
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Container(width=12, height=12, border_radius=2, bgcolor=tokens["cat_ii"]),
                                        ft.Text(
                                            "II — Исчезающие виды" if is_ru else "II — Знікаючыя віды",
                                            size=12,
                                            color=tokens["text_primary"],
                                            expand=True,
                                        ),
                                    ],
                                ),
                            ),
                            ft.Container(
                                col={"xs": 12, "sm": 6, "md": 3},
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Container(width=12, height=12, border_radius=2, bgcolor=tokens["cat_iii"]),
                                        ft.Text(
                                            "III — Уязвимые виды" if is_ru else "III — Уразлівыя віды",
                                            size=12,
                                            color=tokens["text_primary"],
                                            expand=True,
                                        ),
                                    ],
                                ),
                            ),
                            ft.Container(
                                col={"xs": 12, "sm": 6, "md": 3},
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Container(width=12, height=12, border_radius=2, bgcolor=tokens["cat_iv"]),
                                        ft.Text(
                                            "IV — Под контролем" if is_ru else "IV — Пад кантролем",
                                            size=12,
                                            color=tokens["text_primary"],
                                            expand=True,
                                        ),
                                    ],
                                ),
                            ),
                        ],
                    ),
                    ft.Row(
                        wrap=True,
                        spacing=12,
                        run_spacing=6,
                        controls=[
                            ft.Text(
                                "Обозначения:" if is_ru else "Абазначэнні:",
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=tokens["text_secondary"],
                            ),
                            ft.Row([ft.Icon(ft.Icons.PETS, size=14, color=tokens["primary"]), ft.Text("Млекопитающие" if is_ru else "Млекакормячыя", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.FLIGHT, size=14, color=tokens["primary"]), ft.Text("Птицы" if is_ru else "Птушкі", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.WATER, size=14, color=tokens["primary"]), ft.Text("Рыбы / Амфибии" if is_ru else "Рыбы / Земнаводныя", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.BUG_REPORT, size=14, color=tokens["primary"]), ft.Text("Насекомые" if is_ru else "Насякомыя", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.LOCAL_FLORIST, size=14, color=tokens["primary"]), ft.Text("Растения" if is_ru else "Расліны", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.PARK, size=14, color=tokens["primary"]), ft.Text("ООПТ / Нацпарки" if is_ru else "ААПТ / Нацпаркі", size=12, weight=ft.FontWeight.W_600, color=tokens["primary"])], spacing=4, tight=True),
                        ],
                    ),
                ],
            ),
        )

        selected_loc_name = self.selected_location["name_be"] if not is_ru else self.selected_location["name_ru"]

        offline_banner = (
            ft.Container(
                padding=14,
                border_radius=Radius.CARD,
                bgcolor=tokens["warn_bg"],
                border=ft.Border.all(1, tokens["warn_border"]),
                content=ft.Column(
                    spacing=8,
                    controls=[
                        ft.Row(
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                            controls=[
                                ft.Icon(ft.Icons.WIFI_OFF, size=20, color=tokens["warn_text"]),
                                ft.Column(
                                    spacing=2,
                                    expand=True,
                                    controls=[
                                        ft.Text(
                                            "Нет подключения к интернету" if is_ru else "Няма падключэння да інтэрнэту",
                                            font_family=Fonts.SANS_600,
                                            size=14,
                                            color=tokens["warn_text"],
                                        ),
                                        ft.Text(
                                            (
                                                "Спутниковые снимки недоступны. Интерактивная карта откроется в зелёном офлайн-режиме (границы, города, реки и 515 видов работают)."
                                                if is_ru
                                                else "Спадарожнікавыя здымкі недаступныя. Інтэрактыўная карта адкрыецца ў зялёным афлайн-рэжыме (межы, гарады, рэкі і 515 відаў працуюць)."
                                            ),
                                            font_family=Fonts.SANS_400,
                                            size=12,
                                            color=tokens["warn_text"],
                                        ),
                                    ],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.CLOSE,
                                    icon_size=16,
                                    width=28,
                                    height=28,
                                    padding=0,
                                    icon_color=tokens["warn_text"],
                                    on_click=self._dismiss_offline_banner,
                                ),
                            ],
                        ),
                        ft.Row(
                            alignment=ft.MainAxisAlignment.END,
                            controls=[
                                ft.OutlinedButton(
                                    content=ft.Text("Повторить" if is_ru else "Паўтарыць", font_family=Fonts.SANS_500, size=12),
                                    style=ft.ButtonStyle(
                                        color=tokens["warn_text"],
                                        side=ft.BorderSide(1, tokens["warn_border"]),
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._recheck_internet,
                                ),
                            ],
                        ),
                    ],
                ),
            )
            if (self.is_offline is True and not self.offline_dismissed)
            else None
        )

        radius_title_txt = (
            f"Радиус {self.selected_radius_km} км вокруг «{selected_loc_name}»"
            if is_ru
            else f"Радыус {self.selected_radius_km} км вакол «{selected_loc_name}»"
        )
        found_txt = f"Найдено: {total_in_radius}" if is_ru else f"Знойдзена: {total_in_radius}"
        empty_radius_txt = (
            "В этом узком радиусе редких видов не зафиксировано. Попробуйте увеличить радиус до 25, 50 или 100 км."
            if is_ru
            else "У гэтым вузкім радыусе рэдкіх відаў не зафіксавана. Паспрабуйце павялічыць радыус да 25, 50 або 100 км."
        )

        self.content = self._bind_scroll_view(
            ft.ListView(
                expand=True,
                padding=ft.Padding.symmetric(horizontal=h_pad, vertical=14 if is_mobile else 20),
                spacing=14 if is_mobile else 18,
                controls=[
                    gis_header,
                    *([offline_banner] if offline_banner else []),
                    legend_content,
                    ft.Container(
                        padding=c_pad,
                        border_radius=Radius.PANEL,
                        bgcolor=tokens["surface_elevated"],
                        border=get_card_border(is_dark),
                        shadow=get_elevated_shadow(is_dark),
                        content=ft.Column(
                            spacing=14,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    wrap=True,
                                    spacing=10,
                                    run_spacing=8,
                                    controls=[
                                        ft.Text(
                                            "Интерактивный радиусный сканер" if is_ru else "Інтэрактыўны радыусны сканер",
                                            font_family=Fonts.SERIF,
                                            weight=ft.FontWeight.W_600,
                                            size=17 if is_mobile else 18,
                                            color=tokens["text_primary"],
                                        ),
                                        ft.Row(wrap=True, spacing=6, run_spacing=6, controls=radius_buttons),
                                    ],
                                ),
                                ft.Text(
                                    "Выберите точку на карте или населенный пункт:" if is_ru else "Абярыце пункт на карце ці населены пункт:",
                                    size=12,
                                    color=tokens["text_secondary"],
                                ),
                                ft.Row(
                                    scroll=ft.ScrollMode.ADAPTIVE,
                                    spacing=8,
                                    controls=location_chips,
                                ),
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    vertical_alignment=ft.CrossAxisAlignment.START,
                                    spacing=8,
                                    controls=[
                                        ft.Row(
                                            spacing=6,
                                            expand=True,
                                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                            controls=[
                                                ft.Icon(ft.Icons.RADAR, color=tokens["primary"], size=20),
                                                ft.Text(
                                                    radius_title_txt,
                                                    size=14 if is_mobile else 15,
                                                    weight=ft.FontWeight.W_600,
                                                    color=tokens["text_primary"],
                                                    expand=True,
                                                ),
                                            ],
                                        ),
                                        ft.Text(
                                            found_txt,
                                            size=12,
                                            color=tokens["text_secondary"],
                                            weight=ft.FontWeight.W_500,
                                        ),
                                    ],
                                ),
                                ft.ResponsiveRow(
                                    spacing=12,
                                    run_spacing=12,
                                    controls=species_result_cards
                                    if species_result_cards
                                    else [
                                        ft.Container(
                                            col={"sm": 12},
                                            padding=20,
                                            alignment=ft.Alignment.CENTER,
                                            content=ft.Text(
                                                empty_radius_txt,
                                                color=tokens["text_secondary"],
                                                text_align=ft.TextAlign.CENTER,
                                            ),
                                        )
                                    ],
                                ),
                            ],
                        ),
                    ),
                    ft.Container(
                        padding=c_pad,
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
                                    run_spacing=4,
                                    controls=[
                                        ft.Text(
                                            "Геоинформационная основа Республики Беларусь"
                                            if is_ru
                                            else "Геаінфармацыйная аснова Рэспублікі Беларусь",
                                            font_family=Fonts.SERIF,
                                            weight=ft.FontWeight.W_600,
                                            size=16,
                                            color=tokens["text_primary"],
                                        ),
                                        ft.Text(
                                            "Топография • Рельеф • Области и города • ООПТ"
                                            if is_ru
                                            else "Тапаграфія • Рэльеф • Вобласці і гарады • ААПТ",
                                            size=12,
                                            color=tokens["text_secondary"],
                                        ),
                                    ],
                                ),
                                ft.Container(
                                    height=210 if is_mobile else 280,
                                    border_radius=Radius.PHOTO,
                                    border=ft.Border.all(1, tokens["border_subtle"]),
                                    clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                    bgcolor=tokens["map_bg"],
                                    content=ft.Image(
                                        src="/geo/belarus_map_preview.png",
                                        fit="contain",
                                        height=210 if is_mobile else 280,
                                        cache_width=900,
                                    ),
                                ),
                            ],
                        ),
                    ),
                    ft.Container(height=20),
                ],
            )
        )

    def _load_more_radius(self, e=None) -> None:
        self.visible_radius_count += 24
        self._build_ui()
        self._safe_update()

    def _change_radius(self, val: int) -> None:
        self.selected_radius_km = val
        self.visible_radius_count = 24
        self._build_ui()
        self._safe_update()

    def _select_location(self, loc: dict) -> None:
        self.selected_location = loc
        self.visible_radius_count = 24
        self._build_ui()
        self._safe_update()

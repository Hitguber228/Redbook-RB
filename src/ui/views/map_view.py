import flet as ft
import json
import math
import os
from typing import Callable, Optional, List, Dict, Any
from ...database.db import db_manager
from ...utils import open_target
from ..theme import (
    Fonts,
    Radius,
    get_tokens,
    get_elevated_shadow,
    get_card_border,
    get_category_color,
)

GEO_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "assets", "geo", "belarus_geo.json"))

REGION_PREFIX_MAP = {
    "brest": "Брестская",
    "vitebsk": "Витебская",
    "gomel": "Гомельская",
    "grodno": "Гродненская",
    "minsk": "Минская",
    "mogilev": "Могилевская"
}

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
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

class MapView(ft.Container):
    def __init__(
        self,
        on_select_species: Callable[[str], None],
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
    ):
        super().__init__()
        self.expand = True
        self.on_select_species = on_select_species
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self.geo_data = self._load_geo()
        self.selected_radius_km = 15
        self.selected_location = LOCATIONS_PRESETS[1] # Беловежская пуща по умолчанию
        self.legend_expanded = True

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

    def _safe_update(self):
        try:
            self.update()
        except RuntimeError:
            pass

    def _load_geo(self):
        if os.path.exists(GEO_PATH):
            with open(GEO_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        return {"regions": [], "national_parks": []}

    def _build_ui(self):
        lang = self.get_language()
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.bgcolor = tokens["bg_canvas"]
        all_species = db_manager.get_species()

        banner_bg = tokens["primary_container"] if is_dark else tokens["primary"]
        banner_fg = tokens["text_primary"] if is_dark else tokens["on_primary"]
        banner_sub = tokens["text_secondary"] if is_dark else ft.Colors.with_opacity(0.85, tokens["on_primary"])

        # 1. Заголовок и запуск интерактивной ГИС-карты (сплошной primary, radius 20)
        gis_header = ft.Container(
            padding=20,
            border_radius=Radius.PANEL,
            bgcolor=banner_bg,
            border=ft.Border.all(1, tokens["border_subtle"]) if is_dark else None,
            shadow=get_elevated_shadow(is_dark),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                wrap=True,
                spacing=12,
                controls=[
                    ft.Column(
                        spacing=4,
                        controls=[
                            ft.Row(
                                tight=True,
                                spacing=8,
                                controls=[
                                    ft.Icon(ft.Icons.PUBLIC, color=banner_fg, size=24),
                                    ft.Text(
                                        "Интерактивная ГИС-карта Беларуси" if lang == "ru" else "Інтэрактыўная ГІС-карта Беларусі",
                                        font_family=Fonts.SERIF,
                                        size=20,
                                        weight=ft.FontWeight.BOLD,
                                        color=banner_fg,
                                    ),
                                ],
                            ),
                            ft.Text(
                                "Кликните в любую точку страны для сканирования радиуса на редкие виды (3–30 км)." if lang == "ru" else "Клікніце ў любы пункт краіны для сканавання радыуса на рэдкія віды.",
                                size=13,
                                color=banner_sub,
                            ),
                        ],
                    ),
                    ft.FilledButton(
                        icon=ft.Icons.OPEN_IN_NEW,
                        content=ft.Text("Открыть интерактивную ГИС-карту" if lang == "ru" else "Адкрыць інтэрактыўную ГІС-карту", weight=ft.FontWeight.W_600),
                        style=ft.ButtonStyle(
                            bgcolor=tokens["surface_card"],
                            color=tokens["primary"],
                            shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                        ),
                        on_click=lambda e: open_target("/map/index.html", self.page),
                    ),
                ],
            ),
        )

        # 2. Выбор радиуса поиска (сегмент-контрол 3, 5, 15, 30 км, radius 10)
        radius_buttons = []
        for r_val in [3, 5, 15, 30]:
            is_active = (self.selected_radius_km == r_val)
            radius_buttons.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=14, vertical=6),
                    border_radius=Radius.BUTTON,
                    bgcolor=tokens["primary"] if is_active else tokens["surface_card"],
                    border=ft.Border.all(1, tokens["primary"] if is_active else tokens["border_subtle"]),
                    animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
                    ink=True,
                    on_click=lambda e, val=r_val: self._change_radius(val),
                    content=ft.Text(
                        f"{r_val} км",
                        size=12,
                        weight=ft.FontWeight.W_600 if is_active else ft.FontWeight.W_500,
                        color=tokens["on_primary"] if is_active else tokens["text_primary"],
                    ),
                )
            )

        # 3. Быстрый выбор локации (Города и Заповедники)
        location_chips = []
        for loc in LOCATIONS_PRESETS:
            is_loc_active = (loc["id"] == self.selected_location["id"])
            loc_title = loc["name_be"] if lang == "be" else loc["name_ru"]
            loc_icon = ft.Icons.PARK if loc["type"] == "park" else (ft.Icons.GRASS if loc["type"] == "reserve" else ft.Icons.LOCATION_CITY)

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

        # 4. Расчет видов в радиусе вокруг выбранной локации (Haversine Spatial Query)
        center_lat, center_lon = self.selected_location["coords"]
        species_in_radius = []

        for sp in all_species:
            coords_list = json.loads(sp["coordinates_json"]) if isinstance(sp["coordinates_json"], str) else sp.get("coordinates_json", [])
            min_dist = float("inf")

            for c in coords_list:
                dist = haversine_km(center_lat, center_lon, c[0], c[1])
                if dist < min_dist:
                    min_dist = dist

            # Если расстояние укладывается в расширенный радиус биотопа
            if min_dist <= self.selected_radius_km * 2.5:
                species_in_radius.append({
                    "species": sp,
                    "distance_km": min_dist
                })

        species_in_radius.sort(key=lambda x: x["distance_km"])

        # Карточки найденных видов в радиусе (плоские гербарные карточки)
        species_result_cards = []
        for item in species_in_radius:
            sp = item["species"]
            dist_val = item["distance_km"]
            cat_color = get_category_color(sp["category"], is_dark)
            sp_name = sp["name_be"] if lang == "be" else sp["name_ru"]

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
                                content=ft.Image(src=sp["image_url"], fit="cover"),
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
                                    ),
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        controls=[
                                            ft.Container(
                                                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                                border_radius=Radius.CHIP,
                                                bgcolor=cat_color,
                                                content=ft.Text(f"Кат. {sp['category']}", size=10, color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD),
                                            ),
                                            ft.Container(
                                                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                                border_radius=Radius.CHIP,
                                                bgcolor=tokens["primary_container"],
                                                content=ft.Text(f"~{dist_val:.1f} км", size=11, color=tokens["primary"], weight=ft.FontWeight.W_600),
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )

        # 5. Раздел легенды карты (квадратные метки цвета)
        legend_content = ft.Container(
            padding=18,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Row(
                                tight=True,
                                spacing=8,
                                controls=[
                                    ft.Icon(ft.Icons.LAYERS, color=tokens["primary"], size=20),
                                    ft.Text(
                                        "Официальная легенда карты" if lang == "ru" else "Афіцыйная легенда карты",
                                        font_family=Fonts.SERIF,
                                        weight=ft.FontWeight.W_600,
                                        size=16,
                                        color=tokens["text_primary"],
                                    ),
                                ],
                            ),
                            ft.Text("4 категории охраны РБ", size=12, color=tokens["text_secondary"]),
                        ],
                    ),
                    ft.ResponsiveRow(
                        spacing=12,
                        run_spacing=8,
                        controls=[
                            ft.Container(
                                col={"sm": 6, "md": 3},
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Container(width=12, height=12, border_radius=2, bgcolor=tokens["cat_i"]),
                                        ft.Text("I — На грани исчезновения", size=12, color=tokens["text_primary"]),
                                    ],
                                ),
                            ),
                            ft.Container(
                                col={"sm": 6, "md": 3},
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Container(width=12, height=12, border_radius=2, bgcolor=tokens["cat_ii"]),
                                        ft.Text("II — Исчезающие виды", size=12, color=tokens["text_primary"]),
                                    ],
                                ),
                            ),
                            ft.Container(
                                col={"sm": 6, "md": 3},
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Container(width=12, height=12, border_radius=2, bgcolor=tokens["cat_iii"]),
                                        ft.Text("III — Уязвимые виды", size=12, color=tokens["text_primary"]),
                                    ],
                                ),
                            ),
                            ft.Container(
                                col={"sm": 6, "md": 3},
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Container(width=12, height=12, border_radius=2, bgcolor=tokens["cat_iv"]),
                                        ft.Text("IV — Под контролем", size=12, color=tokens["text_primary"]),
                                    ],
                                ),
                            ),
                        ],
                    ),
                    ft.Row(
                        wrap=True,
                        spacing=12,
                        controls=[
                            ft.Text("Обозначения:", size=12, weight=ft.FontWeight.W_600, color=tokens["text_secondary"]),
                            ft.Row([ft.Icon(ft.Icons.PETS, size=14, color=tokens["primary"]), ft.Text("Млекопитающие", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.FLIGHT, size=14, color=tokens["primary"]), ft.Text("Птицы", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.WATER, size=14, color=tokens["primary"]), ft.Text("Рыбы / Амфибии", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.BUG_REPORT, size=14, color=tokens["primary"]), ft.Text("Насекомые", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.LOCAL_FLORIST, size=14, color=tokens["primary"]), ft.Text("Растения", size=12, color=tokens["text_primary"])], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.PARK, size=14, color=tokens["primary"]), ft.Text("ООПТ / Нацпарки", size=12, weight=ft.FontWeight.W_600, color=tokens["primary"])], spacing=4, tight=True),
                        ],
                    ),
                ],
            ),
        )

        selected_loc_name = self.selected_location["name_be"] if lang == "be" else self.selected_location["name_ru"]

        self.content = ft.ListView(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=20, vertical=20),
            spacing=18,
            controls=[
                gis_header,
                legend_content,
                # Приподнятая панель сканера радиуса (surface_elevated, radius 20, двухслойная тень)
                ft.Container(
                    padding=20,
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
                                controls=[
                                    ft.Text(
                                        "Интерактивный радиусный сканер" if lang == "ru" else "Інтэрактыўны радыусны сканер",
                                        font_family=Fonts.SERIF,
                                        weight=ft.FontWeight.W_600,
                                        size=18,
                                        color=tokens["text_primary"],
                                    ),
                                    ft.Row(spacing=6, controls=radius_buttons),
                                ],
                            ),
                            ft.Text(
                                "Выберите точку на карте или населенный пункт:" if lang == "ru" else "Абярыце пункт на карце ці населены пункт:",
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
                                controls=[
                                    ft.Row(
                                        tight=True,
                                        spacing=6,
                                        controls=[
                                            ft.Icon(ft.Icons.RADAR, color=tokens["primary"], size=20),
                                            ft.Text(
                                                f"Радиус {self.selected_radius_km} км вокруг «{selected_loc_name}»",
                                                size=15,
                                                weight=ft.FontWeight.W_600,
                                                color=tokens["text_primary"],
                                            ),
                                        ],
                                    ),
                                    ft.Text(
                                        f"Найдено: {len(species_result_cards)}",
                                        size=12,
                                        color=tokens["text_secondary"],
                                        weight=ft.FontWeight.W_500,
                                    ),
                                ],
                            ),
                            ft.ResponsiveRow(
                                spacing=12,
                                run_spacing=12,
                                controls=species_result_cards if species_result_cards else [
                                    ft.Container(
                                        col={"sm": 12},
                                        padding=24,
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Text(
                                            "В этом узком радиусе редких видов не зафиксировано. Попробуйте увеличить радиус до 15 или 30 км.",
                                            color=tokens["text_secondary"],
                                        ),
                                    )
                                ],
                            ),
                        ],
                    ),
                ),
                # Геоинформационная основа на тёплой/лишайниковой подложке
                ft.Container(
                    padding=18,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=get_card_border(is_dark),
                    content=ft.Column(
                        spacing=12,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(
                                        "Геоинформационная основа Республики Беларусь" if lang == "ru" else "Геаінфармацыйная аснова Рэспублікі Беларусь",
                                        font_family=Fonts.SERIF,
                                        weight=ft.FontWeight.W_600,
                                        size=16,
                                        color=tokens["text_primary"],
                                    ),
                                    ft.Text("Спутник • Схема • WGS-84", size=12, color=tokens["text_secondary"]),
                                ],
                            ),
                            ft.Container(
                                height=280,
                                border_radius=Radius.PHOTO,
                                border=ft.Border.all(1, tokens["border_subtle"]),
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                bgcolor=tokens["map_bg"],
                                content=ft.Image(
                                    src="/geo/belarus_map_preview.png",
                                    fit="contain",
                                    height=280,
                                ),
                            ),
                            ft.Row(
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    ft.FilledButton(
                                        icon=ft.Icons.MAP,
                                        content=ft.Text("Открыть динамический ГИС-слой (Топография / Спутник)" if lang == "ru" else "Адкрыць дынамічны ГІС-слой (Тапаграфія / Спадарожнік)", weight=ft.FontWeight.W_600),
                                        style=ft.ButtonStyle(
                                            bgcolor=tokens["primary"],
                                            color=tokens["on_primary"],
                                            shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                            padding=ft.Padding.symmetric(horizontal=18, vertical=12),
                                        ),
                                        on_click=lambda e: open_target("/map/index.html", self.page),
                                    )
                                ],
                            ),
                        ],
                    ),
                ),
                ft.Container(height=24),
            ],
        )

    def _change_radius(self, val: int):
        self.selected_radius_km = val
        self._build_ui()
        self._safe_update()

    def _select_location(self, loc: dict):
        self.selected_location = loc
        self._build_ui()
        self._safe_update()

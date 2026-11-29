import flet as ft
import os
import csv
from datetime import datetime
from typing import Callable, Optional, Dict, Any, List
from ...database.db import db_manager
from ..theme import (
    Fonts,
    Radius,
    get_tokens,
    get_card_border,
    get_category_color,
)

MONTHS_RU = [
    "", "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря"
]
MONTHS_BE = [
    "", "студзеня", "лютага", "сакавіка", "красавіка", "мая", "чэрвеня",
    "ліпеня", "жніўня", "верасня", "кастрычніка", "лістапада", "снежня"
]


class DiaryView(ft.Container):
    def __init__(
        self,
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
        on_select_species: Optional[Callable[[str], None]] = None,
    ):
        super().__init__()
        self.expand = True
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self.on_select_species = on_select_species
        self.selected_species_id: Optional[str] = None
        self.current_lat: float = 53.9000
        self.current_lng: float = 27.5600
        self._all_species_cache: Optional[List[Dict[str, Any]]] = None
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

    def _get_species_list(self) -> List[Dict[str, Any]]:
        if self._all_species_cache is None:
            self._all_species_cache = db_manager.get_species()
        return self._all_species_cache

    @staticmethod
    def _format_human_date(date_str: str, lang: str) -> str:
        try:
            dt = datetime.strptime(date_str.strip(), "%Y-%m-%d %H:%M")
            months = MONTHS_BE if lang == "be" else MONTHS_RU
            return f"{dt.day} {months[dt.month]} {dt.year}, {dt.strftime('%H:%M')}"
        except Exception:
            return date_str

    def _build_ui(self):
        lang = self.get_language()
        is_ru = (lang == "ru")
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.bgcolor = tokens["bg_canvas"]

        observations = db_manager.get_observations()
        species_by_id = {s["id"]: s for s in self._get_species_list()}

        self.name_field = ft.TextField(
            hint_text="Юный натуралист" if is_ru else "Юны натураліст",
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=14),
        )

        self.suggestions_col = ft.Column(spacing=4, visible=False)

        self.species_field = ft.TextField(
            hint_text="Например, европейская рысь" if is_ru else "Напрыклад, еўрапейская рысь",
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=14),
            on_change=self._on_species_query_change,
        )

        self.notes_field = ft.TextField(
            hint_text="Опишите биотоп, поведение, следы" if is_ru else "Апішыце біятоп, паводзіны, сляды",
            multiline=True,
            min_lines=3,
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=14),
        )

        def _labeled_field(label_text: str, field: ft.Control) -> ft.Control:
            return ft.Column(
                spacing=6,
                controls=[
                    ft.Text(label_text, size=12, weight=ft.FontWeight.W_500, color=tokens["text_secondary"]),
                    field,
                ],
            )

        # Таймлайн наблюдений
        obs_cards = []
        if not observations:
            obs_cards.append(
                ft.Container(
                    padding=32,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=get_card_border(is_dark),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=10,
                        controls=[
                            ft.Container(
                                width=56,
                                height=56,
                                border_radius=28,
                                bgcolor=tokens["primary_container"],
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(ft.Icons.EXPLORE, size=28, color=tokens["primary"]),
                            ),
                            ft.Text(
                                "Записей пока нет. Добавьте первое наблюдение" if is_ru else "Запісаў пакуль няма. Дадайце першае назіранне",
                                font_family=Fonts.SERIF,
                                weight=ft.FontWeight.W_600,
                                size=18,
                                color=tokens["text_primary"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Text(
                                "Заполните форму выше, чтобы зафиксировать встречу редкого вида в дикой природе Беларуси." if is_ru else "Запоўніце форму вышэй, каб зафіксаваць сустрэчу рэдкага віду ў дзікай прыродзе Беларусі.",
                                size=14,
                                color=tokens["text_secondary"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                    ),
                )
            )
        else:
            for obs in observations:
                matched_sp = species_by_id.get(obs.get("species_id"))
                dot_color = get_category_color(matched_sp["category"], is_dark) if matched_sp else tokens["primary"]
                human_date = self._format_human_date(obs.get("date_created", ""), lang)

                title_ctrl = ft.Text(
                    obs["species_guess"],
                    font_family=Fonts.SERIF,
                    size=18,
                    weight=ft.FontWeight.W_600,
                    color=tokens["text_primary"],
                )
                if matched_sp and self.on_select_species:
                    title_ctrl = ft.Container(
                        ink=True,
                        on_click=lambda e, sid=matched_sp["id"]: self.on_select_species(sid),
                        content=ft.Text(
                            obs["species_guess"],
                            font_family=Fonts.SERIF,
                            size=18,
                            weight=ft.FontWeight.W_600,
                            color=tokens["primary"],
                        ),
                    )

                obs_cards.append(
                    ft.Row(
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        controls=[
                            ft.Column(
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                spacing=0,
                                controls=[
                                    ft.Container(height=16),
                                    ft.Container(
                                        width=12,
                                        height=12,
                                        border_radius=6,
                                        bgcolor=dot_color,
                                        border=ft.Border.all(2, tokens["surface_card"]),
                                    ),
                                    ft.Container(
                                        width=2,
                                        height=76,
                                        bgcolor=tokens["border_subtle"],
                                    ),
                                ],
                            ),
                            ft.Container(
                                expand=True,
                                padding=16,
                                border_radius=Radius.CARD,
                                bgcolor=tokens["surface_card"],
                                border=get_card_border(is_dark),
                                content=ft.Column(
                                    spacing=6,
                                    controls=[
                                        ft.Row(
                                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                            wrap=True,
                                            controls=[
                                                title_ctrl,
                                                ft.Text(
                                                    human_date,
                                                    size=12,
                                                    weight=ft.FontWeight.W_500,
                                                    color=tokens["text_secondary"],
                                                ),
                                            ],
                                        ),
                                        ft.Row(
                                            spacing=6,
                                            wrap=True,
                                            controls=[
                                                ft.Text("Наблюдатель" if is_ru else "Назіральнік", size=12, color=tokens["text_secondary"]),
                                                ft.Text(obs["user_name"], size=12, weight=ft.FontWeight.W_600, color=tokens["text_primary"]),
                                            ],
                                        ),
                                        ft.Text(obs["notes"], size=15, color=tokens["text_primary"]),
                                        ft.Container(
                                            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                            border_radius=Radius.CHIP,
                                            bgcolor=ft.Colors.with_opacity(0.12, tokens["accent_amber"]),
                                            content=ft.Row(
                                                tight=True,
                                                spacing=4,
                                                controls=[
                                                    ft.Icon(ft.Icons.MY_LOCATION, size=12, color=tokens["accent_amber"]),
                                                    ft.Text(
                                                        f"{obs['latitude']:.4f}, {obs['longitude']:.4f}",
                                                        size=12,
                                                        weight=ft.FontWeight.W_500,
                                                        color=tokens["text_primary"],
                                                    ),
                                                ],
                                            ),
                                        ),
                                    ],
                                ),
                            ),
                        ],
                    )
                )

        self.export_status = ft.Text("", size=12, color=tokens["cat_iv"], weight=ft.FontWeight.W_600)

        # Плоская форма в сетке 12 колонок (без тени!)
        form_card = ft.Container(
            padding=24,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.Column(
                spacing=18,
                controls=[
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Icon(ft.Icons.NOTE_ADD, color=tokens["primary"], size=20),
                            ft.Text(
                                "Новая полевая запись" if is_ru else "Новы палявы запіс",
                                font_family=Fonts.SERIF,
                                size=18,
                                weight=ft.FontWeight.W_600,
                                color=tokens["text_primary"],
                            ),
                        ],
                    ),
                    ft.ResponsiveRow(
                        spacing=16,
                        run_spacing=16,
                        controls=[
                            ft.Container(
                                col={"xs": 12, "md": 4},
                                content=_labeled_field("Ваше имя" if is_ru else "Ваша імя", self.name_field),
                            ),
                            ft.Container(
                                col={"xs": 12, "md": 8},
                                content=ft.Column(
                                    spacing=6,
                                    controls=[
                                        _labeled_field("Предполагаемый вид" if is_ru else "Меркаваны від", self.species_field),
                                        self.suggestions_col,
                                    ],
                                ),
                            ),
                            ft.Container(
                                col={"xs": 12},
                                content=_labeled_field("Заметки о биотопе и поведении" if is_ru else "Нататкі аб біятопе і паводзінах", self.notes_field),
                            ),
                        ],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        wrap=True,
                        spacing=12,
                        controls=[
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                border_radius=Radius.CHIP,
                                bgcolor=ft.Colors.with_opacity(0.12, tokens["accent_amber"]),
                                content=ft.Row(
                                    tight=True,
                                    spacing=6,
                                    controls=[
                                        ft.Icon(ft.Icons.MY_LOCATION, size=14, color=tokens["accent_amber"]),
                                        ft.Text(
                                            f"{self.current_lat:.4f}, {self.current_lng:.4f}",
                                            size=12,
                                            weight=ft.FontWeight.W_500,
                                            color=tokens["text_primary"],
                                        ),
                                    ],
                                ),
                            ),
                            ft.FilledButton(
                                content=ft.Text("Сохранить наблюдение" if is_ru else "Захаваць назіранне", weight=ft.FontWeight.W_600),
                                icon=ft.Icons.SAVE,
                                style=ft.ButtonStyle(
                                    bgcolor=tokens["primary"],
                                    color=tokens["on_primary"],
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    padding=ft.Padding.symmetric(horizontal=20, vertical=13),
                                ),
                                on_click=self._save_observation,
                            ),
                        ],
                    ),
                ],
            ),
        )

        self.content = ft.ListView(
            expand=True,
            padding=ft.Padding.only(left=24, right=24, top=28, bottom=40),
            spacing=20,
            controls=[
                ft.Column(
                    spacing=6,
                    controls=[
                        ft.Text(
                            "Полевой дневник натуралиста" if is_ru else "Палявы дзённік натураліста",
                            font_family=Fonts.SERIF,
                            size=28,
                            weight=ft.FontWeight.BOLD,
                            color=tokens["text_primary"],
                        ),
                        ft.Text(
                            "Фиксация находок редких видов в дикой природе Беларуси. Работает автономно без интернета." if is_ru else "Фіксацыя знаходак рэдкіх відаў у дзікай прыродзе Беларусі. Працуе аўтаномна без інтэрнэту.",
                            size=15,
                            color=tokens["text_secondary"],
                        ),
                    ],
                ),
                form_card,
                ft.Column(
                    spacing=12,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            wrap=True,
                            spacing=10,
                            controls=[
                                ft.Text(
                                    "История полевых находок" if is_ru else "Гісторыя палявых знаходак",
                                    font_family=Fonts.SERIF,
                                    weight=ft.FontWeight.W_600,
                                    size=18,
                                    color=tokens["text_primary"],
                                ),
                                ft.OutlinedButton(
                                    content=ft.Text("Экспорт в CSV" if is_ru else "Экспарт у CSV"),
                                    icon=ft.Icons.DOWNLOAD,
                                    style=ft.ButtonStyle(
                                        color=tokens["primary"],
                                        side=ft.BorderSide(1, tokens["border_subtle"]),
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._export_to_csv,
                                ),
                            ],
                        ),
                        self.export_status,
                        ft.Column(spacing=12, controls=obs_cards),
                    ],
                ),
            ],
        )

    def _on_species_query_change(self, e):
        q = (e.control.value or "").strip().lower()
        self.selected_species_id = None
        if len(q) < 2:
            self.suggestions_col.visible = False
            self.suggestions_col.controls.clear()
            self._safe_update()
            return

        lang = self.get_language()
        tokens = self._tokens()
        matches = [
            s for s in self._get_species_list()
            if q in s["name_ru"].lower() or q in s["name_be"].lower() or q in s["name_lat"].lower()
        ][:6]

        self.suggestions_col.controls.clear()
        for sp in matches:
            sp_name = sp["name_be"] if lang == "be" else sp["name_ru"]
            self.suggestions_col.controls.append(
                ft.Container(
                    height=44,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["surface_elevated"],
                    border=ft.Border.all(1, tokens["border_subtle"]),
                    ink=True,
                    on_click=lambda ev, s=sp, n=sp_name: self._pick_species_suggestion(s, n),
                    content=ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=28,
                                height=28,
                                border_radius=Radius.PHOTO,
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                content=ft.Image(src=sp["image_url"], fit="cover"),
                            ),
                            ft.Text(sp_name, size=13, weight=ft.FontWeight.W_600, color=tokens["text_primary"]),
                            ft.Text(sp["name_lat"], size=12, italic=True, color=tokens["text_secondary"], expand=True),
                        ],
                    ),
                )
            )
        self.suggestions_col.visible = bool(matches)
        self._safe_update()

    def _pick_species_suggestion(self, sp: Dict[str, Any], display_name: str):
        self.species_field.value = display_name
        self.selected_species_id = sp["id"]
        self.suggestions_col.visible = False
        self.suggestions_col.controls.clear()
        self._safe_update()

    def _save_observation(self, e):
        lang = self.get_language()
        guess = (self.species_field.value or "").strip()
        if not guess:
            return
        user = (self.name_field.value or "").strip() or ("Юный натуралист" if lang == "ru" else "Юны натураліст")
        notes = (self.notes_field.value or "").strip() or ("Встречен в естественной среде обитания." if lang == "ru" else "Сустрэты ў натуральным асяроддзі.")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

        db_manager.add_observation(
            species_guess=guess,
            user_name=user,
            notes=notes,
            lat=self.current_lat,
            lng=self.current_lng,
            date_str=now_str,
            species_id=self.selected_species_id,
        )

        self.species_field.value = ""
        self.notes_field.value = ""
        self.selected_species_id = None
        self._build_ui()
        self._safe_update()

    def _export_to_csv(self, e):
        lang = self.get_language()
        tokens = self._tokens()
        observations = db_manager.get_observations()
        if not observations:
            self.export_status.value = "Нет наблюдений для экспорта." if lang == "ru" else "Няма назіранняў для экспарту."
            self.export_status.color = tokens["accent_amber"]
            try:
                self.export_status.update()
            except RuntimeError:
                pass
            return

        export_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "field_observations_report.csv"))

        with open(export_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["ID", "Наблюдатель", "Предполагаемый вид", "Заметки о биотопе", "Широта (GPS)", "Долгота (GPS)", "Дата и время фиксации"])
            for o in observations:
                writer.writerow([
                    o["id"],
                    o["user_name"],
                    o["species_guess"],
                    o["notes"],
                    f"{o['latitude']:.4f}",
                    f"{o['longitude']:.4f}",
                    o["date_created"],
                ])

        self.export_status.value = (
            f"Отчет экспортирован в {os.path.basename(export_path)} ({len(observations)} записей)."
            if lang == "ru"
            else f"Справаздача экспартавана ў {os.path.basename(export_path)} ({len(observations)} запісаў)."
        )
        self.export_status.color = tokens["cat_iv"]
        try:
            self.export_status.update()
        except RuntimeError:
            pass

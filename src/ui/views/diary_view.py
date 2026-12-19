import csv
import io
import os
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional
import flet as ft
from PIL import Image

from ...database.db import db_manager
from ...domain_constants import normalize_search_text
from ...utils import (
    get_app_data_dir,
    get_observation_photos_dir,
    load_thumbnail_src,
)
from ..base_view import BaseViewMixin
from ..theme import (
    Fonts,
    Radius,
    get_card_border,
    get_category_color,
)

MONTHS_RU = [
    "", "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]
MONTHS_BE = [
    "", "студзеня", "лютага", "сакавіка", "красавіка", "мая", "чэрвеня",
    "ліпеня", "жніўня", "верасня", "кастрычніка", "лістапада", "снежня",
]

# Реальные опорные точки заповедников, нацпарков и областей Беларуси
DIARY_LOCATION_PRESETS = [
    {"key": "pushcha", "ru": "НП Беловежская пуща", "be": "НП Белавежская пушча", "lat": 52.5724, "lng": 23.8016},
    {"key": "berezina", "ru": "Березинский заповедник", "be": "Бярэзінскі запаведнік", "lat": 54.7300, "lng": 28.3500},
    {"key": "pripyat", "ru": "НП Припятский (Полесье)", "be": "НП Прыпяцкі (Палессе)", "lat": 52.0210, "lng": 27.8100},
    {"key": "naroch", "ru": "НП Нарочанский", "be": "НП Нарачанскі", "lat": 54.8500, "lng": 26.8500},
    {"key": "braslav", "ru": "НП Браславские озёра", "be": "НП Браслаўскія азёры", "lat": 55.6300, "lng": 27.0500},
    {"key": "sporovo", "ru": "Заказник Споровский", "be": "Заказнік Спораўскі", "lat": 52.4167, "lng": 25.1667},
    {"key": "minsk", "ru": "Минская область (Минск)", "be": "Мінская вобласць (Мінск)", "lat": 53.9006, "lng": 27.5590},
    {"key": "brest", "ru": "Брестская область (Брест)", "be": "Брэсцкая вобласць (Брэст)", "lat": 52.0976, "lng": 23.7341},
    {"key": "grodno", "ru": "Гродненская область (Гродно)", "be": "Гродзенская вобласць (Гродна)", "lat": 53.6884, "lng": 23.8258},
    {"key": "vitebsk", "ru": "Витебская область (Витебск)", "be": "Віцебская вобласць (Віцебск)", "lat": 55.1904, "lng": 30.2049},
    {"key": "gomel", "ru": "Гомельская область (Гомель)", "be": "Гомельская вобласць (Гомель)", "lat": 52.4345, "lng": 30.9754},
    {"key": "mogilev", "ru": "Могилёвская область (Могилёв)", "be": "Магілёўская вобласць (Магілёў)", "lat": 53.8938, "lng": 30.3353},
    {"key": "custom", "ru": "Ввести координаты вручную (GPS)", "be": "Увесці каардынаты ўручную (GPS)", "lat": None, "lng": None},
]

# Географические границы Республики Беларусь для мягкой валидации полевых координат
BELARUS_LAT_RANGE = (51.20, 56.20)
BELARUS_LNG_RANGE = (23.15, 32.85)


def _sanitize_csv_text(value: Any) -> str:
    """Защита текстовых ячеек от формульной CSV-инъекции при открытии в Excel / LibreOffice."""
    s = "" if value is None else str(value)
    if s and s.lstrip()[:1] in ("=", "+", "-", "@"):
        return "'" + s
    if s and s[:1] in ("\t", "\r"):
        return "'" + s
    return s


class DiaryView(BaseViewMixin, ft.Container):
    def __init__(
        self,
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
        on_select_species: Optional[Callable[[str], None]] = None,
        file_picker: Optional[ft.FilePicker] = None,
        initial_width: Optional[float] = None,
    ):
        super().__init__()
        self._init_scroll_tracker()
        self.expand = True
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self.on_select_species = on_select_species
        self._viewport_width: Optional[float] = (
            float(initial_width) if initial_width is not None and float(initial_width) > 0 else None
        )

        self.file_picker = file_picker if file_picker is not None else ft.FilePicker()
        self.file_picker.on_result = self._on_photo_picked

        # Черновик формы сохраняется при переключении вкладок, темы и языка
        self.selected_species_id: Optional[str] = None
        self.draft_name: str = ""
        self.draft_species: str = ""
        self.draft_notes: str = ""
        self.selected_preset_key: str = "pushcha"
        self.current_lat: float = 52.5724
        self.current_lng: float = 23.8016
        self.lat_text: str = "52.5724"
        self.lng_text: str = "23.8016"
        self.attached_photo_path: Optional[str] = None
        self._draft_photo_created: Optional[str] = None
        self.form_feedback: Optional[tuple[str, str]] = None  # ("error" | "warn" | "ok", msg)

        self._build_ui()

    def _get_species_list(self) -> List[Dict[str, Any]]:
        return db_manager.get_species()

    @staticmethod
    def _format_human_date(date_str: str, lang: str) -> str:
        try:
            dt = datetime.strptime(date_str.strip(), "%Y-%m-%d %H:%M")
            months = MONTHS_BE if lang == "be" else MONTHS_RU
            return f"{dt.day} {months[dt.month]} {dt.year}, {dt.strftime('%H:%M')}"
        except Exception:
            return date_str

    @staticmethod
    def _is_inside_belarus(lat: float, lng: float) -> bool:
        return (
            BELARUS_LAT_RANGE[0] <= lat <= BELARUS_LAT_RANGE[1]
            and BELARUS_LNG_RANGE[0] <= lng <= BELARUS_LNG_RANGE[1]
        )

    def _cleanup_unsaved_draft_photo(self):
        """Удаляет предыдущий несохранённый временный снимок при замене или сбросе фото в форме."""
        old_path = self._draft_photo_created
        self._draft_photo_created = None
        if not old_path or not os.path.exists(old_path):
            return
        photos_root = os.path.abspath(get_observation_photos_dir())
        if os.path.abspath(old_path).startswith(photos_root):
            try:
                os.remove(old_path)
            except OSError:
                pass

    def _build_ui(self):
        lang = self.get_language()
        is_ru = lang == "ru"
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.bgcolor = tokens["bg_canvas"]

        is_mobile = self._is_mobile()
        h_pad = self._page_h_padding(24)
        card_pad = self._card_padding(24)

        observations = db_manager.get_observations()
        species_by_id = {s["id"]: s for s in self._get_species_list()}

        self.name_field = ft.TextField(
            value=self.draft_name,
            hint_text="Юный натуралист" if is_ru else "Юны натураліст",
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=12),
            on_change=lambda e: setattr(self, "draft_name", e.control.value or ""),
        )

        self.suggestions_col = ft.Column(spacing=4, visible=False)

        self.species_field = ft.TextField(
            value=self.draft_species,
            hint_text="Например, европейская рысь" if is_ru else "Напрыклад, еўрапейская рысь",
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=12),
            on_change=self._on_species_query_change,
        )

        self.location_dropdown = ft.Dropdown(
            value=self.selected_preset_key,
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            expand=True,
            options=[
                ft.dropdown.Option(
                    key=p["key"],
                    text=p["ru"] if is_ru else p["be"],
                )
                for p in DIARY_LOCATION_PRESETS
            ],
            on_select=self._on_preset_change,
        )

        self.lat_field = ft.TextField(
            value=self.lat_text,
            hint_text="52.5724",
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=12),
            on_change=self._on_manual_coord_change,
        )

        self.lng_field = ft.TextField(
            value=self.lng_text,
            hint_text="23.8016",
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=12),
            on_change=self._on_manual_coord_change,
        )

        self.notes_field = ft.TextField(
            value=self.draft_notes,
            hint_text="Опишите биотоп, поведение, следы" if is_ru else "Апішыце біятоп, паводзіны, сляды",
            multiline=True,
            min_lines=3,
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=12),
            on_change=lambda e: setattr(self, "draft_notes", e.control.value or ""),
        )

        def _labeled_field(label_text: str, field: ft.Control) -> ft.Control:
            return ft.Column(
                spacing=6,
                controls=[
                    ft.Text(label_text, size=12, weight=ft.FontWeight.W_500, color=tokens["text_secondary"]),
                    field,
                ],
            )

        # Блок прикреплённого фото в форме
        photo_preview_row: List[ft.Control] = [
            ft.OutlinedButton(
                content=ft.Text(
                    ("Заменить фото" if self.attached_photo_path else "Прикрепить фото находки")
                    if is_ru
                    else ("Замяніць фота" if self.attached_photo_path else "Прымацаваць фота знаходкі")
                ),
                icon=ft.Icons.ADD_A_PHOTO_OUTLINED,
                style=ft.ButtonStyle(
                    color=tokens["primary"],
                    side=ft.BorderSide(1, tokens["border_subtle"]),
                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                ),
                on_click=self._pick_observation_photo,
            )
        ]

        if self.attached_photo_path and os.path.exists(self.attached_photo_path):
            photo_preview_row.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                    border_radius=Radius.CHIP,
                    bgcolor=tokens["surface_elevated"],
                    border=ft.Border.all(1, tokens["border_subtle"]),
                    content=ft.Row(
                        tight=True,
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=32,
                                height=32,
                                border_radius=Radius.PHOTO,
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                content=ft.Image(
                                    src=load_thumbnail_src(self.attached_photo_path, max_side=96),
                                    fit="cover",
                                    cache_width=80,
                                ),
                            ),
                            ft.Container(
                                width=140 if is_mobile else 220,
                                content=ft.Text(
                                    os.path.basename(self.attached_photo_path),
                                    size=12,
                                    color=tokens["text_primary"],
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.CLOSE,
                                icon_size=15,
                                width=26,
                                height=26,
                                padding=ft.Padding.all(2),
                                icon_color=tokens["text_secondary"],
                                tooltip="Убрать фото" if is_ru else "Прыбраць фота",
                                on_click=self._remove_attached_photo,
                            ),
                        ],
                    ),
                )
            )

        feedback_banner = ft.Container(visible=False)
        if self.form_feedback:
            f_kind, f_msg = self.form_feedback
            f_color = (
                tokens["accent_crimson"]
                if f_kind == "error"
                else (tokens["accent_amber"] if f_kind == "warn" else tokens["cat_iv"])
            )
            feedback_banner = ft.Container(
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                border_radius=Radius.CHIP,
                bgcolor=ft.Colors.with_opacity(0.12, f_color),
                border=ft.Border.all(1, ft.Colors.with_opacity(0.35, f_color)),
                content=ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            ft.Icons.ERROR_OUTLINE if f_kind == "error" else ft.Icons.CHECK_CIRCLE_OUTLINE,
                            size=16,
                            color=f_color,
                        ),
                        ft.Text(f_msg, size=12, weight=ft.FontWeight.W_500, color=tokens["text_primary"], expand=True),
                    ],
                ),
            )

        # Таймлайн наблюдений
        obs_cards: List[ft.Control] = []
        if not observations:
            obs_cards.append(
                ft.Container(
                    padding=24 if is_mobile else 32,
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
                                "Записей пока нет. Добавьте первое наблюдение"
                                if is_ru
                                else "Запісаў пакуль няма. Дадайце першае назіранне",
                                font_family=Fonts.SERIF,
                                weight=ft.FontWeight.W_600,
                                size=17 if is_mobile else 18,
                                color=tokens["text_primary"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Text(
                                "Заполните форму выше, выберите район или введите координаты GPS и прикрепите снимок."
                                if is_ru
                                else "Запоўніце форму вышэй, абярыце раён ці ўвядзіце каардынаты GPS і прымацуйце здымак.",
                                size=13 if is_mobile else 14,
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
                obs_photo = obs.get("photo_path")
                has_obs_photo = bool(obs_photo and os.path.exists(obs_photo))

                title_ctrl: ft.Control = ft.Text(
                    obs["species_guess"],
                    font_family=Fonts.SERIF,
                    size=16 if is_mobile else 18,
                    weight=ft.FontWeight.W_600,
                    color=tokens["text_primary"],
                    expand=True,
                )
                if matched_sp and self.on_select_species:
                    title_ctrl = ft.Container(
                        expand=True,
                        ink=True,
                        on_click=lambda e, sid=matched_sp["id"]: self.on_select_species(sid),
                        content=ft.Row(
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    obs["species_guess"],
                                    font_family=Fonts.SERIF,
                                    size=16 if is_mobile else 18,
                                    weight=ft.FontWeight.W_600,
                                    color=tokens["primary"],
                                    expand=True,
                                    max_lines=2,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Icon(ft.Icons.OPEN_IN_NEW, size=14, color=tokens["primary"]),
                            ],
                        ),
                    )

                body_row_controls: List[ft.Control] = []
                if has_obs_photo:
                    body_row_controls.append(
                        ft.Container(
                            width=68 if is_mobile else 76,
                            height=68 if is_mobile else 76,
                            border_radius=Radius.PHOTO,
                            clip_behavior=ft.ClipBehavior.HARD_EDGE,
                            border=ft.Border.all(1, tokens["border_subtle"]),
                            content=ft.Image(
                                src=load_thumbnail_src(obs_photo, max_side=180),
                                fit="cover",
                                cache_width=160,
                            ),
                        )
                    )

                body_row_controls.append(
                    ft.Column(
                        expand=True,
                        spacing=6,
                        controls=[
                            ft.Row(
                                spacing=6,
                                wrap=True,
                                controls=[
                                    ft.Text(
                                        "Наблюдатель:" if is_ru else "Назіральнік:",
                                        size=12,
                                        color=tokens["text_secondary"],
                                    ),
                                    ft.Text(
                                        obs["user_name"],
                                        size=12,
                                        weight=ft.FontWeight.W_600,
                                        color=tokens["text_primary"],
                                    ),
                                ],
                            ),
                            ft.Text(obs["notes"], size=13 if is_mobile else 14, color=tokens["text_primary"]),
                        ],
                    )
                )

                obs_cards.append(
                    ft.Row(
                        spacing=10 if is_mobile else 12,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        controls=[
                            *(
                                []
                                if is_mobile
                                else [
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
                                                height=84,
                                                bgcolor=tokens["border_subtle"],
                                            ),
                                        ],
                                    )
                                ]
                            ),
                            ft.Container(
                                expand=True,
                                padding=14 if is_mobile else 16,
                                border_radius=Radius.CARD,
                                bgcolor=tokens["surface_card"],
                                border=get_card_border(is_dark),
                                content=ft.Column(
                                    spacing=8,
                                    controls=[
                                        ft.Row(
                                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                            vertical_alignment=ft.CrossAxisAlignment.START,
                                            spacing=8,
                                            controls=[
                                                title_ctrl,
                                                ft.Row(
                                                    tight=True,
                                                    spacing=4,
                                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                                    controls=[
                                                        ft.Text(
                                                            human_date,
                                                            size=11 if is_mobile else 12,
                                                            weight=ft.FontWeight.W_500,
                                                            color=tokens["text_secondary"],
                                                        ),
                                                        ft.IconButton(
                                                            icon=ft.Icons.DELETE_OUTLINE,
                                                            icon_size=17,
                                                            width=30,
                                                            height=30,
                                                            padding=ft.Padding.all(4),
                                                            icon_color=tokens["text_secondary"],
                                                            tooltip="Удалить запись" if is_ru else "Выдаліць запіс",
                                                            on_click=lambda e, oid=obs["id"], ppath=obs_photo: self._delete_observation(
                                                                oid, ppath
                                                            ),
                                                        ),
                                                    ],
                                                ),
                                            ],
                                        ),
                                        ft.Row(
                                            spacing=10 if is_mobile else 12,
                                            vertical_alignment=ft.CrossAxisAlignment.START,
                                            controls=body_row_controls,
                                        ),
                                        ft.Row(
                                            spacing=8,
                                            wrap=True,
                                            run_spacing=6,
                                            controls=[
                                                ft.Container(
                                                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                                    border_radius=Radius.CHIP,
                                                    bgcolor=ft.Colors.with_opacity(0.12, tokens["accent_amber"]),
                                                    content=ft.Row(
                                                        tight=True,
                                                        spacing=4,
                                                        controls=[
                                                            ft.Icon(
                                                                ft.Icons.MY_LOCATION,
                                                                size=12,
                                                                color=tokens["accent_amber"],
                                                            ),
                                                            ft.Text(
                                                                f"{obs['latitude']:.4f}° N, {obs['longitude']:.4f}° E",
                                                                size=12,
                                                                weight=ft.FontWeight.W_500,
                                                                color=tokens["text_primary"],
                                                            ),
                                                        ],
                                                    ),
                                                ),
                                                *(
                                                    [
                                                        ft.Container(
                                                            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                                            border_radius=Radius.CHIP,
                                                            bgcolor=tokens["primary_container"],
                                                            content=ft.Row(
                                                                tight=True,
                                                                spacing=4,
                                                                controls=[
                                                                    ft.Icon(
                                                                        ft.Icons.PHOTO_CAMERA_OUTLINED,
                                                                        size=12,
                                                                        color=tokens["primary"],
                                                                    ),
                                                                    ft.Text(
                                                                        "Фотодоказательство"
                                                                        if is_ru
                                                                        else "Фотадоказ",
                                                                        size=11,
                                                                        weight=ft.FontWeight.W_500,
                                                                        color=tokens["primary"],
                                                                    ),
                                                                ],
                                                            ),
                                                        )
                                                    ]
                                                    if has_obs_photo
                                                    else []
                                                ),
                                            ],
                                        ),
                                    ],
                                ),
                            ),
                        ],
                    )
                )

        self.export_status = ft.Text("", size=12, color=tokens["cat_iv"], weight=ft.FontWeight.W_600)

        form_card = ft.Container(
            padding=card_pad,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.Column(
                spacing=16,
                controls=[
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.NOTE_ADD, color=tokens["primary"], size=20),
                            ft.Text(
                                "Новая полевая запись" if is_ru else "Новы палявы запіс",
                                font_family=Fonts.SERIF,
                                size=17 if is_mobile else 18,
                                weight=ft.FontWeight.W_600,
                                color=tokens["text_primary"],
                                expand=True,
                            ),
                        ],
                    ),
                    ft.ResponsiveRow(
                        spacing=14,
                        run_spacing=14,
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
                                        _labeled_field(
                                            "Предполагаемый вид" if is_ru else "Меркаваны від",
                                            self.species_field,
                                        ),
                                        self.suggestions_col,
                                    ],
                                ),
                            ),
                            ft.Container(
                                col={"xs": 12, "md": 6},
                                content=_labeled_field(
                                    "Территория / заповедник Беларуси"
                                    if is_ru
                                    else "Тэрыторыя / запаведнік Беларусі",
                                    self.location_dropdown,
                                ),
                            ),
                            ft.Container(
                                col={"xs": 6, "md": 3},
                                content=_labeled_field("Широта (N)" if is_ru else "Шырата (N)", self.lat_field),
                            ),
                            ft.Container(
                                col={"xs": 6, "md": 3},
                                content=_labeled_field("Долгота (E)" if is_ru else "Даўгата (E)", self.lng_field),
                            ),
                            ft.Container(
                                col={"xs": 12},
                                content=_labeled_field(
                                    "Заметки о биотопе и поведении"
                                    if is_ru
                                    else "Нататкі аб біятопе і паводзінах",
                                    self.notes_field,
                                ),
                            ),
                        ],
                    ),
                    *([feedback_banner] if self.form_feedback else []),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        wrap=True,
                        spacing=12,
                        run_spacing=10,
                        controls=[
                            ft.Row(
                                wrap=True,
                                spacing=10,
                                run_spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=photo_preview_row,
                            ),
                            ft.FilledButton(
                                content=ft.Text(
                                    "Сохранить наблюдение" if is_ru else "Захаваць назіранне",
                                    weight=ft.FontWeight.W_600,
                                ),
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

        self.content = self._bind_scroll_view(
            ft.ListView(
                expand=True,
                padding=ft.Padding.only(
                    left=h_pad,
                    right=h_pad,
                    top=18 if is_mobile else 28,
                    bottom=32 if is_mobile else 40,
                ),
                spacing=18 if is_mobile else 20,
                controls=[
                    ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text(
                                "Полевой дневник натуралиста" if is_ru else "Палявы дзённік натураліста",
                                font_family=Fonts.SERIF,
                                size=22 if is_mobile else 28,
                                weight=ft.FontWeight.BOLD,
                                color=tokens["text_primary"],
                            ),
                            ft.Text(
                                "Фиксация находок редких видов с координатами GPS и фотодоказательством. Работает автономно."
                                if is_ru
                                else "Фіксацыя знаходак рэдкіх відаў з каардынатамі GPS і фотадоказам. Працуе аўтаномна.",
                                size=13 if is_mobile else 15,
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
                                run_spacing=8,
                                controls=[
                                    ft.Text(
                                        f"История полевых находок ({len(observations)})"
                                        if is_ru
                                        else f"Гісторыя палявых знаходак ({len(observations)})",
                                        font_family=Fonts.SERIF,
                                        weight=ft.FontWeight.W_600,
                                        size=17 if is_mobile else 18,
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
        )

    def _on_preset_change(self, e):
        key = e.control.value or "custom"
        self.selected_preset_key = key
        preset = next((p for p in DIARY_LOCATION_PRESETS if p["key"] == key), None)
        if preset and preset["lat"] is not None and preset["lng"] is not None:
            self.current_lat = preset["lat"]
            self.current_lng = preset["lng"]
            self.lat_text = f"{preset['lat']:.4f}"
            self.lng_text = f"{preset['lng']:.4f}"
            self.lat_field.value = self.lat_text
            self.lng_field.value = self.lng_text
            self.form_feedback = None
            if self._get_page() is not None:
                try:
                    self.lat_field.update()
                    self.lng_field.update()
                except RuntimeError:
                    pass

    def _on_manual_coord_change(self, e):
        self.lat_text = (self.lat_field.value or "").strip()
        self.lng_text = (self.lng_field.value or "").strip()
        if self.selected_preset_key != "custom":
            self.selected_preset_key = "custom"
            if self.location_dropdown:
                self.location_dropdown.value = "custom"
                if self._get_page() is not None:
                    try:
                        self.location_dropdown.update()
                    except RuntimeError:
                        pass

    def _parse_and_validate_coords(self, lang: str) -> Optional[tuple[float, float, Optional[str]]]:
        is_ru = lang == "ru"
        try:
            lat = float((self.lat_text or "").replace(",", ".").strip())
            lng = float((self.lng_text or "").replace(",", ".").strip())
        except ValueError:
            self.form_feedback = (
                "error",
                "Введите корректные числовые координаты широты и долготы (например, 52.5724 и 23.8016)."
                if is_ru
                else "Увядзіце карэктныя лікавыя каардынаты шыраты і даўгаты (напрыклад, 52.5724 і 23.8016).",
            )
            return None

        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            self.form_feedback = (
                "error",
                "Координаты выходят за допустимый географический диапазон Земли."
                if is_ru
                else "Каардынаты выходзяць за дапушчальны геаграфічны дыяпазон.",
            )
            return None

        warn_note = None
        if not self._is_inside_belarus(lat, lng):
            warn_note = (
                "Внимание: указанные координаты находятся за пределами границ Беларуси, но запись сохранена."
                if is_ru
                else "Увага: каардынаты знаходзяцца па-за межамі Беларусі, але запіс захаваны."
            )
        return lat, lng, warn_note

    def _pick_observation_photo(self, e=None):
        page = self._get_page()
        if self.file_picker and page is not None:
            self.file_picker.on_result = self._on_photo_picked

            async def _pick():
                try:
                    files = await self.file_picker.pick_files(
                        dialog_title=(
                            "Прикрепить фото наблюдения"
                            if self.get_language() == "ru"
                            else "Прымацаваць фота назірання"
                        ),
                        file_type=ft.FilePickerFileType.IMAGE,
                        allow_multiple=False,
                        with_data=True,
                    )
                    if files and len(files) > 0:
                        self._handle_picked_photo(files[0])
                except Exception as err:
                    lang = self.get_language()
                    self.form_feedback = (
                        "error",
                        f"Не удалось открыть диалог выбора фото: {err}"
                        if lang == "ru"
                        else f"Не ўдалося адкрыць дыялог выбару фота: {err}",
                    )
                    self._build_ui()
                    self._safe_update()

            page.run_task(_pick)

    def _on_photo_picked(self, e: ft.FilePickerResultEvent):
        if e.files and len(e.files) > 0:
            self._handle_picked_photo(e.files[0])

    def _handle_picked_photo(self, file_item):
        if not file_item:
            return
        # На Desktop и Android APK FilePicker заполняет прямой локальный путь file_item.path
        local_path = getattr(file_item, "path", None)
        if local_path and os.path.exists(local_path):
            self._store_observation_photo_from_path(local_path)
            return

        raw_bytes = getattr(file_item, "bytes", None)
        if raw_bytes:
            try:
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    self._save_compressed_observation_image(img)
            except Exception as err:
                lang = self.get_language()
                self.form_feedback = (
                    "error",
                    f"Не удалось обработать выбранный снимок (используйте JPG/PNG/WebP): {err}"
                    if lang == "ru"
                    else f"Не ўдалося апрацаваць выбраны здымак (выкарыстоўвайце JPG/PNG/WebP): {err}",
                )
                self._build_ui()
                self._safe_update()
            return

        lang = self.get_language()
        self.form_feedback = (
            "error",
            "Файл изображения недоступен для чтения." if lang == "ru" else "Файл выявы недаступны для чытання.",
        )
        self._build_ui()
        self._safe_update()

    def _store_observation_photo_from_path(self, source_path: str):
        try:
            with Image.open(source_path) as img:
                self._save_compressed_observation_image(img)
        except Exception as err:
            lang = self.get_language()
            self.form_feedback = (
                "error",
                f"Не удалось обработать фото: {err}" if lang == "ru" else f"Не ўдалося апрацаваць фота: {err}",
            )
            self._build_ui()
            self._safe_update()

    def _save_compressed_observation_image(self, img: Image.Image):
        rgb = img.convert("RGB") if img.mode in ("RGBA", "P", "LA") else img.copy()
        rgb.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        dest_dir = get_observation_photos_dir()
        dest_path = os.path.join(dest_dir, f"obs_{int(time.time() * 1000)}.jpg")
        rgb.save(dest_path, "JPEG", quality=86)

        # Удаляем старый черновой файл, если пользователь заменил фото до сохранения записи
        self._cleanup_unsaved_draft_photo()
        self._draft_photo_created = dest_path
        self.attached_photo_path = dest_path
        self.form_feedback = None
        self._build_ui()
        self._safe_update()

    def _remove_attached_photo(self, e=None):
        self._cleanup_unsaved_draft_photo()
        if self.attached_photo_path and os.path.exists(self.attached_photo_path):
            photos_root = os.path.abspath(get_observation_photos_dir())
            if os.path.abspath(self.attached_photo_path).startswith(photos_root):
                try:
                    os.remove(self.attached_photo_path)
                except OSError:
                    pass
        self.attached_photo_path = None
        self._build_ui()
        self._safe_update()

    def _on_species_query_change(self, e):
        raw_val = e.control.value or ""
        self.draft_species = raw_val
        q = normalize_search_text(raw_val)
        self.selected_species_id = None
        if len(q) < 2:
            self.suggestions_col.visible = False
            self.suggestions_col.controls.clear()
            if self._get_page() is not None:
                try:
                    self.suggestions_col.update()
                except RuntimeError:
                    pass
            return

        lang = self.get_language()
        tokens = self._tokens()
        matches: List[Dict[str, Any]] = []
        for s in self._get_species_list():
            if (
                q in normalize_search_text(s.get("name_ru", ""))
                or q in normalize_search_text(s.get("name_be", ""))
                or q in normalize_search_text(s.get("name_lat", ""))
            ):
                matches.append(s)
                if len(matches) >= 6:
                    break

        self.suggestions_col.controls.clear()
        for sp in matches:
            sp_name = sp["name_be"] if lang == "be" else sp["name_ru"]
            self.suggestions_col.controls.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=7),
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
                                width=30,
                                height=30,
                                border_radius=Radius.PHOTO,
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                content=ft.Image(src=sp["image_url"], fit="cover", cache_width=64),
                            ),
                            ft.Column(
                                spacing=1,
                                expand=True,
                                controls=[
                                    ft.Text(
                                        sp_name,
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=tokens["text_primary"],
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        sp["name_lat"],
                                        size=11,
                                        italic=True,
                                        color=tokens["text_secondary"],
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )
        self.suggestions_col.visible = bool(matches)
        if self._get_page() is not None:
            try:
                self.suggestions_col.update()
            except RuntimeError:
                pass

    def _pick_species_suggestion(self, sp: Dict[str, Any], display_name: str):
        self.draft_species = display_name
        self.species_field.value = display_name
        self.selected_species_id = sp["id"]
        self.suggestions_col.visible = False
        self.suggestions_col.controls.clear()
        if self._get_page() is not None:
            try:
                self.species_field.update()
                self.suggestions_col.update()
            except RuntimeError:
                pass

    def _resolve_exact_species_id(self, guess: str) -> Optional[str]:
        norm = normalize_search_text(guess)
        if not norm:
            return None
        for sp in self._get_species_list():
            if norm in (
                normalize_search_text(sp.get("name_ru", "")),
                normalize_search_text(sp.get("name_be", "")),
                normalize_search_text(sp.get("name_lat", "")),
            ):
                return sp["id"]
        return None

    def _save_observation(self, e):
        lang = self.get_language()
        is_ru = lang == "ru"
        guess = (self.species_field.value or self.draft_species or "").strip()
        if not guess:
            self.form_feedback = (
                "error",
                "Укажите название встреченного вида или его описание."
                if is_ru
                else "Укажыце назву сустрэтага віду ці яго апісанне.",
            )
            self._build_ui()
            self._safe_update()
            return

        parsed = self._parse_and_validate_coords(lang)
        if parsed is None:
            self._build_ui()
            self._safe_update()
            return

        lat, lng, warn_note = parsed
        self.current_lat = lat
        self.current_lng = lng

        species_id = self.selected_species_id or self._resolve_exact_species_id(guess)

        user = (self.name_field.value or self.draft_name or "").strip() or (
            "Юный натуралист" if is_ru else "Юны натураліст"
        )
        notes = (self.notes_field.value or self.draft_notes or "").strip() or (
            "Встречен в естественной среде обитания." if is_ru else "Сустрэты ў натуральным асяроддзі."
        )
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

        db_manager.add_observation(
            species_guess=guess,
            user_name=user,
            notes=notes,
            lat=lat,
            lng=lng,
            date_str=now_str,
            photo_path=self.attached_photo_path,
            species_id=species_id,
        )

        # Фото привязано к сохранённой записи — не удалять как черновик
        self._draft_photo_created = None
        self.draft_species = ""
        self.draft_notes = ""
        self.selected_species_id = None
        self.attached_photo_path = None
        self.form_feedback = (
            ("warn", warn_note)
            if warn_note
            else (
                "ok",
                "Полевое наблюдение успешно сохранено."
                if is_ru
                else "Палявое назіранне паспяхова захавана.",
            )
        )
        self._build_ui()
        self._safe_update()

    def _delete_observation(self, obs_id: int, photo_path: Optional[str] = None):
        deleted = db_manager.delete_observation(obs_id)
        if deleted and photo_path and os.path.exists(photo_path):
            photos_root = os.path.abspath(get_observation_photos_dir())
            if os.path.abspath(photo_path).startswith(photos_root):
                try:
                    os.remove(photo_path)
                except OSError:
                    pass
        self._build_ui()
        self._safe_update()

    def build_csv_bytes(self) -> tuple[bytes, int]:
        """Формирует CSV-отчёт в кодировке UTF-8 с BOM (с защитой от формульной инъекции в Excel)."""
        observations = db_manager.get_observations()
        if not observations:
            return b"", 0

        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow([
            "ID",
            "Наблюдатель",
            "Предполагаемый вид",
            "ID вида КК РБ",
            "Заметки о биотопе",
            "Широта (GPS)",
            "Долгота (GPS)",
            "Дата и время фиксации",
            "Фотодоказательство",
        ])
        for o in observations:
            writer.writerow([
                o["id"],
                _sanitize_csv_text(o["user_name"]),
                _sanitize_csv_text(o["species_guess"]),
                _sanitize_csv_text(o.get("species_id") or ""),
                _sanitize_csv_text(o["notes"]),
                f"{o['latitude']:.4f}",
                f"{o['longitude']:.4f}",
                o["date_created"],
                os.path.basename(o["photo_path"]) if o.get("photo_path") else "",
            ])

        csv_bytes = buf.getvalue().encode("utf-8-sig")
        return csv_bytes, len(observations)

    def _export_to_csv(self, e):
        lang = self.get_language()
        is_ru = lang == "ru"
        tokens = self._tokens()
        page = self._get_page()

        csv_bytes, count = self.build_csv_bytes()
        if count == 0:
            self.export_status.value = "Нет наблюдений для экспорта." if is_ru else "Няма назіранняў для экспарту."
            self.export_status.color = tokens["accent_amber"]
            if page is not None:
                try:
                    self.export_status.update()
                except RuntimeError:
                    pass
            return

        export_path = os.path.join(get_app_data_dir(), "field_observations_report.csv")
        local_saved = False
        try:
            with open(export_path, "wb") as f:
                f.write(csv_bytes)
            local_saved = True
        except OSError:
            pass

        if self.file_picker and page is not None:
            async def _save_dialog():
                try:
                    dest = await self.file_picker.save_file(
                        dialog_title="Сохранить полевой отчет CSV" if is_ru else "Захаваць палявую справаздачу CSV",
                        file_name="field_observations_report.csv",
                        file_type=ft.FilePickerFileType.CUSTOM,
                        allowed_extensions=["csv"],
                        src_bytes=csv_bytes,
                    )
                    if dest:
                        self.export_status.value = (
                            f"Отчёт сохранён: {os.path.basename(dest)} ({count} записей)."
                            if is_ru
                            else f"Справаздача захавана: {os.path.basename(dest)} ({count} запісаў)."
                        )
                        self.export_status.color = tokens["cat_iv"]
                    elif local_saved:
                        self.export_status.value = (
                            f"Копия отчёта сохранена в папке приложения: {os.path.basename(export_path)} ({count} записей)."
                            if is_ru
                            else f"Копія справаздачы захавана ў папцы праграмы: {os.path.basename(export_path)} ({count} запісаў)."
                        )
                        self.export_status.color = tokens["text_secondary"]
                    try:
                        self.export_status.update()
                    except RuntimeError:
                        pass
                except Exception:
                    if local_saved:
                        self.export_status.value = (
                            f"Отчёт готов: {os.path.basename(export_path)} ({count} записей)."
                            if is_ru
                            else f"Справаздача гатова: {os.path.basename(export_path)} ({count} запісаў)."
                        )
                        self.export_status.color = tokens["cat_iv"]
                        try:
                            self.export_status.update()
                        except RuntimeError:
                            pass

            page.run_task(_save_dialog)
            return

        self.export_status.value = (
            f"Отчёт готов: {os.path.basename(export_path)} ({count} записей)."
            if is_ru
            else f"Справаздача гатова: {os.path.basename(export_path)} ({count} запісаў)."
        )
        self.export_status.color = tokens["cat_iv"]
        if page is not None:
            try:
                self.export_status.update()
            except RuntimeError:
                pass

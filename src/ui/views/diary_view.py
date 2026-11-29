import flet as ft
import os
import csv
from datetime import datetime
from typing import Callable, Optional, Dict, Any
from ...database.db import db_manager
from ..theme import (
    Fonts,
    Radius,
    get_tokens,
    get_elevated_shadow,
    get_card_border,
)


class DiaryView(ft.Container):
    def __init__(
        self,
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
    ):
        super().__init__()
        self.expand = True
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

    def _safe_update(self):
        try:
            self.update()
        except RuntimeError:
            pass

    def _build_ui(self):
        lang = self.get_language()
        is_ru = (lang == "ru")
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.bgcolor = tokens["bg_canvas"]

        observations = db_manager.get_observations()

        self.name_field = ft.TextField(
            hint_text="Юный натуралист" if is_ru else "Юны натураліст",
            value="Юный натуралист" if is_ru else "Юны натураліст",
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["surface_card"],
            border_color=tokens["border_subtle"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
        )

        self.species_field = ft.TextField(
            hint_text="Например: Европейская рысь, Зубр, Болотная черепаха..." if is_ru else "Напрыклад: Еўрапейская рысь, Зубр, Балотная чарапаха...",
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["surface_card"],
            border_color=tokens["border_subtle"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
        )

        self.notes_field = ft.TextField(
            hint_text="Опишите характер леса/болота, поведение особи, следы..." if is_ru else "Апішыце характар лесу/балота, паводзіны асобіны, сляды...",
            multiline=True,
            min_lines=2,
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["surface_card"],
            border_color=tokens["border_subtle"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
        )

        def _labeled_field(label_text: str, field: ft.Control) -> ft.Control:
            return ft.Column(
                spacing=4,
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
                                size=16,
                                color=tokens["text_primary"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Text(
                                "Заполните форму выше, чтобы зафиксировать встречу редкого вида в дикой природе Беларуси." if is_ru else "Запоўніце форму вышэй, каб зафіксаваць сустрэчу рэдкага віду ў дзікай прыродзе Беларусі.",
                                size=13,
                                color=tokens["text_secondary"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                    ),
                )
            )
        else:
            for obs in observations:
                obs_cards.append(
                    ft.Row(
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        controls=[
                            # Левая линия таймлайна с точкой цвета категории
                            ft.Column(
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                spacing=0,
                                controls=[
                                    ft.Container(height=14),
                                    ft.Container(
                                        width=12,
                                        height=12,
                                        border_radius=6,
                                        bgcolor=tokens["primary"],
                                        border=ft.Border.all(2, tokens["surface_card"]),
                                    ),
                                    ft.Container(
                                        width=2,
                                        height=76,
                                        bgcolor=tokens["border_subtle"],
                                    ),
                                ],
                            ),
                            # Карточка записи справа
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
                                                ft.Text(
                                                    obs["species_guess"],
                                                    font_family=Fonts.SERIF,
                                                    size=18,
                                                    weight=ft.FontWeight.W_600,
                                                    color=tokens["text_primary"],
                                                ),
                                                ft.Container(
                                                    padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                                                    border_radius=Radius.CHIP,
                                                    bgcolor=tokens["bg_canvas"],
                                                    content=ft.Row(
                                                        tight=True,
                                                        spacing=4,
                                                        controls=[
                                                            ft.Icon(ft.Icons.CALENDAR_TODAY, size=12, color=tokens["text_secondary"]),
                                                            ft.Text(obs["date_created"], size=11, color=tokens["text_secondary"]),
                                                        ],
                                                    ),
                                                ),
                                            ],
                                        ),
                                        ft.Text(
                                            f"{'Наблюдатель' if is_ru else 'Назіральнік'}: {obs['user_name']}",
                                            size=12,
                                            color=tokens["primary"],
                                            weight=ft.FontWeight.W_600,
                                        ),
                                        ft.Text(obs["notes"], size=14, color=tokens["text_primary"]),
                                        ft.Container(
                                            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                            border_radius=Radius.CHIP,
                                            bgcolor=ft.Colors.with_opacity(0.12, tokens["accent_slate"]),
                                            content=ft.Row(
                                                tight=True,
                                                spacing=4,
                                                controls=[
                                                    ft.Icon(ft.Icons.MY_LOCATION, size=12, color=tokens["accent_slate"]),
                                                    ft.Text(
                                                        f"{obs['latitude']:.4f}, {obs['longitude']:.4f}",
                                                        size=11,
                                                        weight=ft.FontWeight.W_500,
                                                        color=tokens["accent_slate"],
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

        self.export_status = ft.Text("", size=12, color=tokens["cat_iv"], weight=ft.FontWeight.BOLD)

        form_card = ft.Container(
            padding=20,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_elevated"],
            border=get_card_border(is_dark),
            shadow=get_elevated_shadow(is_dark),
            content=ft.Column(
                spacing=14,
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
                    _labeled_field("Ваше имя / исследователь" if is_ru else "Ваша імя / даследчык", self.name_field),
                    _labeled_field("Предполагаемый вид" if is_ru else "Меркаваны від", self.species_field),
                    _labeled_field("Заметки о биотопе и поведении" if is_ru else "Нататкі аб біятопе і паводзінах", self.notes_field),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.END,
                        controls=[
                            ft.FilledButton(
                                content=ft.Text("Сохранить наблюдение" if is_ru else "Захаваць назіранне", weight=ft.FontWeight.W_600),
                                icon=ft.Icons.SAVE,
                                style=ft.ButtonStyle(
                                    bgcolor=tokens["primary"],
                                    color=tokens["on_primary"],
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    padding=ft.Padding.symmetric(horizontal=18, vertical=12),
                                ),
                                on_click=self._save_observation,
                            )
                        ],
                    ),
                ],
            ),
        )

        self.content = ft.ListView(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=20, vertical=20),
            spacing=18,
            controls=[
                ft.Column(
                    spacing=4,
                    controls=[
                        ft.Text(
                            "Полевой дневник натуралиста" if is_ru else "Палявы дзённік натураліста",
                            font_family=Fonts.SERIF,
                            size=26,
                            weight=ft.FontWeight.BOLD,
                            color=tokens["text_primary"],
                        ),
                        ft.Text(
                            "Фиксация находок редких видов в дикой природе Беларуси. Работает 100% автономно без интернета." if is_ru else "Фіксацыя знаходак рэдкіх відаў у дзікай прыродзе Беларусі. Працуе 100% аўтаномна без інтэрнэту.",
                            size=14,
                            color=tokens["text_secondary"],
                        ),
                    ],
                ),
                form_card,
                ft.Divider(height=1, color=tokens["border_subtle"]),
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
                ft.Column(spacing=10, controls=obs_cards),
                ft.Container(height=24),
            ],
        )

    def _save_observation(self, e):
        lang = self.get_language()
        guess = self.species_field.value
        if not guess:
            return
        user = self.name_field.value or ("Натуралист" if lang == "ru" else "Натураліст")
        notes = self.notes_field.value or ("Встречен в естественной среде обитания." if lang == "ru" else "Сустрэты ў натуральным асяроддзі.")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

        db_manager.add_observation(
            species_guess=guess,
            user_name=user,
            notes=notes,
            lat=53.9000,
            lng=27.5600,
            date_str=now_str,
        )

        self.species_field.value = ""
        self.notes_field.value = ""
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

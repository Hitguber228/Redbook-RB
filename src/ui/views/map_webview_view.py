"""
Встроенный экран ГИС-карты на базе WebView для мобильных сборок (Android / iOS).
"""

from typing import Callable, Optional
import flet as ft

from ...utils import open_target
from ..base_view import BaseViewMixin
from ..theme import Fonts, Radius


class EmbeddedMapView(BaseViewMixin, ft.Container):
    """Экран встроенной интерактивной карты с компактной верхней панелью возврата."""

    def __init__(
        self,
        url: str,
        on_back: Callable[[], None],
        get_language: Callable[[], str],
        is_dark_mode: Optional[Callable[[], bool]] = None,
    ):
        super().__init__()
        self._init_scroll_tracker()
        self.expand = True
        self.url = url
        self.on_back = on_back
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self._build_ui()

    def _build_ui(self) -> None:
        lang = self.get_language()
        tokens = self._tokens()
        self.bgcolor = tokens["bg_canvas"]

        title_text = "ГИС-карта Беларуси" if lang == "ru" else "ГІС-карта Беларусі"
        top_bar = ft.Container(
            height=46,
            padding=ft.Padding.symmetric(horizontal=12),
            bgcolor=tokens["surface_card"],
            border=ft.Border.only(bottom=ft.BorderSide(1, tokens["border_subtle"])),
            content=ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.OutlinedButton(
                        icon=ft.Icons.ARROW_BACK,
                        content=ft.Text("Назад", size=13),
                        style=ft.ButtonStyle(
                            color=tokens["primary"],
                            side=ft.BorderSide(1, tokens["border_subtle"]),
                            shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                        ),
                        on_click=lambda e: self.on_back(),
                    ),
                    ft.Text(
                        title_text,
                        font_family=Fonts.SERIF,
                        size=16,
                        weight=ft.FontWeight.W_600,
                        color=tokens["text_primary"],
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        expand=True,
                    ),
                ],
            ),
        )

        body_control: ft.Control
        try:
            import flet_webview as fwv

            body_control = fwv.WebView(url=self.url, expand=True)
        except ImportError:
            fallback_msg = (
                "Встроенный просмотр карты недоступен в этом окружении."
                if lang == "ru"
                else "Убудаваны прагляд карты недаступны ў гэтым асяроддзі."
            )
            open_label = "Открыть в браузере" if lang == "ru" else "Адкрыць у браўзеры"
            body_control = ft.Container(
                expand=True,
                alignment=ft.Alignment.CENTER,
                padding=24,
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=14,
                    controls=[
                        ft.Icon(ft.Icons.MAP_OUTLINED, size=48, color=tokens["primary"]),
                        ft.Text(
                            fallback_msg,
                            size=15,
                            color=tokens["text_secondary"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.FilledButton(
                            content=ft.Text(open_label),
                            icon=ft.Icons.OPEN_IN_NEW,
                            on_click=lambda e: open_target(self.url, self._get_page()),
                        ),
                    ],
                ),
            )

        self.content = ft.Column(
            spacing=0,
            expand=True,
            controls=[top_bar, body_control],
        )

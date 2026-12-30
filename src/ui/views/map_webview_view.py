"""
Встроенный экран ГИС-карты:
- на Android / iOS / macOS использует flet_webview.WebView (Android WebView / WKWebView);
- на Windows Desktop использует встроенный Microsoft Edge WebView2 (DesktopMapHost);
- на Linux Desktop использует встроенное окно WebKit2GTK (DesktopMapHost) с запасом открытия в браузере.
"""

import sys
from typing import Callable, Optional
import flet as ft

from ...services.desktop_map_host import desktop_map_host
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
        use_desktop_host: bool = False,
        top_inset_dp: float = 110.0,
        bottom_inset_dp: float = 72.0,
    ):
        super().__init__()
        self._init_scroll_tracker()
        self.expand = True
        self.url = url
        self.on_back = on_back
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self.use_desktop_host = use_desktop_host
        self.top_inset_dp = float(top_inset_dp)
        self.bottom_inset_dp = float(bottom_inset_dp)
        self._build_ui()

    def did_mount(self) -> None:
        super().did_mount()
        if self.use_desktop_host and desktop_map_host.is_available():
            desktop_map_host.show(
                self.url,
                top_inset_dp=self.top_inset_dp,
                bottom_inset_dp=self.bottom_inset_dp,
            )

    def will_unmount(self) -> None:
        if self.use_desktop_host:
            desktop_map_host.hide()
        super().will_unmount()

    def update_insets(self, top_inset_dp: float, bottom_inset_dp: float) -> None:
        self.top_inset_dp = float(top_inset_dp)
        self.bottom_inset_dp = float(bottom_inset_dp)
        if self.use_desktop_host:
            desktop_map_host.update_insets(self.top_inset_dp, self.bottom_inset_dp)

    def _build_linux_body(self, lang: str, tokens: dict) -> ft.Control:
        is_ru = lang == "ru"
        if not desktop_map_host.is_available():
            msg = (
                "Встроенное окно карты WebKitGTK недоступно в этом окружении. "
                "Установите библиотеку libwebkit2gtk-4.1-0 или откройте карту в браузере."
                if is_ru
                else "Убудаванае акно карты WebKitGTK недаступна ў гэтым асяроддзі. "
                "Усталюйце бібліятэку libwebkit2gtk-4.1-0 або адкрыйце карту ў браўзеры."
            )
            btn_browser = "Открыть в браузере" if is_ru else "Адкрыць у браўзеры"
            return ft.Container(
                expand=True,
                alignment=ft.Alignment.CENTER,
                padding=24,
                bgcolor=tokens["bg_canvas"],
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=14,
                    controls=[
                        ft.Icon(ft.Icons.MAP_OUTLINED, size=48, color=tokens["primary"]),
                        ft.Text(
                            msg,
                            size=14,
                            color=tokens["text_secondary"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.FilledButton(
                            content=ft.Text(btn_browser, font_family=Fonts.SANS_500),
                            icon=ft.Icons.OPEN_IN_BROWSER,
                            style=ft.ButtonStyle(
                                bgcolor=tokens["primary"],
                                color=tokens["on_primary"],
                                shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                            ),
                            on_click=lambda e: open_target(self.url, self._get_page()),
                        ),
                    ],
                ),
            )

        title = (
            "ГИС-карта открыта во встроенном окне WebKitGTK"
            if is_ru
            else "ГІС-карта адкрыта ва ўбудаваным акне WebKitGTK"
        )
        desc = (
            "Закройте окно карты или нажмите «Назад», чтобы вернуться к справочнику."
            if is_ru
            else "Закрыйце акно карты або націсніце «Назад», каб вярнуцца да даведніка."
        )
        btn_show = "Показать окно карты" if is_ru else "Паказаць акно карты"
        btn_browser = "Открыть в браузере" if is_ru else "Адкрыць у браўзеры"
        return ft.Container(
            expand=True,
            alignment=ft.Alignment.CENTER,
            padding=24,
            bgcolor=tokens["bg_canvas"],
            content=ft.Column(
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=12,
                controls=[
                    ft.Icon(ft.Icons.MAP, size=48, color=tokens["primary"]),
                    ft.Text(
                        title,
                        size=16,
                        font_family=Fonts.SERIF,
                        weight=ft.FontWeight.W_600,
                        color=tokens["text_primary"],
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(
                        desc,
                        size=13,
                        color=tokens["text_secondary"],
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Row(
                        tight=True,
                        wrap=True,
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=10,
                        controls=[
                            ft.FilledButton(
                                content=ft.Text(btn_show, font_family=Fonts.SANS_500),
                                icon=ft.Icons.OPEN_IN_NEW,
                                style=ft.ButtonStyle(
                                    bgcolor=tokens["primary"],
                                    color=tokens["on_primary"],
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                ),
                                on_click=lambda e: desktop_map_host.show(self.url),
                            ),
                            ft.OutlinedButton(
                                content=ft.Text(btn_browser, font_family=Fonts.SANS_500),
                                icon=ft.Icons.OPEN_IN_BROWSER,
                                style=ft.ButtonStyle(
                                    color=tokens["primary"],
                                    side=ft.BorderSide(1, tokens["border_subtle"]),
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                ),
                                on_click=lambda e: open_target(self.url, self._get_page()),
                            ),
                        ],
                    ),
                ],
            ),
        )

    def _build_desktop_body(self, lang: str, tokens: dict) -> ft.Control:
        if sys.platform.startswith("linux"):
            return self._build_linux_body(lang, tokens)
        if not desktop_map_host.is_available():
            msg = (
                "Встроенный компонент WebView2 недоступен в этом окружении. "
                "Установите Microsoft Edge WebView2 Runtime."
                if lang == "ru"
                else "Убудаваны кампанент WebView2 недаступны ў гэтым асяроддзі. "
                "Усталюйце Microsoft Edge WebView2 Runtime."
            )
            return ft.Container(
                expand=True,
                alignment=ft.Alignment.CENTER,
                padding=24,
                bgcolor=tokens["bg_canvas"],
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                    controls=[
                        ft.Icon(ft.Icons.MAP_OUTLINED, size=48, color=tokens["primary"]),
                        ft.Text(
                            msg,
                            size=14,
                            color=tokens["text_secondary"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                ),
            )

        loading_text = (
            "Загрузка интерактивной ГИС-карты..."
            if lang == "ru"
            else "Загрузка інтэрактыўнай ГІС-карты..."
        )
        return ft.Container(
            expand=True,
            alignment=ft.Alignment.CENTER,
            bgcolor=tokens["bg_canvas"],
            content=ft.Column(
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=12,
                controls=[
                    ft.ProgressRing(width=28, height=28, stroke_width=3, color=tokens["primary"]),
                    ft.Text(
                        loading_text,
                        size=13,
                        color=tokens["text_secondary"],
                        font_family=Fonts.SANS_500,
                    ),
                ],
            ),
        )

    def _build_ui(self) -> None:
        lang = self.get_language()
        tokens = self._tokens()
        self.bgcolor = tokens["bg_canvas"]

        title_text = "ГИС-карта Беларуси" if lang == "ru" else "ГІС-карта Беларусі"
        back_text = "Назад"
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
                        content=ft.Text(back_text, size=13),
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
        if self.use_desktop_host:
            body_control = self._build_desktop_body(lang, tokens)
        else:
            try:
                import flet_webview as fwv

                body_control = fwv.WebView(url=self.url, expand=True)
            except ImportError:
                fallback_msg = (
                    "Встроенный просмотр карты недоступен в этом окружении."
                    if lang == "ru"
                    else "Убудаваны прагляд карты недаступны ў гэтым асяроддзі."
                )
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
                        ],
                    ),
                )

        self.content = ft.Column(
            spacing=0,
            expand=True,
            controls=[top_bar, body_control],
        )

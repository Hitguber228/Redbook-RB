import asyncio
import base64
import io
import os
import time
from datetime import datetime
import flet as ft
from typing import Callable, Optional, Dict, Any
from PIL import Image
from ...domain_constants import canonicalize_region
from ...services.ai_service import ai_service
from ...utils import get_temp_uploads_dir, cleanup_temp_uploads, is_native_desktop
from ..base_view import BaseViewMixin
from ..theme import (
    Fonts,
    Radius,
    get_card_border,
    get_category_color,
    get_category_style,
)

class AIScannerView(BaseViewMixin, ft.Container):
    def __init__(
        self,
        on_select_species: Callable[[str], None],
        get_language: Callable[[], str],
        file_picker: Optional[ft.FilePicker] = None,
        is_dark_mode: Optional[Callable[[], bool]] = None,
        initial_width: Optional[float] = None,
    ):
        super().__init__()
        self._init_scroll_tracker()
        self.expand = True
        self.on_select_species = on_select_species
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self._viewport_width = float(initial_width) if initial_width else None
        self.scanner_result: Optional[dict] = None
        self.is_track_mode = False
        self.is_analyzing: bool = False
        self._analysis_seq: int = 0
        self.analyzed_image: Optional[str] = None
        self._preview_for_path: Optional[str] = None
        self.analyzed_image_data_uri: Optional[str] = None
        self.selected_taxon: str = "all"
        self.selected_region: str = "all"
        self.use_season_filter: bool = True
        self.current_hint: str = ""
        self.refine_field: Optional[ft.TextField] = None
        self.status_banner: Optional[tuple[str, str]] = None

        self.file_picker = file_picker if file_picker is not None else ft.FilePicker()

        self._build_ui()

    def _pick_photo_async(self, dialog_title: str) -> None:
        page = self._get_page()
        if not self.file_picker or not page:
            return

        async def _pick():
            try:
                files = await self.file_picker.pick_files(
                    dialog_title=dialog_title,
                    file_type=ft.FilePickerFileType.IMAGE,
                    allow_multiple=False,
                    with_data=True,
                )
                if files and len(files) > 0:
                    self._handle_file_item(files[0])
            except Exception as err:
                lang = self.get_language()
                self.status_banner = (
                    "error",
                    f"Не удалось открыть файл: {err}" if lang == "ru" else f"Не ўдалося адкрыць файл: {err}",
                )
                self._build_ui()
                self._safe_update()

        page.run_task(_pick)

    def _open_camera_capture(self, e=None):
        """Выбор или съёмка фото на смартфоне / ПК через системный медиапикер."""
        lang = self.get_language()
        title = (
            "Выберите снимок или сделайте фото"
            if lang == "ru"
            else "Выберыце здымак або зрабіце фота"
        )
        self._pick_photo_async(title)

    def _open_file_dialog(self, e=None):
        """Кроссплатформенный выбор изображения без блокирующего tkinter."""
        lang = self.get_language()
        title = (
            "Выберите фото животного или растения"
            if lang == "ru"
            else "Выберыце фота жывёлы ці расліны"
        )
        self._pick_photo_async(title)

    def _handle_file_item(self, file_item):
        if not file_item:
            return
        lang = self.get_language()
        item_path = getattr(file_item, "path", None)
        if item_path and os.path.exists(item_path):
            try:
                with Image.open(item_path) as img:
                    img.verify()
                self.status_banner = None
                self._run_image_analysis(item_path)
                return
            except Exception:
                self.status_banner = (
                    "error",
                    "Формат файла не поддерживается или изображение повреждено (используйте JPG, PNG или WEBP)."
                    if lang == "ru"
                    else "Фармат файла не падтрымліваецца або выява пашкоджана (выкарыстоўвайце JPG, PNG ці WEBP).",
                )
                self._build_ui()
                self._safe_update()
                return

        raw_bytes = getattr(file_item, "bytes", None)
        if raw_bytes:
            try:
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    rgb = img.convert("RGB")
                    upload_dir = get_temp_uploads_dir()
                    save_path = os.path.join(upload_dir, f"capture_{int(time.time() * 1000)}.jpg")
                    rgb.save(save_path, format="JPEG", quality=90)
                cleanup_temp_uploads(max_files=25)
                self.status_banner = None
                self._run_image_analysis(save_path)
                return
            except Exception:
                pass

        self.status_banner = (
            "error",
            "Не удалось прочитать изображение. Выберите файл формата JPG, PNG или WEBP."
            if lang == "ru"
            else "Не ўдалося прачытаць выяву. Выберыце файл фармату JPG, PNG ці WEBP.",
        )
        self._build_ui()
        self._safe_update()

    def _on_file_picked(self, e):
        files = getattr(e, "files", None)
        if files and len(files) > 0:
            self._handle_file_item(files[0])

    def _paste_from_clipboard(self, e=None):
        """Вставка фото из буфера обмена (только на локальном десктопе; не читает буфер сервера в --web)."""
        lang = self.get_language()
        if not is_native_desktop(self.page):
            self.status_banner = (
                "warning",
                "В веб-режиме и на мобильных устройствах используйте кнопку «Выбрать файл / Галерея»."
                if lang == "ru"
                else "У вэб-рэжыме і на мабільных прыладах выкарыстоўвайце кнопку «Выбраць файл / Галерэя»."
            )
            self._build_ui()
            self._safe_update()
            return

        try:
            from PIL import ImageGrab, Image
            content = ImageGrab.grabclipboard()

            # 1. Если в буфере растровое изображение
            if isinstance(content, Image.Image):
                upload_dir = get_temp_uploads_dir()
                temp_filename = f"clipboard_{int(time.time() * 1000)}.jpg"
                save_path = os.path.join(upload_dir, temp_filename)

                img_rgb = content.convert("RGB") if content.mode in ("RGBA", "P", "LA") else content
                img_rgb.save(save_path, "JPEG", quality=90)
                cleanup_temp_uploads(max_files=25)

                self.status_banner = ("success", "Изображение успешно вставлено из буфера обмена!")
                self._run_image_analysis(save_path)
                return

            # 2. Если в буфере файл (Ctrl+C в проводнике)
            elif isinstance(content, list) and len(content) > 0:
                candidate = content[0]
                if isinstance(candidate, str) and os.path.exists(candidate):
                    ext = os.path.splitext(candidate)[1].lower()
                    if ext in [".jpg", ".jpeg", ".png", ".webp", ".bmp"]:
                        self.status_banner = ("success", f"Файл вставлен из буфера: {os.path.basename(candidate)}")
                        self._run_image_analysis(candidate)
                        return

            import sys as _sys

            if _sys.platform == "darwin":
                hotkey = "Cmd+Ctrl+Shift+4"
            elif _sys.platform.startswith("linux"):
                hotkey = "PrintScreen"
            else:
                hotkey = "Win+Shift+S"
            self.status_banner = (
                "warning",
                f"В буфере обмена нет картинки. Скопируйте фото (или {hotkey}) и нажмите снова."
                if lang == "ru"
                else f"У буферы абмену няма выявы. Скапіруйце фота (або {hotkey}) і націсніце зноў.",
            )
            self._build_ui()
            self._safe_update()
        except NotImplementedError:
            self.status_banner = (
                "warning",
                "Вставка из буфера обмена не поддерживается в этом окружении. Используйте кнопку «Выбрать файл / Галерея»."
                if lang == "ru"
                else "Устаўка з буфера абмену не падтрымліваецца ў гэтым асяроддзі. Выкарыстоўвайце кнопку «Выбраць файл / Галерэя».",
            )
            self._build_ui()
            self._safe_update()
        except Exception as ex:
            err_msg = str(ex)
            low_err = err_msg.lower()
            if "xclip" in low_err or "wl-paste" in low_err or "no clipboard" in low_err:
                hint = (
                    "Для вставки фото из буфера на Linux установите xclip или wl-clipboard, либо выберите файл вручную."
                    if lang == "ru"
                    else "Для ўстаўкі фота з буфера на Linux усталюйце xclip або wl-clipboard, альбо выберыце файл уручную."
                )
                self.status_banner = ("warning", hint)
            else:
                self.status_banner = ("error", f"Ошибка буфера обмена: {err_msg}")
            self._build_ui()
            self._safe_update()

    def _clear_analysis(self, e=None):
        self.analyzed_image = None
        self.analyzed_image_data_uri = None
        self.scanner_result = None
        self.status_banner = None
        self.selected_taxon = "all"
        self.current_hint = ""
        if hasattr(self, "input_field") and self.input_field:
            self.input_field.value = ""
        if hasattr(self, "refine_field") and self.refine_field:
            self.refine_field.value = ""
        self._build_ui()
        self._safe_update()

    def _on_taxon_chip_click(self, taxon_key: str):
        self.selected_taxon = taxon_key
        if self.analyzed_image:
            self._run_image_analysis(self.analyzed_image, hint=self.current_hint or None, taxon_filter=self.selected_taxon)
        else:
            self._build_ui()
            self._safe_update()

    def _on_region_change(self, e):
        self.selected_region = e.control.value or "all"
        if self.analyzed_image:
            self._run_image_analysis(self.analyzed_image, hint=self.current_hint or None, taxon_filter=self.selected_taxon)
        elif self.current_hint:
            self._run_text_analysis(self.current_hint, self.is_track_mode)
        else:
            self._build_ui()
            self._safe_update()

    def _toggle_season_filter(self, e):
        self.use_season_filter = not self.use_season_filter
        if self.analyzed_image:
            self._run_image_analysis(self.analyzed_image, hint=self.current_hint or None, taxon_filter=self.selected_taxon)
        elif self.current_hint:
            self._run_text_analysis(self.current_hint, self.is_track_mode)
        else:
            self._build_ui()
            self._safe_update()

    def _on_refine_submit(self):
        val = self.refine_field.value.strip() if self.refine_field and self.refine_field.value else ""
        self.current_hint = val
        if self.analyzed_image:
            self._run_image_analysis(self.analyzed_image, hint=self.current_hint or None, taxon_filter=self.selected_taxon)

    def _build_ui(self):
        lang = self.get_language()
        tokens = self._tokens()
        self.bgcolor = tokens["bg_canvas"]
        h_pad = self._page_h_padding(20)

        self.content = ft.Column(
            expand=True,
            spacing=0,
            controls=[
                ft.Container(
                    expand=True,
                    padding=ft.Padding.only(left=h_pad, right=h_pad, top=12 if self._is_mobile() else 16, bottom=16),
                    content=self._build_scanner_tab(lang),
                )
            ],
        )

    def _build_scanner_tab(self, lang: str) -> ft.Control:
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.input_field = ft.TextField(
            hint_text="Опишите признаки или следы..." if lang == "ru" else "Апішыце прыкметы ці сляды...",
            hint_style=ft.TextStyle(font_family=Fonts.SANS_400, size=14, color=tokens["text_secondary"]),
            text_style=ft.TextStyle(font_family=Fonts.SANS_500, size=14, color=tokens["text_primary"]),
            prefix_icon=ft.Icons.SEARCH,
            height=44,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            filled=True,
            fill_color=tokens["surface_elevated"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            border_width=1,
            border_radius=Radius.INPUT,
            expand=True,
            on_submit=lambda e: self._run_text_analysis(self.input_field.value, False),
        )

        # Статусный баннер (уведомление об успешной вставке или ошибке)
        banner_control = None
        if self.status_banner:
            b_type, b_text = self.status_banner
            if b_type == "success":
                b_bg = tokens["primary_container"]
                b_border = tokens["primary"]
                b_color = tokens["text_primary"]
                b_icon_color = tokens["primary"]
                b_icon = ft.Icons.CHECK_CIRCLE
            elif b_type == "warning":
                b_bg = tokens["warn_bg"]
                b_border = tokens["warn_border"]
                b_color = tokens["warn_text"]
                b_icon_color = tokens["warn_border"]
                b_icon = ft.Icons.INFO_OUTLINE
            else:
                b_bg = ft.Colors.with_opacity(0.14, tokens["accent_crimson"])
                b_border = tokens["accent_crimson"]
                b_color = tokens["text_primary"]
                b_icon_color = tokens["accent_crimson"]
                b_icon = ft.Icons.ERROR_OUTLINE

            banner_control = ft.Container(
                padding=12,
                border_radius=Radius.INPUT,
                bgcolor=b_bg,
                border=ft.Border.all(1, b_border),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Row(
                            spacing=8,
                            expand=True,
                            controls=[
                                ft.Icon(b_icon, color=b_icon_color, size=18),
                                ft.Text(b_text, color=b_color, size=12, weight=ft.FontWeight.W_500, expand=True),
                            ],
                        ),
                        ft.IconButton(
                            icon=ft.Icons.CLOSE,
                            icon_size=16,
                            icon_color=b_color,
                            on_click=lambda e: self._dismiss_banner(),
                        ),
                    ],
                ),
            )

        # Чистый и современный Hero-блок загрузки фотографий
        if self.analyzed_image_data_uri:
            # СОСТОЯНИЕ А: ФОТОГРАФИЯ ЗАГРУЖЕНА - отображаем превью прямо в этом блоке с кнопками управления
            taxon_options = [
                ("all", "Все виды" if lang == "ru" else "Усе віды"),
                ("mammals", "Звери" if lang == "ru" else "Звяры"),
                ("birds", "Птицы" if lang == "ru" else "Птушкі"),
                ("insects", "Насекомые" if lang == "ru" else "Насякомыя"),
                ("plants", "Растения" if lang == "ru" else "Расліны"),
                ("fungi", "Грибы" if lang == "ru" else "Грыбы"),
            ]

            taxon_chips = []
            for t_key, t_label in taxon_options:
                is_selected = (self.selected_taxon == t_key)
                taxon_chips.append(
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                        border_radius=Radius.CHIP,
                        bgcolor=tokens["primary"] if is_selected else tokens["surface_elevated"],
                        border=ft.Border.all(1, tokens["primary"] if is_selected else tokens["border_subtle"]),
                        content=ft.Text(
                            t_label,
                            size=12,
                            weight=ft.FontWeight.W_600 if is_selected else ft.FontWeight.NORMAL,
                            color=tokens["on_primary"] if is_selected else tokens["text_primary"],
                        ),
                        on_click=lambda e, k=t_key: self._on_taxon_chip_click(k),
                        ink=True,
                    )
                )

            self.refine_field = ft.TextField(
                hint_text="Уточнить признаки (напр. 'соня', 'черная маска', 'в дупле')..." if lang == "ru" else "Удакладніць прыкметы (напр. 'соня', 'чорная маска')...",
                value=self.current_hint or "",
                prefix_icon=ft.Icons.AUTO_AWESOME,
                dense=True,
                filled=True,
                fill_color=tokens["input_fill"],
                border_color=tokens["input_border"],
                focused_border_color=tokens["primary"],
                border_radius=Radius.INPUT,
                expand=True,
                on_submit=lambda e: self._on_refine_submit(),
            )

            upload_card = ft.Container(
                padding=20,
                border_radius=Radius.CARD,
                border=get_card_border(is_dark),
                bgcolor=tokens["surface_card"],
                content=ft.Column(
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=14,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            wrap=True,
                            spacing=8,
                            controls=[
                                ft.Row(
                                    spacing=8,
                                    controls=[
                                        ft.Icon(ft.Icons.CHECK_CIRCLE, color=tokens["conf_high"], size=20),
                                        ft.Text(
                                            "Фотография загружена для анализа" if lang == "ru" else "Фотаздымак загружаны для аналізу",
                                            weight=ft.FontWeight.W_600,
                                            size=14,
                                            color=tokens["text_primary"],
                                        ),
                                    ],
                                ),
                                ft.Container(
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                                    border_radius=Radius.CHIP,
                                    bgcolor=tokens["primary_container"],
                                    content=ft.Text(
                                        "Готово к поиску" if lang == "ru" else "Гатова да пошуку",
                                        size=11,
                                        color=tokens["primary"],
                                        weight=ft.FontWeight.W_600,
                                    ),
                                ),
                            ],
                        ),
                        ft.Container(
                            border_radius=Radius.CARD,
                            clip_behavior=ft.ClipBehavior.HARD_EDGE,
                            border=ft.Border.all(1, tokens["border_subtle"]),
                            bgcolor=tokens["surface_elevated"],
                            alignment=ft.Alignment.CENTER,
                            content=ft.Image(
                                src=self.analyzed_image_data_uri,
                                height=190 if self._is_mobile() else 220,
                                fit="contain",
                                cache_width=640,
                            ),
                        ),
                        ft.Row(
                            wrap=True,
                            alignment=ft.MainAxisAlignment.CENTER,
                            spacing=10,
                            run_spacing=8,
                            controls=[
                                ft.FilledButton(
                                    content=ft.Text("Заменить фото" if lang == "ru" else "Замяніць фота", weight=ft.FontWeight.W_600),
                                    icon=ft.Icons.PHOTO_LIBRARY,
                                    style=ft.ButtonStyle(
                                        bgcolor=tokens["primary"],
                                        color=tokens["on_primary"],
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._open_file_dialog,
                                ),
                                *(
                                    [
                                        ft.OutlinedButton(
                                            content=ft.Text("Вставить другое (Ctrl+V)" if lang == "ru" else "Уставіць іншае (Ctrl+V)"),
                                            icon=ft.Icons.CONTENT_PASTE,
                                            style=ft.ButtonStyle(
                                                color=tokens["primary"],
                                                side=ft.BorderSide(1, tokens["border_subtle"]),
                                                shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                            ),
                                            on_click=self._paste_from_clipboard,
                                        )
                                    ]
                                    if is_native_desktop(self._get_page())
                                    else []
                                ),
                                ft.OutlinedButton(
                                    content=ft.Text("Камера" if lang == "ru" else "Камера"),
                                    icon=ft.Icons.PHOTO_CAMERA,
                                    style=ft.ButtonStyle(
                                        color=tokens["primary"],
                                        side=ft.BorderSide(1, tokens["border_subtle"]),
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._open_camera_capture,
                                ),
                                ft.TextButton(
                                    content=ft.Text("Очистить" if lang == "ru" else "Ачысціць"),
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    style=ft.ButtonStyle(
                                        color=tokens["accent_crimson"],
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._clear_analysis,
                                ),
                            ],
                        ),
                        ft.Divider(height=1, color=tokens["border_subtle"]),
                        ft.Column(
                            spacing=8,
                            horizontal_alignment=ft.CrossAxisAlignment.START,
                            controls=[
                                ft.Text(
                                    "Уточнить категорию или признаки для максимальной точности:" if lang == "ru" else "Удакладніць катэгорыю ці прыкметы:",
                                    size=12,
                                    weight=ft.FontWeight.W_600,
                                    color=tokens["text_secondary"],
                                ),
                                ft.Row(wrap=True, spacing=6, run_spacing=6, controls=taxon_chips),
                                self._build_context_controls(lang, tokens),
                                ft.Row(
                                    spacing=8,
                                    controls=[
                                        self.refine_field,
                                        ft.FilledButton(
                                            content=ft.Text("Уточнить" if lang == "ru" else "Удакладніць", weight=ft.FontWeight.W_600),
                                            icon=ft.Icons.SEARCH,
                                            style=ft.ButtonStyle(
                                                bgcolor=tokens["primary"],
                                                color=tokens["on_primary"],
                                                shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                            ),
                                            on_click=lambda e: self._on_refine_submit(),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    ],
                ),
            )
        else:
            # СОСТОЯНИЕ Б: ПЕРВИЧНАЯ ЗАГРУЗКА (v2: круг primary_container + hover-подсветка)
            tokens = self._tokens()
            is_dark = tokens["is_dark"]
            show_paste = is_native_desktop(self._get_page())
            upload_box = ft.Container(
                padding=self._card_padding(24),
                border_radius=Radius.CARD,
                border=ft.Border.all(1.5, tokens["border_subtle"]),
                bgcolor=tokens["surface_card"],
                animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
                content=ft.Column(
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=14,
                    controls=[
                        ft.Container(
                            width=64,
                            height=64,
                            border_radius=32,
                            bgcolor=tokens["primary_container"],
                            alignment=ft.Alignment.CENTER,
                            content=ft.Icon(ft.Icons.ADD_A_PHOTO_ROUNDED, size=32, color=tokens["primary"]),
                        ),
                        ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=4,
                            controls=[
                                ft.Text(
                                    "Определить по фото" if lang == "ru" else "Вызначыць па фота",
                                    font_family=Fonts.SERIF,
                                    size=18,
                                    weight=ft.FontWeight.W_600,
                                    color=tokens["text_primary"],
                                    text_align=ft.TextAlign.CENTER,
                                ),
                                ft.Text(
                                    (
                                        ("Галерея, камера или Ctrl+V" if lang == "ru" else "Галерэя, камера ці Ctrl+V")
                                        if show_paste
                                        else ("Галерея или камера устройства" if lang == "ru" else "Галерэя або камера прылады")
                                    ),
                                    font_family=Fonts.SANS_400,
                                    size=13,
                                    color=tokens["text_secondary"],
                                    text_align=ft.TextAlign.CENTER,
                                ),
                            ],
                        ),
                        ft.Row(
                            wrap=True,
                            alignment=ft.MainAxisAlignment.CENTER,
                            spacing=10,
                            run_spacing=10,
                            controls=[
                                ft.FilledButton(
                                    content=ft.Text("Выбрать фото" if lang == "ru" else "Выбраць фота", font_family=Fonts.SANS_500, size=13),
                                    icon=ft.Icons.PHOTO_LIBRARY,
                                    style=ft.ButtonStyle(
                                        bgcolor=tokens["primary"],
                                        color=tokens["on_primary"],
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._open_file_dialog,
                                ),
                                ft.OutlinedButton(
                                    content=ft.Text("Камера" if lang == "ru" else "Камера", font_family=Fonts.SANS_500, size=13),
                                    icon=ft.Icons.PHOTO_CAMERA,
                                    style=ft.ButtonStyle(
                                        color=tokens["primary"],
                                        side=ft.BorderSide(1, tokens["border_subtle"]),
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._open_camera_capture,
                                ),
                                *(
                                    [
                                        ft.TextButton(
                                            content=ft.Text("Вставить" if lang == "ru" else "Уставіць", font_family=Fonts.SANS_500, size=13),
                                            icon=ft.Icons.CONTENT_PASTE,
                                            tooltip="Вставить из буфера (Ctrl+V)" if lang == "ru" else "Уставіць з буфера (Ctrl+V)",
                                            style=ft.ButtonStyle(
                                                color=tokens["primary"],
                                                shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                            ),
                                            on_click=self._paste_from_clipboard,
                                        )
                                    ]
                                    if show_paste
                                    else []
                                ),
                            ],
                        ),
                    ],
                ),
            )

            def _on_upload_hover(e: ft.HoverEvent):
                hovered = (e.data == "true")
                upload_box.border = ft.Border.all(1.5, tokens["primary"] if hovered else tokens["border_subtle"])
                upload_box.bgcolor = ft.Colors.with_opacity(0.06, tokens["primary"]) if hovered else tokens["surface_card"]
                try:
                    upload_box.update()
                except RuntimeError:
                    pass

            upload_box.on_hover = _on_upload_hover
            upload_card = upload_box

        result_container = ft.Container()
        if self.is_analyzing:
            result_container = ft.Container(
                padding=self._card_padding(20),
                border_radius=Radius.CARD,
                bgcolor=tokens["surface_card"],
                border=get_card_border(is_dark),
                content=ft.Row(
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.ProgressRing(width=22, height=22, stroke_width=2.5, color=tokens["primary"]),
                        ft.Text(
                            "Нейросеть анализирует изображение..." if lang == "ru" else "Нейрасетка аналізуе выяву...",
                            font_family=Fonts.SANS_500,
                            size=14,
                            color=tokens["text_primary"],
                            expand=True,
                        ),
                    ],
                ),
            )
        elif self.scanner_result:
            res = self.scanner_result
            cat_code = res.get("category", "IV")
            cat_color = get_category_color(cat_code, is_dark)
            cat_fg = get_category_style(cat_code, is_dark)["on_solid"]
            conf = res.get("confidence", 0.0)
            conf_percent = int(conf * 100) if conf <= 1.0 else int(conf)
            is_uncertain = res.get("is_uncertain", False)
            is_ood = res.get("is_ood", False)
            is_common = res.get("is_common", False)
            top_candidates = res.get("top_candidates", [])

            def _conf_color(pct: int) -> str:
                if pct >= 80:
                    return tokens["conf_high"]
                if pct >= 50:
                    return tokens["conf_mid"]
                return tokens["conf_low"]

            # Функция создания интерактивной карточки вида-кандидата
            def _create_candidate_card(cand: dict, is_primary_choice: bool = False):
                c_conf = cand.get("confidence", 0.0)
                c_pct = int(c_conf * 100) if c_conf <= 1.0 else int(c_conf)
                c_cat_col = get_category_color(cand.get("category", "IV"), is_dark)
                name_disp = cand.get("name_be" if lang == "be" else "name_ru", cand.get("id"))
                img_src = cand.get("image_url", "")
                bar_col = _conf_color(c_pct)

                return ft.Container(
                    padding=12,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_elevated"] if is_primary_choice else tokens["surface_card"],
                    border=ft.Border.all(1.5, tokens["primary"]) if is_primary_choice else get_card_border(is_dark),
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                spacing=12,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                controls=[
                                    ft.Container(
                                        width=68,
                                        height=68,
                                        border_radius=Radius.INPUT,
                                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                        content=ft.Image(
                                            src=img_src,
                                            fit="cover",
                                            cache_width=200,
                                            error_content=ft.Container(
                                                bgcolor=tokens["surface_elevated"],
                                                alignment=ft.Alignment.CENTER,
                                                content=ft.Icon(ft.Icons.ECO, color=tokens["primary"], size=26),
                                            ),
                                        ),
                                    ),
                                    ft.Column(
                                        expand=True,
                                        spacing=4,
                                        controls=[
                                            ft.Row(
                                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                                vertical_alignment=ft.CrossAxisAlignment.START,
                                                spacing=6,
                                                controls=[
                                                    ft.Text(
                                                        name_disp,
                                                        size=14,
                                                        weight=ft.FontWeight.W_600,
                                                        color=tokens["text_primary"],
                                                        expand=True,
                                                    ),
                                                    ft.Container(
                                                        padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                                                        border_radius=Radius.CHIP,
                                                        bgcolor=c_cat_col,
                                                        content=ft.Text(
                                                            f"Кат. {cand.get('category', 'IV')}",
                                                            size=10,
                                                            color=cat_fg,
                                                            weight=ft.FontWeight.BOLD,
                                                        ),
                                                    ),
                                                ],
                                            ),
                                            ft.Text(cand.get("name_lat", ""), italic=True, size=11, color=tokens["text_secondary"]),
                                            ft.Row(
                                                spacing=8,
                                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                                controls=[
                                                    ft.ProgressBar(
                                                        value=c_conf if c_conf <= 1.0 else c_conf / 100,
                                                        color=bar_col,
                                                        bgcolor=tokens["border_subtle"],
                                                        expand=True,
                                                        height=6,
                                                        border_radius=3,
                                                    ),
                                                    ft.Text(
                                                        f"Сходство {c_pct}%" if lang == "ru" else f"Супадзенне {c_pct}%",
                                                        size=11,
                                                        weight=ft.FontWeight.W_600,
                                                        color=bar_col,
                                                    ),
                                                ],
                                            ),
                                            ft.Text(
                                                f"Биотоп: {cand.get('habitat', '')}" if lang == "ru" else f"Біятоп: {cand.get('habitat', '')}",
                                                size=11,
                                                color=tokens["text_secondary"],
                                                max_lines=2,
                                                overflow=ft.TextOverflow.ELLIPSIS,
                                            ) if cand.get("habitat") else ft.Container(),
                                        ],
                                    ),
                                ],
                            ),
                            ft.Row(
                                alignment=ft.MainAxisAlignment.END,
                                controls=[
                                    ft.FilledButton(
                                        content=ft.Text("Открыть паспорт" if lang == "ru" else "Адкрыць пашпарт", weight=ft.FontWeight.W_600, size=12),
                                        icon=ft.Icons.ARROW_FORWARD,
                                        style=ft.ButtonStyle(
                                            bgcolor=tokens["primary"] if is_primary_choice else tokens["surface_card"],
                                            color=tokens["on_primary"] if is_primary_choice else tokens["primary"],
                                            side=None if is_primary_choice else ft.BorderSide(1, tokens["border_subtle"]),
                                            shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                            padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                                        ),
                                        on_click=lambda e, sid=cand["id"]: self.on_select_species(sid),
                                    ),
                                ],
                            ),
                        ],
                    ),
                )

            if is_uncertain or is_ood or is_common:
                # ВАРИАНТ А: ОБЫЧНЫЙ ВИД / OOD / НЕУВЕРЕННОСТЬ
                cand_cards = [
                    _create_candidate_card(c, is_primary_choice=(idx == 0))
                    for idx, c in enumerate(top_candidates[:4])
                ]
                header_title = res.get("status_title") or (
                    "Нейросеть не уверена: найдено несколько вариантов"
                    if lang == "ru"
                    else "Нейрасетка не ўпэўненая: знойдзена некалькі варыянтаў"
                )
                if is_common:
                    badge_label = "Обычный вид (не КК РБ)" if lang == "ru" else "Звычайны від (не ЧК РБ)"
                elif is_ood:
                    badge_label = "Вне базы / Низкое сходство" if lang == "ru" else "Па-за базай / Нізкае падабенства"
                else:
                    badge_label = "Требуется уточнение" if lang == "ru" else "Патрабуецца ўдакладненне"

                callout_bg = tokens["primary_container"] if is_common else tokens["warn_bg"]
                callout_border = tokens["accent_slate"] if is_common else tokens["warn_border"]
                callout_fg = tokens["text_primary"] if is_common else tokens["warn_text"]
                callout_icon = ft.Icons.INFO_OUTLINE if is_common else ft.Icons.HELP_OUTLINE

                warn_desc = res.get("distinguishing_features") or (
                    "Признаки снимка или описания частично совпадают сразу с несколькими видами Красной книги Беларуси. Выберите подходящий вид для просмотра паспорта:"
                    if lang == "ru"
                    else "Прыкметы здымка ці апісання падыходзяць да некалькіх відаў Чырвонай кнігі. Абярыце адпаведны пашпарт:"
                )

                warn_callout = ft.Container(
                    padding=ft.Padding.symmetric(horizontal=14, vertical=12),
                    border_radius=Radius.INPUT,
                    bgcolor=callout_bg,
                    border=ft.Border.only(left=ft.BorderSide(4, callout_border)),
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                controls=[
                                    ft.Icon(callout_icon, color=callout_fg, size=20),
                                    ft.Text(
                                        header_title,
                                        weight=ft.FontWeight.W_600,
                                        size=14,
                                        color=callout_fg,
                                        expand=True,
                                    ),
                                ],
                            ),
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=10, vertical=3),
                                border_radius=Radius.CHIP,
                                bgcolor=ft.Colors.with_opacity(0.18, callout_border),
                                content=ft.Text(
                                    badge_label,
                                    color=callout_fg,
                                    size=11,
                                    weight=ft.FontWeight.W_600,
                                ),
                            ),
                            ft.Text(warn_desc, size=12, color=callout_fg),
                        ],
                    ),
                )

                result_container = ft.Container(
                    padding=20,
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=get_card_border(is_dark),
                    content=ft.Column(
                        spacing=14,
                        controls=[
                            warn_callout,
                            *(
                                [ft.Column(spacing=8, controls=cand_cards)]
                                if cand_cards
                                else [
                                    ft.Text(
                                        res.get("warning", ""),
                                        size=12,
                                        color=tokens["text_secondary"],
                                    )
                                ]
                            ),
                        ],
                    ),
                )
            else:
                # ВАРИАНТ Б: ВЫСОКАЯ УВЕРЕННОСТЬ — ГЛАВНЫЙ ВИД + ДРУГИЕ ВАРИАНТЫ ДЛЯ СРАВНЕНИЯ
                other_candidates = [
                    _create_candidate_card(c, is_primary_choice=False)
                    for c in top_candidates[1:4]
                ]
                main_name = res.get("name_be" if lang == "be" else "name_ru", "")

                result_container = ft.Container(
                    padding=self._card_padding(20),
                    border_radius=Radius.CARD,
                    bgcolor=tokens["surface_card"],
                    border=get_card_border(is_dark),
                    content=ft.Column(
                        spacing=12,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                spacing=8,
                                controls=[
                                    ft.Row(
                                        spacing=8,
                                        expand=True,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=[
                                            ft.Icon(ft.Icons.CHECK_CIRCLE, color=tokens["conf_high"], size=22),
                                            ft.Text(
                                                "Вид определен с высокой уверенностью" if lang == "ru" else "Від вызначаны з высокай дакладнасцю",
                                                weight=ft.FontWeight.W_600,
                                                size=15,
                                                color=tokens["text_primary"],
                                                expand=True,
                                            ),
                                        ],
                                    ),
                                    ft.Container(
                                        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                                        border_radius=Radius.CHIP,
                                        bgcolor=cat_color,
                                        content=ft.Text(
                                            f"Категория {res.get('category', 'IV')}" if lang == "ru" else f"Катэгорыя {res.get('category', 'IV')}",
                                            color=cat_fg,
                                            size=11,
                                            weight=ft.FontWeight.BOLD,
                                        ),
                                    ),
                                ],
                            ),
                            ft.Column(
                                spacing=6,
                                controls=[
                                    ft.Text(
                                        f"{main_name} ({res.get('name_lat', '')})",
                                        font_family=Fonts.SERIF,
                                        size=18,
                                        weight=ft.FontWeight.W_600,
                                        color=tokens["text_primary"],
                                    ),
                                    ft.ProgressBar(
                                        value=conf if conf <= 1.0 else conf / 100,
                                        color=_conf_color(conf_percent),
                                        bgcolor=tokens["border_subtle"],
                                        height=6,
                                        border_radius=3,
                                    ),
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        wrap=True,
                                        spacing=8,
                                        controls=[
                                            ft.Text(
                                                f"Вероятность {conf_percent}%. Проверьте по паспорту вида" if lang == "ru" else f"Імавернасць {conf_percent}%. Праверце па пашпарце віду",
                                                size=12,
                                                color=tokens["text_secondary"],
                                            ),
                                            ft.Text(
                                                "Автономный ИИ" if lang == "ru" else "Аўтаномны ШІ",
                                                size=11,
                                                color=tokens["primary"],
                                                weight=ft.FontWeight.W_600,
                                            ),
                                        ],
                                    ),
                                    ft.Container(
                                        padding=10,
                                        border_radius=Radius.INPUT,
                                        bgcolor=ft.Colors.with_opacity(0.12, tokens["accent_crimson"]),
                                        border=ft.Border.only(left=ft.BorderSide(4, tokens["accent_crimson"])),
                                        content=ft.Text(
                                            res.get("warning", ""),
                                            size=11,
                                            weight=ft.FontWeight.W_600,
                                            color=tokens["text_primary"],
                                        ),
                                    ),
                                ],
                            ),
                            ft.Text(f"• {res.get('distinguishing_features', '')}", size=12, color=tokens["text_primary"]),
                            ft.Text(
                                f"• {'Характерный биотоп' if lang == 'ru' else 'Характэрны біятоп'}: {res.get('habitat', '')}",
                                size=12,
                                color=tokens["text_secondary"],
                            ),
                            ft.Row(
                                alignment=ft.MainAxisAlignment.END,
                                controls=[
                                ft.FilledButton(
                                    content=ft.Text(
                                        "Открыть паспорт" if lang == "ru" else "Адкрыць пашпарт",
                                        font_family=Fonts.SANS_500,
                                        size=13,
                                    ),
                                    icon=ft.Icons.ARROW_FORWARD,
                                    style=ft.ButtonStyle(
                                        bgcolor=tokens["primary"],
                                        color=tokens["on_primary"],
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=lambda e: self.on_select_species(res.get("species_id", "")),
                                )
                            ],
                        ),
                        *([
                            ft.Divider(height=1, color=tokens["border_subtle"]),
                            ft.Text(
                                "Похожие варианты" if lang == "ru" else "Падобныя варыянты",
                                font_family=Fonts.SANS_600,
                                size=13,
                                color=tokens["text_primary"],
                            ),
                            ft.Column(spacing=6, controls=other_candidates),
                        ] if other_candidates else []),
                        ],
                    ),
                )

        # Карточка поиска по описанию или следам
        text_search_card = ft.Container(
            padding=16,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        spacing=10,
                        controls=[
                            self.input_field,
                            ft.FilledButton(
                                content=ft.Text("Найти" if lang == "ru" else "Знайсці", font_family=Fonts.SANS_500, size=13),
                                icon=ft.Icons.AUTO_AWESOME,
                                style=ft.ButtonStyle(
                                    bgcolor=tokens["primary"],
                                    color=tokens["on_primary"],
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                                ),
                                on_click=lambda e: self._run_text_analysis(self.input_field.value, False),
                            ),
                        ],
                    ),
                    self._build_context_controls(lang, tokens),
                ],
            ),
        )

        return self._bind_scroll_view(ft.ListView(
            expand=True,
            spacing=14,
            padding=ft.Padding.only(bottom=24),
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                    spacing=8,
                    controls=[
                        ft.Text(
                            "ИИ-определитель" if lang == "ru" else "ШІ-азначнік",
                            font_family=Fonts.SERIF,
                            size=22,
                            weight=ft.FontWeight.BOLD,
                            color=tokens["text_primary"],
                        ),
                        ft.Container(
                            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                            border_radius=Radius.CHIP,
                            bgcolor=tokens["primary_container"],
                            tooltip="ONNX Runtime • 100% офлайн" if lang == "ru" else "ONNX Runtime • 100% афлайн",
                            content=ft.Row(
                                tight=True,
                                spacing=5,
                                controls=[
                                    ft.Icon(ft.Icons.CHECK_CIRCLE, size=14, color=tokens["primary"]),
                                    ft.Text(
                                        "Офлайн" if lang == "ru" else "Афлайн",
                                        font_family=Fonts.SANS_500,
                                        size=12,
                                        color=tokens["primary"],
                                    ),
                                ],
                            ),
                        ),
                    ],
                ),
                *([banner_control] if banner_control else []),
                upload_card,
                *([text_search_card] if not self.analyzed_image_data_uri else []),
                result_container,
                ft.Container(height=24)
            ]
        ))

    def _build_context_controls(self, lang: str, tokens: Dict[str, Any]) -> ft.Control:
        """Компактный выбор области Беларуси и учёта текущего сезона для повышения точности."""
        is_ru = (lang == "ru")
        if self.selected_region != "all":
            self.selected_region = canonicalize_region(self.selected_region) or "all"
        regions = (
            [
                ("all", "Вся Беларусь"),
                ("Брестская", "Брестская обл."),
                ("Витебская", "Витебская обл."),
                ("Гомельская", "Гомельская обл."),
                ("Гродненская", "Гродненская обл."),
                ("Минская", "Минская обл."),
                ("Могилевская", "Могилёвская обл."),
            ]
            if is_ru
            else [
                ("all", "Уся Беларусь"),
                ("Брестская", "Брэсцкая вобл."),
                ("Витебская", "Віцебская вобл."),
                ("Гомельская", "Гомельская вобл."),
                ("Гродненская", "Гродзенская вобл."),
                ("Минская", "Мінская вобл."),
                ("Могилевская", "Магілёўская вобл."),
            ]
        )
        dd_width = 185 if self._is_compact() else 210
        region_dd = ft.Dropdown(
            value=self.selected_region,
            dense=True,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            border_radius=Radius.INPUT,
            width=dd_width,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            options=[ft.dropdown.Option(k, lbl) for k, lbl in regions],
            on_select=self._on_region_change,
        )
        season_chip = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            border_radius=Radius.CHIP,
            bgcolor=tokens["primary_container"] if self.use_season_filter else tokens["surface_elevated"],
            border=ft.Border.all(
                1,
                tokens["primary"] if self.use_season_filter else tokens["border_subtle"],
            ),
            ink=True,
            on_click=self._toggle_season_filter,
            content=ft.Row(
                tight=True,
                spacing=6,
                controls=[
                    ft.Icon(
                        ft.Icons.CALENDAR_MONTH,
                        size=15,
                        color=tokens["primary"] if self.use_season_filter else tokens["text_secondary"],
                    ),
                    ft.Text(
                        ("Учитывать сезон" if is_ru else "Улічваць сезон"),
                        size=12,
                        weight=ft.FontWeight.W_600 if self.use_season_filter else ft.FontWeight.W_500,
                        color=tokens["primary"] if self.use_season_filter else tokens["text_secondary"],
                    ),
                ],
            ),
        )
        return ft.Row(
            wrap=True,
            spacing=10,
            run_spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[region_dd, season_chip],
        )

    def _dismiss_banner(self):
        self.status_banner = None
        self._build_ui()
        self._safe_update()

    @staticmethod
    def _encode_compact_preview_uri(image_path: str) -> Optional[str]:
        try:
            with Image.open(image_path) as img:
                rgb = img.convert("RGB")
                rgb.thumbnail((640, 640), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=82, optimize=True)
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                return f"data:image/jpeg;base64,{b64}"
        except Exception as ex:
            print("[AIScannerView] Error encoding preview:", ex)
            return None

    def _run_image_analysis(self, image_path: str, hint: Optional[str] = None, taxon_filter: Optional[str] = None):
        if not image_path or not os.path.exists(image_path):
            return
        self.analyzed_image = image_path
        if hint is not None:
            self.current_hint = hint
        if taxon_filter is not None:
            self.selected_taxon = taxon_filter

        t_filter = self.selected_taxon if self.selected_taxon != "all" else None
        r_filter = self.selected_region if self.selected_region != "all" else None
        m_filter = datetime.now().month if self.use_season_filter else None
        lang_now = self.get_language()
        hint_now = self.current_hint or None

        page = self._get_page()
        if page is not None and hasattr(page, "run_task"):
            self._analysis_seq += 1
            seq = self._analysis_seq
            self.is_analyzing = True
            if self._preview_for_path != image_path:
                self.analyzed_image_data_uri = self._encode_compact_preview_uri(image_path)
                self._preview_for_path = image_path
            self._build_ui()
            self._safe_update()

            async def _analyze_coro(cur_seq: int):
                try:
                    res = await asyncio.to_thread(
                        ai_service.identify_species,
                        image_path=image_path,
                        hint=hint_now,
                        taxon_filter=t_filter,
                        language=lang_now,
                        region=r_filter,
                        month=m_filter,
                    )
                except Exception as err:
                    print("[AIScannerView] Async analysis error:", err)
                    res = None
                if cur_seq != self._analysis_seq:
                    return
                self.is_analyzing = False
                if res is not None:
                    self.scanner_result = res
                self._build_ui()
                self._safe_update()

            page.run_task(_analyze_coro, seq)
            return

        if self._preview_for_path != image_path:
            self.analyzed_image_data_uri = self._encode_compact_preview_uri(image_path)
            self._preview_for_path = image_path

        res = ai_service.identify_species(
            image_path=image_path,
            hint=hint_now,
            taxon_filter=t_filter,
            language=lang_now,
            region=r_filter,
            month=m_filter,
        )
        self.scanner_result = res
        self._build_ui()
        self._safe_update()

    def _run_text_analysis(self, hint: str, is_track: bool = False):
        if not hint:
            return
        self._analysis_seq += 1
        self.is_analyzing = False
        self.analyzed_image = None
        self._preview_for_path = None
        self.analyzed_image_data_uri = None
        self.current_hint = hint
        self.is_track_mode = is_track
        t_filter = self.selected_taxon if self.selected_taxon != "all" else None
        r_filter = self.selected_region if self.selected_region != "all" else None
        m_filter = datetime.now().month if self.use_season_filter else None
        res = ai_service.identify_species(
            hint=hint,
            taxon_filter=t_filter,
            is_track=is_track,
            language=self.get_language(),
            region=r_filter,
            month=m_filter,
        )
        self.scanner_result = res
        self._build_ui()
        self._safe_update()

import os
import time
import flet as ft
from typing import Callable, Optional, Dict, Any
from ...services.ai_service import ai_service
from ..theme import (
    AppColors,
    Fonts,
    Radius,
    get_tokens,
    get_elevated_shadow,
    get_card_border,
    get_category_color,
)

class AIScannerView(ft.Container):
    def __init__(
        self,
        on_select_species: Callable[[str], None],
        get_language: Callable[[], str],
        file_picker: Optional[ft.FilePicker] = None,
        is_dark_mode: Optional[Callable[[], bool]] = None,
    ):
        super().__init__()
        self.expand = True
        self.on_select_species = on_select_species
        self.get_language = get_language
        self.is_dark_mode_fn = is_dark_mode
        self.active_tab = 0 # 0: Сканер, 1: Чат-гид
        self.scanner_result: Optional[dict] = None
        self.chat_messages = []
        self.is_track_mode = False
        self.analyzed_image: Optional[str] = None
        self.analyzed_image_data_uri: Optional[str] = None
        self.selected_taxon: str = "all"
        self.current_hint: str = ""
        self.refine_field: Optional[ft.TextField] = None
        self.status_banner: Optional[tuple[str, str]] = None # (type: 'success' | 'warning' | 'error', text)

        self.file_picker = file_picker if file_picker is not None else ft.FilePicker()
        self.file_picker.on_result = self._on_file_picked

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

    def _open_camera_capture(self, e=None):
        """Активация камеры смартфона (Android / iOS / Web)"""
        if self.file_picker and self.page:
            async def _capture():
                try:
                    files = await self.file_picker.pick_files(
                        dialog_title="Сфотографируйте вид камерой смартфона" if self.get_language() == "ru" else "Сфатаграфуйце від камерай смартфона",
                        file_type=ft.FilePickerFileType.IMAGE,
                        allow_multiple=False,
                        with_data=True
                    )
                    if files and len(files) > 0:
                        self._handle_file_item(files[0])
                except Exception as err:
                    print("[Camera] error:", err)
                    self._open_file_dialog()

            self.page.run_task(_capture)
        else:
            self._open_file_dialog()

    def _open_file_dialog(self, e=None):
        """Выбор файла: на десктопе через нативный проводник Windows, на Android/Web через FilePicker"""
        chosen_path = None
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            chosen_path = filedialog.askopenfilename(
                title="Выберите фото животного или растения",
                filetypes=[
                    ("Изображения", "*.jpg;*.jpeg;*.png;*.webp;*.bmp;*.gif"),
                    ("Все файлы", "*.*")
                ]
            )
            root.destroy()
        except Exception:
            chosen_path = None

        if chosen_path and os.path.exists(chosen_path):
            self.status_banner = None
            self._run_image_analysis(chosen_path)
            return

        # На мобильных устройствах или если tkinter не вернул путь
        if self.file_picker and self.page:
            async def _pick():
                try:
                    files = await self.file_picker.pick_files(
                        dialog_title="Выберите фото из медиатеки" if self.get_language() == "ru" else "Выберыце фота з медыятэкі",
                        file_type=ft.FilePickerFileType.IMAGE,
                        allow_multiple=False,
                        with_data=True
                    )
                    if files and len(files) > 0:
                        self._handle_file_item(files[0])
                except Exception as err:
                    print("[FilePicker] error:", err)

            self.page.run_task(_pick)

    def _handle_file_item(self, file_item):
        if not file_item:
            return
        if getattr(file_item, "path", None) and os.path.exists(file_item.path):
            self.status_banner = None
            self._run_image_analysis(file_item.path)
            return

        raw_bytes = getattr(file_item, "bytes", None)
        if raw_bytes:
            upload_dir = os.path.abspath(os.path.join("assets", "uploads"))
            os.makedirs(upload_dir, exist_ok=True)
            save_path = os.path.join(upload_dir, f"capture_{int(time.time() * 1000)}.jpg")
            with open(save_path, "wb") as f:
                f.write(raw_bytes)
            self.status_banner = None
            self._run_image_analysis(save_path)

    def _on_file_picked(self, e: ft.FilePickerResultEvent):
        if e.files and len(e.files) > 0:
            self._handle_file_item(e.files[0])

    def _paste_from_clipboard(self, e=None):
        """Вставка фото из буфера обмена (скриншоты, скопированные изображения или файлы)"""
        try:
            from PIL import ImageGrab, Image
            content = ImageGrab.grabclipboard()

            # 1. Если в буфере растровое изображение
            if isinstance(content, Image.Image):
                upload_dir = os.path.abspath(os.path.join("assets", "uploads"))
                os.makedirs(upload_dir, exist_ok=True)
                temp_filename = f"clipboard_{int(time.time() * 1000)}.jpg"
                save_path = os.path.join(upload_dir, temp_filename)

                img_rgb = content.convert("RGB") if content.mode in ("RGBA", "P", "LA") else content
                img_rgb.save(save_path, "JPEG", quality=90)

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

            self.status_banner = ("warning", "В буфере обмена нет картинки. Скопируйте фото (или Win+Shift+S) и нажмите снова.")
            self._build_ui()
            self.update()
        except Exception as ex:
            self.status_banner = ("error", f"Ошибка буфера обмена: {ex}")
            self._build_ui()
            self.update()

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
        self.update()

    def _on_taxon_chip_click(self, taxon_key: str):
        self.selected_taxon = taxon_key
        if self.analyzed_image:
            self._run_image_analysis(self.analyzed_image, hint=self.current_hint or None, taxon_filter=self.selected_taxon)
        else:
            self._build_ui()
            self.update()

    def _on_refine_submit(self):
        val = self.refine_field.value.strip() if self.refine_field and self.refine_field.value else ""
        self.current_hint = val
        if self.analyzed_image:
            self._run_image_analysis(self.analyzed_image, hint=self.current_hint or None, taxon_filter=self.selected_taxon)

    def _build_ui(self):
        lang = self.get_language()
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.bgcolor = tokens["bg_canvas"]

        # Сегмент-контрол вкладок: подложка surface_card, радиус 10, padding 4, высота 44
        def _seg_tab(idx: int, label: str, icon: str) -> ft.Control:
            is_sel = (self.active_tab == idx)
            return ft.Container(
                expand=True,
                height=36,
                border_radius=8,
                bgcolor=tokens["primary"] if is_sel else ft.Colors.TRANSPARENT,
                animate=ft.Animation(160, ft.AnimationCurve.EASE_OUT),
                alignment=ft.Alignment.CENTER,
                ink=True,
                on_click=lambda e, i=idx: self._switch_tab(i),
                content=ft.Row(
                    tight=True,
                    spacing=6,
                    alignment=ft.MainAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(icon, size=16, color=tokens["on_primary"] if is_sel else tokens["text_secondary"]),
                        ft.Text(
                            label,
                            size=13,
                            weight=ft.FontWeight.W_600,
                            color=tokens["on_primary"] if is_sel else tokens["text_primary"],
                        ),
                    ],
                ),
            )

        tabs_header = ft.Container(
            height=44,
            padding=4,
            border_radius=Radius.BUTTON,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.Row(
                spacing=4,
                controls=[
                    _seg_tab(0, "ИИ-определитель" if lang == "ru" else "ІІ-азначнік", ft.Icons.CAMERA_ALT),
                    _seg_tab(1, "Гид-натуралист" if lang == "ru" else "Гід-натураліст", ft.Icons.CHAT),
                ],
            ),
        )

        if self.active_tab == 0:
            tab_content = self._build_scanner_tab(lang)
        else:
            tab_content = self._build_chat_tab(lang)

        self.content = ft.Column(
            expand=True,
            spacing=14,
            controls=[
                ft.Container(padding=ft.Padding.only(left=20, right=20, top=16), content=tabs_header),
                ft.Container(expand=True, padding=ft.Padding.only(left=20, right=20, bottom=16), content=tab_content)
            ]
        )

    def _switch_tab(self, tab_idx: int):
        self.active_tab = tab_idx
        self._build_ui()
        self._safe_update()

    def _build_scanner_tab(self, lang: str) -> ft.Control:
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        self.input_field = ft.TextField(
            hint_text="Например, «чёрная птица с красным клювом»" if lang == "ru" else "Напрыклад, «чорная птушка з чырвонай дзюбай»",
            prefix_icon=ft.Icons.SEARCH,
            filled=True,
            fill_color=tokens["input_fill"],
            border_color=tokens["input_border"],
            focused_border_color=tokens["primary"],
            focused_border_width=1.5,
            border_radius=Radius.INPUT,
            expand=True,
            on_submit=lambda e: self._run_text_analysis(self.input_field.value, False),
        )

        # Статусный баннер (уведомление об успешной вставке или ошибке)
        banner_control = None
        if self.status_banner:
            b_type, b_text = self.status_banner
            b_bg = ft.Colors.GREEN_50 if b_type == "success" else (ft.Colors.AMBER_50 if b_type == "warning" else ft.Colors.RED_50)
            b_border = ft.Colors.GREEN_300 if b_type == "success" else (ft.Colors.AMBER_300 if b_type == "warning" else ft.Colors.RED_300)
            b_color = ft.Colors.GREEN_900 if b_type == "success" else (ft.Colors.AMBER_900 if b_type == "warning" else ft.Colors.RED_900)
            b_icon = ft.Icons.CHECK_CIRCLE if b_type == "success" else (ft.Icons.INFO_OUTLINE if b_type == "warning" else ft.Icons.ERROR_OUTLINE)

            banner_control = ft.Container(
                padding=12,
                border_radius=10,
                bgcolor=b_bg,
                border=ft.Border.all(1, b_border),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Row(
                            spacing=8,
                            expand=True,
                            controls=[
                                ft.Icon(b_icon, color=b_color, size=18),
                                ft.Text(b_text, color=b_color, size=12, weight=ft.FontWeight.W_500)
                            ]
                        ),
                        ft.IconButton(
                            icon=ft.Icons.CLOSE,
                            icon_size=16,
                            icon_color=b_color,
                            on_click=lambda e: self._dismiss_banner()
                        )
                    ]
                )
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
                        border_radius=20,
                        bgcolor=AppColors.PRIMARY if is_selected else ft.Colors.SURFACE_CONTAINER_HIGHEST,
                        border=ft.Border.all(1, AppColors.PRIMARY if is_selected else ft.Colors.OUTLINE_VARIANT),
                        content=ft.Text(
                            t_label,
                            size=12,
                            weight=ft.FontWeight.BOLD if is_selected else ft.FontWeight.NORMAL,
                            color=ft.Colors.WHITE if is_selected else ft.Colors.ON_SURFACE
                        ),
                        on_click=lambda e, k=t_key: self._on_taxon_chip_click(k),
                        ink=True
                    )
                )

            self.refine_field = ft.TextField(
                hint_text="Уточнить признаки (напр. 'соня', 'черная маска', 'в дупле')..." if lang == "ru" else "Удакладніць прыкметы (напр. 'соня', 'чорная маска')...",
                value=self.current_hint or "",
                prefix_icon=ft.Icons.AUTO_AWESOME,
                dense=True,
                border_radius=10,
                expand=True,
                on_submit=lambda e: self._on_refine_submit()
            )

            upload_card = ft.Card(
                elevation=2,
                content=ft.Container(
                    padding=18,
                    border_radius=16,
                    border=ft.Border.all(1.5, AppColors.PRIMARY),
                    bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                    content=ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=14,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Row(
                                        spacing=8,
                                        controls=[
                                            ft.Icon(ft.Icons.CHECK_CIRCLE, color=ft.Colors.GREEN_600, size=20),
                                            ft.Text(
                                                "Фотография загружена для анализа" if lang == "ru" else "Фотаздымак загружаны для аналізу",
                                                weight=ft.FontWeight.BOLD,
                                                size=14,
                                                color=ft.Colors.GREEN_800
                                            )
                                        ]
                                    ),
                                    ft.Container(
                                        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                                        border_radius=12,
                                        bgcolor=ft.Colors.GREEN_100,
                                        content=ft.Text("Готово к поиску" if lang == "ru" else "Гатова да пошуку", size=11, color=ft.Colors.GREEN_900, weight=ft.FontWeight.BOLD)
                                    )
                                ]
                            ),
                            # Само изображение внутри красивой адаптивной рамки
                            ft.Container(
                                border_radius=12,
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Image(
                                    src=self.analyzed_image_data_uri,
                                    height=220,
                                    fit="contain"
                                )
                            ),
                            # Кнопки действий прямо под фото
                            ft.Row(
                                wrap=True,
                                alignment=ft.MainAxisAlignment.CENTER,
                                spacing=10,
                                run_spacing=8,
                                controls=[
                                    ft.FilledButton(
                                        content=ft.Text("Заменить фото" if lang == "ru" else "Замяніць фота"),
                                        icon=ft.Icons.PHOTO_LIBRARY,
                                        style=ft.ButtonStyle(bgcolor=AppColors.PRIMARY, color=ft.Colors.WHITE),
                                        on_click=self._open_file_dialog
                                    ),
                                    ft.FilledTonalButton(
                                        content=ft.Text("Вставить другое (Ctrl+V)" if lang == "ru" else "Уставіць іншае (Ctrl+V)"),
                                        icon=ft.Icons.CONTENT_PASTE,
                                        on_click=self._paste_from_clipboard
                                    ),
                                    ft.OutlinedButton(
                                        content=ft.Text("Камера" if lang == "ru" else "Камера"),
                                        icon=ft.Icons.PHOTO_CAMERA,
                                        on_click=self._open_camera_capture
                                    ),
                                    ft.TextButton(
                                        content=ft.Text("Очистить" if lang == "ru" else "Ачысціць"),
                                        icon=ft.Icons.DELETE_OUTLINE,
                                        style=ft.ButtonStyle(color=ft.Colors.RED_700),
                                        on_click=self._clear_analysis
                                    )
                                ]
                            ),
                            # Разделитель и блок уточнения признаков для максимальной точности
                            ft.Divider(height=1),
                            ft.Column(
                                spacing=8,
                                horizontal_alignment=ft.CrossAxisAlignment.START,
                                controls=[
                                    ft.Text(
                                        "Уточнить категорию или признаки для максимальной точности:" if lang == "ru" else "Удакладніць катэгорыю ці прыкметы:",
                                        size=12,
                                        weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.ON_SURFACE_VARIANT
                                    ),
                                    ft.Row(wrap=True, spacing=6, run_spacing=6, controls=taxon_chips),
                                    ft.Row(
                                        spacing=8,
                                        controls=[
                                            self.refine_field,
                                            ft.FilledButton(
                                                content=ft.Text("Уточнить" if lang == "ru" else "Удакладніць"),
                                                icon=ft.Icons.SEARCH,
                                                style=ft.ButtonStyle(bgcolor=AppColors.PRIMARY, color=ft.Colors.WHITE),
                                                on_click=lambda e: self._on_refine_submit()
                                            )
                                        ]
                                    )
                                ]
                            )
                        ]
                    )
                )
            )
        else:
            # СОСТОЯНИЕ Б: ПЕРВИЧНАЯ ЗАГРУЗКА (v2: круг primary_container + hover-подсветка)
            tokens = self._tokens()
            is_dark = tokens["is_dark"]
            upload_box = ft.Container(
                padding=24,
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
                                    "Загрузить фото для ИИ-распознавания" if lang == "ru" else "Загрузіць фота для ІІ-распазнавання",
                                    font_family=Fonts.SERIF,
                                    size=18,
                                    weight=ft.FontWeight.W_600,
                                    color=tokens["text_primary"],
                                    text_align=ft.TextAlign.CENTER,
                                ),
                                ft.Text(
                                    "Выберите снимок из галереи, сделайте фото камерой или нажмите Ctrl+V" if lang == "ru" else "Абярыце здымак з галерэі, зрабіце фота ці націсніце Ctrl+V",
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
                                    content=ft.Text("Выбрать файл / Галерея" if lang == "ru" else "Выбраць файл / Галерэя", weight=ft.FontWeight.W_600),
                                    icon=ft.Icons.PHOTO_LIBRARY,
                                    style=ft.ButtonStyle(
                                        bgcolor=tokens["primary"],
                                        color=tokens["on_primary"],
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._open_file_dialog,
                                ),
                                ft.OutlinedButton(
                                    content=ft.Text("Сделать снимок (Камера)" if lang == "ru" else "Зрабіць здымак (Камера)"),
                                    icon=ft.Icons.PHOTO_CAMERA,
                                    style=ft.ButtonStyle(
                                        color=tokens["primary"],
                                        side=ft.BorderSide(1, tokens["border_subtle"]),
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._open_camera_capture,
                                ),
                                ft.TextButton(
                                    content=ft.Text("Вставить из буфера (Ctrl+V)" if lang == "ru" else "Уставіць з буфера (Ctrl+V)"),
                                    icon=ft.Icons.CONTENT_PASTE,
                                    style=ft.ButtonStyle(
                                        color=tokens["primary"],
                                        shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    ),
                                    on_click=self._paste_from_clipboard,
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
        if self.scanner_result:
            res = self.scanner_result
            cat_color = get_category_color(res.get("category", "IV"))
            conf = res.get("confidence", 0.0)
            conf_percent = int(conf * 100) if conf <= 1.0 else int(conf)
            is_uncertain = res.get("is_uncertain", False)
            top_candidates = res.get("top_candidates", [])

            # Функция создания интерактивной карточки вида-кандидата
            def _create_candidate_card(cand: dict, is_primary_choice: bool = False):
                c_conf = cand.get("confidence", 0.0)
                c_pct = int(c_conf * 100) if c_conf <= 1.0 else int(c_conf)
                c_cat_col = get_category_color(cand.get("category", "IV"))
                name_disp = cand.get("name_be" if lang == "be" else "name_ru", cand.get("id"))
                img_src = cand.get("image_url", "")

                return ft.Container(
                    padding=12,
                    border_radius=12,
                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST if not is_primary_choice else ft.Colors.SURFACE,
                    border=ft.Border.all(1.5, AppColors.PRIMARY if is_primary_choice else ft.Colors.OUTLINE_VARIANT),
                    shadow=ft.BoxShadow(spread_radius=1, blur_radius=4, color=ft.Colors.BLACK_12) if is_primary_choice else None,
                    content=ft.Row(
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=68,
                                height=68,
                                border_radius=10,
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                content=ft.Image(
                                    src=img_src,
                                    fit="cover",
                                    error_content=ft.Container(
                                        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Icon(ft.Icons.ECO, color=AppColors.PRIMARY, size=26)
                                    )
                                )
                            ),
                            ft.Column(
                                expand=True,
                                spacing=3,
                                controls=[
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        controls=[
                                            ft.Text(name_disp, size=14, weight=ft.FontWeight.BOLD),
                                            ft.Container(
                                                padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                                                border_radius=6,
                                                bgcolor=c_cat_col,
                                                content=ft.Text(f"Кат. {cand.get('category', 'IV')}", size=10, color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD)
                                            )
                                        ]
                                    ),
                                    ft.Text(cand.get("name_lat", ""), italic=True, size=11, color=AppColors.TEXT_MUTED_LIGHT),
                                    ft.Row(
                                        spacing=8,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=[
                                            ft.ProgressBar(
                                                value=c_conf if c_conf <= 1.0 else c_conf/100,
                                                color=AppColors.PRIMARY if not is_uncertain else ft.Colors.AMBER_700,
                                                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                                                width=110,
                                                height=6
                                            ),
                                            ft.Text(
                                                f"Сходство {c_pct}%" if lang == "ru" else f"Супадзенне {c_pct}%",
                                                size=11,
                                                weight=ft.FontWeight.BOLD,
                                                color=AppColors.PRIMARY if not is_uncertain else ft.Colors.AMBER_800
                                            )
                                        ]
                                    ),
                                    ft.Text(
                                        f"Биотоп: {cand.get('habitat', '')}" if lang == "ru" else f"Біятоп: {cand.get('habitat', '')}",
                                        size=11,
                                        color=ft.Colors.ON_SURFACE_VARIANT,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS
                                    ) if cand.get("habitat") else ft.Container()
                                ]
                            ),
                            ft.FilledButton(
                                content=ft.Text("Паспорт →" if lang == "ru" else "Пашпарт →"),
                                icon=ft.Icons.ARROW_FORWARD,
                                style=ft.ButtonStyle(
                                    bgcolor=AppColors.PRIMARY if is_primary_choice else ft.Colors.SURFACE_CONTAINER_HIGHEST,
                                    color=ft.Colors.WHITE if is_primary_choice else ft.Colors.ON_SURFACE
                                ),
                                on_click=lambda e, sid=cand["id"]: self.on_select_species(sid)
                            )
                        ]
                    )
                )

            if is_uncertain:
                # ВАРИАНТ А: НЕЙРОСЕТЬ НЕ УВЕРЕНА — ПОКАЗЫВАЕМ НЕСКОЛЬКО ВАРИАНТОВ
                cand_cards = [
                    _create_candidate_card(c, is_primary_choice=(idx == 0))
                    for idx, c in enumerate(top_candidates[:4])
                ]

                result_container = ft.Card(
                    elevation=3,
                    content=ft.Container(
                        padding=16,
                        content=ft.Column(
                            spacing=14,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    controls=[
                                        ft.Row(
                                            spacing=8,
                                            controls=[
                                                ft.Icon(ft.Icons.HELP_OUTLINE, color=ft.Colors.AMBER_800, size=24),
                                                ft.Text(
                                                    "Нейросеть не уверена: найдено несколько вариантов" if lang == "ru" else "Нейрасетка не ўпэўненая: знойдзена некалькі варыянтаў",
                                                    weight=ft.FontWeight.BOLD,
                                                    size=15,
                                                    color=ft.Colors.AMBER_900
                                                )
                                            ]
                                        ),
                                        ft.Container(
                                            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                                            border_radius=12,
                                            bgcolor=ft.Colors.AMBER_100,
                                            border=ft.Border.all(1, ft.Colors.AMBER_400),
                                            content=ft.Text(
                                                "Требуется уточнение" if lang == "ru" else "Патрабуецца ўдакладненне",
                                                color=ft.Colors.AMBER_900,
                                                size=11,
                                                weight=ft.FontWeight.BOLD
                                            )
                                        )
                                    ]
                                ),
                                ft.Text(
                                    "Признаки снимка или описания частично совпадают сразу с несколькими видами Красной книги Беларуси. Ознакомьтесь с кандидатами и выберите подходящий вид для просмотра паспорта:" if lang == "ru" else "Прыкметы здымка ці апісання падыходзяць да некалькіх відаў Чырвонай кнігі. Азнаёмцеся з кандыдатамі і абярыце адпаведны пашпарт:",
                                    size=12,
                                    color=ft.Colors.ON_SURFACE_VARIANT
                                ),
                                ft.Column(spacing=8, controls=cand_cards)
                            ]
                        )
                    )
                )
            else:
                # ВАРИАНТ Б: ВЫСОКАЯ УВЕРЕННОСТЬ — ОТОБРАЖАЕМ ГЛАВНЫЙ ВИД + ДРУГИЕ ВАРИАНТЫ ДЛЯ СРАВНЕНИЯ
                other_candidates = [
                    _create_candidate_card(c, is_primary_choice=False)
                    for c in top_candidates[1:4]
                ]

                result_container = ft.Card(
                    elevation=3,
                    content=ft.Container(
                        padding=16,
                        content=ft.Column(
                            spacing=12,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    controls=[
                                        ft.Row(
                                            spacing=8,
                                            controls=[
                                                ft.Icon(ft.Icons.CHECK_CIRCLE, color=ft.Colors.GREEN_600, size=24),
                                                ft.Text("Вид определен с высокой уверенностью" if lang == "ru" else "Від вызначаны з высокай дакладнасцю", weight=ft.FontWeight.BOLD, size=16)
                                            ]
                                        ),
                                        ft.Container(
                                            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                                            border_radius=20,
                                            bgcolor=cat_color,
                                            content=ft.Text(f"Категория {res.get('category', 'IV')}", color=ft.Colors.WHITE, size=12, weight=ft.FontWeight.BOLD)
                                        )
                                    ]
                                ),
                                ft.Column(
                                    spacing=6,
                                    controls=[
                                        ft.Text(f"{res.get('name_ru', '')} ({res.get('name_lat', '')})", font_family=Fonts.SERIF, size=18, weight=ft.FontWeight.W_600, color=tokens["text_primary"]),
                                        ft.ProgressBar(
                                            value=conf if conf <= 1.0 else conf / 100,
                                            color=tokens["conf_high"] if conf_percent >= 80 else (tokens["conf_mid"] if conf_percent >= 50 else tokens["conf_low"]),
                                            bgcolor=tokens["border_subtle"],
                                            height=6,
                                            border_radius=3,
                                        ),
                                        ft.Row(
                                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                            controls=[
                                                ft.Text(
                                                    f"Вероятность {conf_percent}%. Проверьте по паспорту вида" if lang == "ru" else f"Імавернасць {conf_percent}%. Праверце па пашпарце віду",
                                                    size=12,
                                                    color=tokens["text_secondary"],
                                                ),
                                                ft.Text(
                                                    "Автономный ИИ" if lang == "ru" else "Аўтаномны ІІ",
                                                    size=11,
                                                    color=tokens["primary"],
                                                    weight=ft.FontWeight.W_600,
                                                ),
                                            ],
                                        ),
                                        ft.Container(
                                            padding=10,
                                            border_radius=8,
                                            bgcolor=ft.Colors.RED_50,
                                            border=ft.Border.all(1, ft.Colors.RED_200),
                                            content=ft.Text(res.get("warning", ""), size=11, weight=ft.FontWeight.BOLD, color=ft.Colors.RED_900)
                                        )
                                    ]
                                ),
                                ft.Text(f"• {res.get('distinguishing_features', '')}", size=12),
                                ft.Text(f"• Характерный биотоп: {res.get('habitat', '')}", size=12),
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.END,
                                    controls=[
                                        ft.FilledButton(
                                            content=ft.Text("Открыть паспорт вида в каталоге →" if lang == "ru" else "Адкрыць пашпарт віду ў каталогу →"),
                                            icon=ft.Icons.ARROW_FORWARD,
                                            on_click=lambda e: self.on_select_species(res.get("species_id", ""))
                                        )
                                    ]
                                ),
                                *([
                                    ft.Divider(height=1),
                                    ft.Text("Другие возможные варианты для сравнения:" if lang == "ru" else "Іншыя магчымыя варыянты для параўнання:", size=13, weight=ft.FontWeight.BOLD),
                                    ft.Column(spacing=6, controls=other_candidates)
                                ] if other_candidates else [])
                            ]
                        )
                    )
                )

        # Карточка поиска по тексту / словесному описанию (выровнена по ширине с зоной загрузки, с чипами-примерами)
        example_queries = (
            ["Чёрная птица с красным клювом", "След копыта", "Нора на склоне"]
            if lang == "ru"
            else ["Чорная птушка з чырвонай дзюбай", "След капыта", "Нара на схіле"]
        )
        example_chips = [
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                border_radius=Radius.CHIP,
                bgcolor=tokens["bg_canvas"],
                border=ft.Border.all(1, tokens["border_subtle"]),
                ink=True,
                on_click=lambda e, q=ex: self._run_text_analysis(q, "след" in q.lower() or "нора" in q.lower()),
                content=ft.Text(ex, size=12, color=tokens["text_primary"]),
            )
            for ex in example_queries
        ]

        text_search_card = ft.Container(
            padding=18,
            border_radius=Radius.CARD,
            bgcolor=tokens["surface_card"],
            border=get_card_border(is_dark),
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Text(
                        "Опишите признаки или следы" if lang == "ru" else "Апішыце прыкметы ці сляды",
                        size=12,
                        weight=ft.FontWeight.W_500,
                        color=tokens["text_secondary"],
                    ),
                    ft.Row(
                        spacing=10,
                        controls=[
                            self.input_field,
                            ft.FilledButton(
                                content=ft.Text("Определить" if lang == "ru" else "Вызначыць", weight=ft.FontWeight.W_600),
                                icon=ft.Icons.AUTO_AWESOME,
                                style=ft.ButtonStyle(
                                    bgcolor=tokens["primary"],
                                    color=tokens["on_primary"],
                                    shape=ft.RoundedRectangleBorder(radius=Radius.BUTTON),
                                    padding=ft.Padding.symmetric(horizontal=16, vertical=14),
                                ),
                                on_click=lambda e: self._run_text_analysis(self.input_field.value, False),
                            ),
                        ],
                    ),
                    ft.Row(wrap=True, spacing=8, controls=example_chips),
                ],
            ),
        )

        return ft.ListView(
            expand=True,
            spacing=16,
            padding=ft.Padding.only(bottom=24),
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                    spacing=8,
                    controls=[
                        ft.Text(
                            "ИИ-сканер редких видов Беларуси" if lang == "ru" else "ІІ-сканер рэдкіх відаў Беларусі",
                            font_family=Fonts.SERIF,
                            size=22,
                            weight=ft.FontWeight.BOLD,
                            color=tokens["text_primary"],
                        ),
                        ft.Container(
                            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                            border_radius=Radius.CHIP,
                            bgcolor=tokens["primary_container"],
                            tooltip="ONNX Runtime CPU • 100% офлайн" if lang == "ru" else "ONNX Runtime CPU • 100% афлайн",
                            content=ft.Row(
                                tight=True,
                                spacing=5,
                                controls=[
                                    ft.Icon(ft.Icons.CHECK_CIRCLE, size=14, color=tokens["primary"]),
                                    ft.Text(
                                        "Работает без интернета" if lang == "ru" else "Працуе без інтэрнэту",
                                        size=12,
                                        weight=ft.FontWeight.W_500,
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
        )

    def _dismiss_banner(self):
        self.status_banner = None
        self._build_ui()
        self.update()

    def _run_image_analysis(self, image_path: str, hint: Optional[str] = None, taxon_filter: Optional[str] = None):
        if not image_path or not os.path.exists(image_path):
            return
        self.analyzed_image = image_path
        import base64
        try:
            with open(image_path, "rb") as f:
                raw_bytes = f.read()
            ext = os.path.splitext(image_path)[1].lower()
            mime = "image/png" if ext == ".png" else "image/jpeg"
            self.analyzed_image_data_uri = f"data:{mime};base64,{base64.b64encode(raw_bytes).decode('utf-8')}"
        except Exception as ex:
            print("[AIScannerView] Error encoding base64:", ex)
            self.analyzed_image_data_uri = None

        if hint is not None:
            self.current_hint = hint
        if taxon_filter is not None:
            self.selected_taxon = taxon_filter

        t_filter = self.selected_taxon if self.selected_taxon != "all" else None
        res = ai_service.identify_species(
            image_path=image_path,
            hint=self.current_hint or None,
            taxon_filter=t_filter
        )
        self.scanner_result = res
        self._build_ui()
        self.update()

    def _run_text_analysis(self, hint: str, is_track: bool = False):
        if not hint:
            return
        self.analyzed_image = None
        self.analyzed_image_data_uri = None
        self.current_hint = hint
        res = ai_service.identify_species(hint=hint, is_track=is_track)
        self.scanner_result = res
        self._build_ui()
        self.update()

    def _build_chat_tab(self, lang: str) -> ft.Control:
        tokens = self._tokens()
        is_dark = tokens["is_dark"]
        chat_list = ft.ListView(
            expand=True,
            spacing=12,
            controls=[]
        )

        if not self.chat_messages:
            self.chat_messages.append({
                "role": "assistant",
                "text": ai_service.ask_naturalist("", lang)
            })

        for msg in self.chat_messages:
            is_user = (msg["role"] == "user")
            bubble_radius = ft.BorderRadius.only(
                top_left=16,
                top_right=16,
                bottom_left=16 if is_user else 4,
                bottom_right=4 if is_user else 16,
            )
            bubble = ft.Container(
                padding=14,
                border_radius=bubble_radius,
                bgcolor=tokens["primary_container"] if is_user else tokens["surface_card"],
                border=None if is_user else get_card_border(is_dark),
                max_width=520,
                content=ft.Column(
                    spacing=4,
                    controls=[
                        ft.Text(
                            "Вы" if is_user else ("Гид-натуралист" if lang == "ru" else "Гід-натураліст"),
                            size=11,
                            color=tokens["primary"] if is_user else tokens["accent_slate"],
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Markdown(msg["text"], selectable=True),
                    ],
                ),
            )

            if is_user:
                chat_list.controls.append(
                    ft.Row(alignment=ft.MainAxisAlignment.END, controls=[bubble])
                )
            else:
                avatar = ft.Container(
                    width=32,
                    height=32,
                    border_radius=16,
                    bgcolor=tokens["accent_slate"],
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(ft.Icons.ECO, size=16, color=ft.Colors.WHITE),
                )
                chat_list.controls.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.START,
                        vertical_alignment=ft.CrossAxisAlignment.END,
                        spacing=8,
                        controls=[avatar, bubble],
                    )
                )

        chat_input = ft.TextField(
            hint_text="Спросите о любом виде, штрафах или заповедниках..." if lang == "ru" else "Спытайце пра любы від, штрафы ці запаведнікі...",
            border_radius=Radius.INPUT,
            filled=True,
            fill_color=tokens["surface_card"],
            border_color=tokens["border_subtle"],
            focused_border_color=tokens["primary"],
            expand=True,
            on_submit=lambda e: self._send_chat_message(chat_input.value, chat_input, lang)
        )

        # Поле ввода закреплено на surface_elevated с тенью
        input_bar = ft.Container(
            padding=12,
            border_radius=Radius.PANEL,
            bgcolor=tokens["surface_elevated"],
            border=get_card_border(is_dark),
            shadow=get_elevated_shadow(is_dark),
            content=ft.Row(
                spacing=8,
                controls=[
                    chat_input,
                    ft.IconButton(
                        icon=ft.Icons.SEND,
                        bgcolor=tokens["primary"],
                        icon_color=tokens["on_primary"],
                        on_click=lambda e: self._send_chat_message(chat_input.value, chat_input, lang)
                    )
                ]
            ),
        )

        return ft.Column(
            expand=True,
            spacing=12,
            controls=[
                ft.Container(expand=True, content=chat_list),
                input_bar,
            ]
        )

    def _send_chat_message(self, text: str, text_field: ft.TextField, lang: str):
        if not text or not text.strip():
            return
        q = text.strip()
        text_field.value = ""
        self.chat_messages.append({"role": "user", "text": q})
        ans = ai_service.ask_naturalist(q, lang)
        self.chat_messages.append({"role": "assistant", "text": ans})
        self._build_ui()
        self._safe_update()

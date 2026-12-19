"""
Базовый миксин для всех экранов приложения (Flet Desktop / Web / Android / iOS):
- единые методы работы с темой (_is_dark, _tokens) и безопасного обновления (_safe_update);
- адаптивные брейкпоинты и отступы для смартфонов (360-412px), планшетов и ПК;
- автоматическая синхронизация реальной ширины экрана в did_mount();
- кроссплатформенный выбор изображений через ft.FilePicker без блокирующего tkinter.
"""

import os
from typing import Any, Dict, Optional, Tuple
import flet as ft

from .scroll_helper import ScrollPreservingMixin
from .theme import get_tokens


def viewport_tier(width: float) -> str:
    if width < 480:
        return "xs"
    if width < 640:
        return "sm"
    if width < 1024:
        return "md"
    return "lg"


async def pick_image_cross_platform(
    file_picker: ft.FilePicker,
    dialog_title: str,
) -> Optional[Tuple[Optional[str], Optional[bytes], str]]:
    """
    Открывает системный диалог выбора изображения (Desktop / Web / Android / iOS).
    Возвращает (local_path, raw_bytes, file_name) или None, если выбор отменён.
    На Desktop и Android APK приоритетно возвращает прямой local_path без лишнего копирования байт.
    """
    files = await file_picker.pick_files(
        dialog_title=dialog_title,
        file_type=ft.FilePickerFileType.IMAGE,
        allow_multiple=False,
        with_data=True,
    )
    if not files:
        return None
    item = files[0]
    name = getattr(item, "name", None) or "image.jpg"
    path = getattr(item, "path", None)
    if path and os.path.exists(path):
        return (path, None, name)
    raw_bytes = getattr(item, "bytes", None)
    return (None, raw_bytes, name)


class BaseViewMixin(ScrollPreservingMixin):
    """Общий базовый миксин адаптивности, темы и безопасного жизненного цикла Flet-экранов."""

    _viewport_width: Optional[float] = None
    _base_tier: Optional[str] = None

    def _get_page(self) -> Optional[ft.Page]:
        try:
            return self.page
        except RuntimeError:
            return None

    def _safe_update(self) -> None:
        page = self._get_page()
        if page is None:
            return
        try:
            self.update()
        except RuntimeError:
            pass

    def _is_dark(self) -> bool:
        fn = getattr(self, "is_dark_mode_fn", None)
        if callable(fn):
            return bool(fn())
        page = self._get_page()
        if page is not None:
            return page.theme_mode == ft.ThemeMode.DARK
        return False

    def _tokens(self) -> Dict[str, Any]:
        return get_tokens(self._is_dark())

    def _get_width(self) -> float:
        vw = getattr(self, "_viewport_width", None)
        if vw is not None and vw > 0:
            return float(vw)
        page = self._get_page()
        if page is not None:
            pw = getattr(page, "width", None)
            if pw:
                return float(pw)
        return 1280.0

    def _is_mobile(self) -> bool:
        return self._get_width() < 600

    def _is_compact(self) -> bool:
        return self._get_width() < 480

    def _page_h_padding(self, desktop: int = 24) -> int:
        w = self._get_width()
        if w < 480:
            return 12
        if w < 768:
            return 16
        return desktop

    def _card_padding(self, desktop: int = 20) -> int:
        w = self._get_width()
        if w < 480:
            return 14
        if w < 768:
            return 16
        return desktop

    def did_mount(self) -> None:
        page = self._get_page()
        if page is not None:
            pw = getattr(page, "width", None)
            if pw and float(pw) > 0:
                if getattr(self, "_viewport_width", None) is None:
                    self.on_viewport_resize(float(pw))
        super().did_mount()

    def on_viewport_resize(self, width: Optional[float]) -> None:
        if width is None or float(width) <= 0:
            return
        new_w = float(width)
        old_tier = self._base_tier or viewport_tier(self._get_width())
        self._viewport_width = new_w
        new_tier = viewport_tier(new_w)
        self._base_tier = new_tier
        if new_tier != old_tier and hasattr(self, "_build_ui"):
            self._build_ui()
            self._safe_update()

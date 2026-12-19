"""
Утилита сохранения и восстановления позиции прокрутки экранов в Flet.
"""

import asyncio
from typing import Optional
import flet as ft


class ScrollPreservingMixin:
    """Сохраняет offset прокрутки ListView и восстанавливает его при возврате на экран."""

    def _init_scroll_tracker(self) -> None:
        self._scroll_offset: float = 0.0
        self._tracked_scroll_view: Optional[ft.ListView] = None
        self._restoring_scroll: bool = False

    def _bind_scroll_view(self, list_view: ft.ListView) -> ft.ListView:
        list_view.build_controls_on_demand = False
        list_view.scroll_interval = 40
        list_view.on_scroll = self._on_view_scroll
        self._tracked_scroll_view = list_view
        return list_view

    def _on_view_scroll(self, e: ft.OnScrollEvent) -> None:
        if getattr(self, "_restoring_scroll", False):
            return
        if e.pixels is not None:
            self._scroll_offset = max(0.0, float(e.pixels))

    def _reset_scroll_offset(self) -> None:
        self._scroll_offset = 0.0

    def did_mount(self) -> None:
        super_did_mount = getattr(super(), "did_mount", None)
        if callable(super_did_mount):
            super_did_mount()
        self.restore_scroll_position()

    def restore_scroll_position(self) -> None:
        target = getattr(self, "_scroll_offset", 0.0)
        scroll_view = getattr(self, "_tracked_scroll_view", None)
        if target <= 0.0 or scroll_view is None or getattr(self, "_restoring_scroll", False):
            return
        try:
            page = self.page
        except RuntimeError:
            page = None
        if page and hasattr(page, "run_task"):
            self._restoring_scroll = True
            page.run_task(self._restore_scroll_async, scroll_view, target)

    async def _restore_scroll_async(self, list_view: ft.ListView, target: float) -> None:
        try:
            await asyncio.sleep(0.05)
            try:
                await list_view.scroll_to(offset=target, duration=0)
            except Exception:
                await asyncio.sleep(0.10)
                await list_view.scroll_to(offset=target, duration=0)
            await asyncio.sleep(0.04)
        except Exception:
            pass
        finally:
            self._restoring_scroll = False

    def _schedule_scroll_to_key(
        self,
        row_ctrl: ft.Row,
        scroll_key: str,
        duration_ms: int = 240,
    ) -> None:
        try:
            page = self.page
        except RuntimeError:
            page = None
        if not page or not hasattr(page, "run_task"):
            return

        async def _scroll_key_task():
            try:
                await asyncio.sleep(0.04)
                await row_ctrl.scroll_to(
                    scroll_key=scroll_key,
                    duration=duration_ms,
                    curve=ft.AnimationCurve.EASE_OUT,
                )
            except Exception:
                pass

        page.run_task(_scroll_key_task)

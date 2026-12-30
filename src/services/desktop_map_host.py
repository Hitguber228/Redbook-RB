"""
Встроенный хост ГИС-карты для настольных ОС:
- Windows: Microsoft Edge WebView2 (через pywebview / WinForms), встроенный прямо в окно
  приложения без запуска внешнего браузера.
- Linux: компактный нативный процесс WebKit2GTK (assets/bin/redbook_map_view), управляемый
  через stdin (URL / SHOW / HIDE / QUIT) без запуска внешнего браузера.

На macOS / Android / iOS встроенная карта работает нативно через flet_webview.WebView (WKWebView/Android WebView).
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable, Optional, Tuple
from urllib.parse import parse_qsl, urlsplit

# Win32 constants
_GWLP_HWNDPARENT = -8
_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_APPWINDOW = 0x00040000
_SW_HIDE = 0
_SW_SHOWNA = 8
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010
_SWP_SHOWWINDOW = 0x0040
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002


def compute_docked_rect(
    client_left: int,
    client_top: int,
    client_width: int,
    client_height: int,
    top_inset_dp: float,
    bottom_inset_dp: float,
    dpi: int = 96,
) -> Tuple[int, int, int, int]:
    """
    Переводит логические отступы Flet (dp) в физические экранные координаты (x, y, w, h)
    для бесшовного размещения WebView2 внутри клиентской области окна Flutter.
    """
    scale = max(float(dpi), 96.0) / 96.0
    top_px = int(round(max(0.0, float(top_inset_dp)) * scale))
    bottom_px = int(round(max(0.0, float(bottom_inset_dp)) * scale))

    x = int(client_left)
    y = int(client_top) + top_px
    w = max(1, int(client_width))
    h = max(1, int(client_height) - top_px - bottom_px)
    return (x, y, w, h)


def parse_map_state_from_url(url: str) -> dict:
    """Извлекает параметры темы, языка, вида и офлайн-флага из URL карты."""
    split_res = urlsplit(url)
    params = dict(parse_qsl(split_res.query, keep_blank_values=True))
    return {
        "theme": params.get("theme", "light"),
        "lang": params.get("lang", "ru"),
        "species": params.get("species", ""),
        "offline": params.get("offline", "0") == "1",
    }


def _is_win32() -> bool:
    return sys.platform == "win32"


def _is_linux() -> bool:
    return sys.platform.startswith("linux")


def _find_linux_map_helper() -> Optional[str]:
    """Ищет скомпилированный бинарник WebKit2GTK-карты в assets/bin или PATH."""
    try:
        from ..utils import get_assets_dir

        bundled = os.path.join(get_assets_dir(), "bin", "redbook_map_view")
        if os.path.isfile(bundled):
            return bundled
    except Exception:
        pass
    return shutil.which("redbook_map_view")


def _prepare_linux_helper(path: str) -> Optional[str]:
    """Гарантирует права исполнения (+x), при read-only директории копирует в temp."""
    try:
        mode = os.stat(path).st_mode
        if not (mode & stat.S_IXUSR):
            try:
                os.chmod(path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            except OSError:
                from ..utils import get_temp_uploads_dir

                dest = os.path.join(get_temp_uploads_dir(), "redbook_map_view")
                shutil.copy2(path, dest)
                os.chmod(dest, 0o755)
                return dest
        return path
    except OSError:
        return None


if _is_win32():
    from ctypes import wintypes

    class _POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class _RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    _user32 = ctypes.windll.user32
    _user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(_RECT)]
    _user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(_POINT)]
    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.IsWindow.restype = wintypes.BOOL
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.IsIconic.restype = wintypes.BOOL
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]

    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _get_window_dpi(hwnd: int) -> int:
        try:
            fn = getattr(_user32, "GetDpiForWindow", None)
            if fn is not None:
                dpi = int(fn(hwnd))
                if dpi >= 72:
                    return dpi
        except Exception:
            pass
        return 96

    def _find_flet_window_hwnd(
        title_hint: str = "Красная книга Республики Беларусь",
        target_pid: Optional[int] = None,
    ) -> Optional[int]:
        """Ищет HWND главного окна Flet/Flutter (FLUTTER_RUNNER_WIN32_WINDOW)."""
        matches_exact: list[int] = []
        matches_class: list[int] = []
        matches_title: list[int] = []
        pid_filter = target_pid

        def _enum_cb(hwnd, _lparam):
            if not _user32.IsWindowVisible(hwnd):
                return True
            cls_buf = ctypes.create_unicode_buffer(128)
            _user32.GetClassNameW(hwnd, cls_buf, 128)
            cls_name = cls_buf.value

            txt_len = _user32.GetWindowTextLengthW(hwnd)
            txt = ""
            if txt_len > 0:
                txt_buf = ctypes.create_unicode_buffer(txt_len + 1)
                _user32.GetWindowTextW(hwnd, txt_buf, txt_len + 1)
                txt = txt_buf.value

            win_pid = wintypes.DWORD(0)
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))

            if cls_name == "FLUTTER_RUNNER_WIN32_WINDOW":
                if title_hint and title_hint in txt:
                    matches_exact.append(int(hwnd))
                elif pid_filter is None or int(win_pid.value) == pid_filter:
                    matches_class.append(int(hwnd))
            elif title_hint and title_hint in txt and cls_name not in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"):
                matches_title.append(int(hwnd))
            return True

        cb = _WNDENUMPROC(_enum_cb)
        _user32.EnumWindows(cb, 0)
        if matches_exact:
            return matches_exact[0]
        if matches_class:
            return matches_class[0]
        if matches_title:
            return matches_title[0]
        return None

    def _get_client_screen_rect(hwnd: int) -> Optional[Tuple[int, int, int, int, int]]:
        if not hwnd or not _user32.IsWindow(hwnd):
            return None
        rect = _RECT()
        if not _user32.GetClientRect(hwnd, ctypes.byref(rect)):
            return None
        pt = _POINT(0, 0)
        if not _user32.ClientToScreen(hwnd, ctypes.byref(pt)):
            return None
        w = int(rect.right - rect.left)
        h = int(rect.bottom - rect.top)
        dpi = _get_window_dpi(hwnd)
        return (int(pt.x), int(pt.y), w, h, dpi)

    def _attach_as_owned_toolwindow(child_hwnd: int, owner_hwnd: int) -> None:
        if not child_hwnd or not owner_hwnd:
            return
        try:
            _user32.SetWindowLongPtrW(child_hwnd, _GWLP_HWNDPARENT, owner_hwnd)
            ex_style = int(_user32.GetWindowLongPtrW(child_hwnd, _GWL_EXSTYLE))
            ex_style = (ex_style | _WS_EX_TOOLWINDOW) & ~_WS_EX_APPWINDOW
            _user32.SetWindowLongPtrW(child_hwnd, _GWL_EXSTYLE, ex_style)
        except Exception:
            pass
else:
    def _find_flet_window_hwnd(
        title_hint: str = "Красная книга Республики Беларусь",
        target_pid: Optional[int] = None,
    ) -> Optional[int]:
        return None


class DesktopMapHost:
    """
    Постоянный («тёплый») экземпляр встроенного окна Edge WebView2 для Windows.
    Запускается на выделенном .NET STA-потоке внутри того же процесса Python:
    - не требует повторной распаковки PyInstaller (--onefile);
    - мгновенно скрывается/показывается без перезагрузки страницы карты;
    - синхронизирует позицию и масштаб (DPI) с клиентской областью окна Flet.
    """

    def __init__(self, title_hint: str = "Красная книга Республики Беларусь") -> None:
        self._title_hint = title_hint
        self._lock = threading.Lock()
        self._available_cache: Optional[bool] = None

        self._started = False
        self._shutting_down = False
        self._ready_event = threading.Event()

        self._winforms = None
        self._form = None
        self._window = None
        self._timer = None
        self._cache_dir: Optional[str] = None
        self._child_hwnd: int = 0
        self._owner_hwnd: Optional[int] = None

        self._desired_visible: bool = False
        self._desired_url: str = ""
        self._loaded_base_url: str = ""
        self._page_ready: bool = False
        self._pending_js: Optional[str] = None
        self._top_inset_dp: float = 110.0
        self._bottom_inset_dp: float = 72.0
        self._last_rect: Optional[Tuple[int, int, int, int]] = None
        self._last_shown: bool = False
        self._on_escape_callback: Optional[Callable[[], None]] = None
        self._linux_proc: Optional[subprocess.Popen] = None

    def _send_linux_cmd(self, command: str) -> bool:
        proc = self._linux_proc
        if proc is None or proc.poll() is not None or proc.stdin is None:
            return False
        try:
            proc.stdin.write((command + "\n").encode("utf-8"))
            proc.stdin.flush()
            return True
        except Exception:
            return False

    def _show_linux(self, url: str) -> bool:
        if self._linux_proc is not None and self._linux_proc.poll() is None:
            self._send_linux_cmd(f"URL {url}")
            return self._send_linux_cmd("SHOW")

        helper = _find_linux_map_helper()
        if not helper:
            return False
        exe_path = _prepare_linux_helper(helper)
        if not exe_path:
            return False

        cmd = [exe_path, url]
        try:
            from ..utils import get_assets_dir

            icon_path = os.path.join(get_assets_dir(), "icon.png")
            if os.path.isfile(icon_path):
                cmd.append(icon_path)
        except Exception:
            pass

        try:
            self._linux_proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
            return True
        except Exception:
            self._linux_proc = None
            return False

    def _hide_linux(self) -> None:
        self._send_linux_cmd("HIDE")

    def _shutdown_linux(self) -> None:
        proc = self._linux_proc
        self._linux_proc = None
        if proc is None:
            return
        if proc.poll() is None:
            try:
                if proc.stdin is not None:
                    proc.stdin.write(b"QUIT\n")
                    proc.stdin.flush()
                    proc.stdin.close()
            except Exception:
                pass
            try:
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.terminate()
                    proc.wait(timeout=1.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

    def is_available(self) -> bool:
        """Проверяет доступность Edge WebView2 (Windows) или WebKit2GTK-хелпера (Linux)."""
        if _is_linux():
            if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
                return False
            return _find_linux_map_helper() is not None
        if not _is_win32():
            return False
        if self._available_cache is not None:
            return self._available_cache
        try:
            import webview  # noqa: F401
            from webview.platforms import winforms as wf

            ok = bool(getattr(wf, "is_chromium", False))
            self._available_cache = ok
            return ok
        except Exception:
            self._available_cache = False
            return False

    def _ensure_started(self, initial_url: str) -> bool:
        if not self.is_available():
            return False
        with self._lock:
            if self._started and not self._shutting_down:
                return True
            self._started = True
            self._shutting_down = False
            self._ready_event.clear()
            self._desired_url = initial_url

        launcher = threading.Thread(
            target=self._bootstrap_sta_thread,
            args=(initial_url,),
            name="RedbookWebView2Launcher",
            daemon=True,
        )
        launcher.start()
        # Ждём инициализации формы (до ~3 с на первом холодном старте WebView2)
        return self._ready_event.wait(timeout=8.0) and (self._form is not None)

    def _bootstrap_sta_thread(self, initial_url: str) -> None:
        try:
            import webview
            from webview.platforms import winforms as wf
            from System.Threading import ApartmentState, Thread, ThreadStart
            from System.Windows.Forms import Application, FormStartPosition

            cache_dir = tempfile.mkdtemp(prefix="redbook_wv2_")
            self._cache_dir = cache_dir
            webview._state["private_mode"] = True
            webview._state["storage_path"] = cache_dir
            wf.init_storage()
            wf.setup_app()

            window = webview.Window(
                uid="master",
                title="RedBook GIS Host",
                url=initial_url,
                width=960,
                height=640,
                hidden=True,
                frameless=True,
                easy_drag=False,
                shadow=False,
                resizable=False,
                focus=False,
                background_color="#D9E0D6",
                text_select=False,
                zoomable=False,
            )
            window._initialize(wf)

            def _on_loaded():
                self._page_ready = True
                if self._pending_js:
                    js = self._pending_js
                    self._pending_js = None
                    self._eval_js_async(js)

            window.events.loaded += _on_loaded

            def _sta_entry():
                try:
                    self._winforms = wf
                    self._window = window
                    form = wf.BrowserView.BrowserForm(window, cache_dir)
                    form.StartPosition = FormStartPosition.Manual
                    form.Show()
                    if not self._desired_visible:
                        form.Hide()
                    self._form = form
                    self._child_hwnd = int(form.Handle.ToInt64())

                    owner = _find_flet_window_hwnd(self._title_hint)
                    if owner:
                        self._owner_hwnd = owner
                        _attach_as_owned_toolwindow(self._child_hwnd, owner)

                    wf.BrowserView.instances[window.uid] = form
                    self._loaded_base_url = initial_url.split("?", 1)[0]

                    timer = wf.WinForms.Timer()
                    timer.Interval = 30
                    timer.Tick += self._on_sync_tick
                    timer.Start()
                    self._timer = timer

                    self._ready_event.set()
                    Application.Run()
                except Exception as err:
                    print(f"[DesktopMapHost STA error] {err}")
                    self._ready_event.set()
                finally:
                    with self._lock:
                        self._form = None
                        self._window = None
                        self._timer = None
                        self._started = False
                        self._page_ready = False
                        self._child_hwnd = 0

            sta_thread = Thread(ThreadStart(_sta_entry))
            sta_thread.IsBackground = True
            sta_thread.SetApartmentState(ApartmentState.STA)
            sta_thread.Start()
        except Exception as err:
            print(f"[DesktopMapHost bootstrap error] {err}")
            with self._lock:
                self._started = False
            self._ready_event.set()

    def _invoke_ui(self, fn: Callable[[], None]) -> None:
        form = self._form
        if form is None or self._shutting_down:
            return
        try:
            if form.IsDisposed:
                return
            from System import Action

            if form.InvokeRequired:
                form.BeginInvoke(Action(fn))
            else:
                fn()
        except Exception:
            pass

    def _eval_js_async(self, js_code: str) -> None:
        win = self._window
        if win is None or self._shutting_down:
            return

        def _run():
            try:
                win.evaluate_js(js_code)
            except Exception:
                pass

        threading.Thread(target=_run, daemon=True).start()

    def _on_sync_tick(self, sender, e) -> None:
        if not _is_win32() or self._shutting_down:
            return

        form = self._form
        child = self._child_hwnd
        if form is None or not child or form.IsDisposed:
            return

        owner = self._owner_hwnd
        if not owner or not _user32.IsWindow(owner):
            owner = _find_flet_window_hwnd(self._title_hint)
            if owner:
                self._owner_hwnd = owner
                _attach_as_owned_toolwindow(child, owner)

        if not owner:
            if self._last_shown:
                _user32.ShowWindow(child, _SW_HIDE)
                self._last_shown = False
            return

        if not self._desired_visible:
            if self._page_ready and self._last_shown:
                _user32.ShowWindow(child, _SW_HIDE)
                self._last_shown = False
            if self._timer is not None and self._timer.Interval != 200:
                self._timer.Interval = 200
            return

        if self._page_ready and form.Opacity < 1.0:
            form.Opacity = 1.0

        if self._timer is not None and self._timer.Interval != 20:
            self._timer.Interval = 20

        # Если главное окно свёрнуто или скрыто — скрываем карту вместе с ним
        if _user32.IsIconic(owner) or not _user32.IsWindowVisible(owner):
            if self._last_shown:
                _user32.ShowWindow(child, _SW_HIDE)
                self._last_shown = False
            return

        client_info = _get_client_screen_rect(owner)
        if client_info is None:
            return
        cl, ct, cw, ch, dpi = client_info
        if cw < 40 or ch < 40:
            return

        rect = compute_docked_rect(cl, ct, cw, ch, self._top_inset_dp, self._bottom_inset_dp, dpi)
        x, y, w, h = rect
        if rect != self._last_rect or not self._last_shown:
            flags = _SWP_NOZORDER | _SWP_NOACTIVATE
            if not self._last_shown:
                flags |= _SWP_SHOWWINDOW
            _user32.SetWindowPos(child, None, x, y, w, h, flags)
            self._last_rect = rect
            self._last_shown = True

    def show(
        self,
        url: str,
        top_inset_dp: float = 110.0,
        bottom_inset_dp: float = 72.0,
        on_escape: Optional[Callable[[], None]] = None,
    ) -> bool:
        """
        Показывает встроенную ГИС-карту в области клиентского окна Flet.
        При повторном открытии или смене темы/языка мгновенно обновляет состояние через JS.
        """
        if not self.is_available():
            return False

        if _is_linux():
            self._desired_visible = True
            self._desired_url = url
            self._on_escape_callback = on_escape
            ok = self._show_linux(url)
            if not ok:
                self._desired_visible = False
            return ok

        self._top_inset_dp = float(top_inset_dp)
        self._bottom_inset_dp = float(bottom_inset_dp)
        self._desired_visible = True
        self._desired_url = url
        self._on_escape_callback = on_escape

        was_started = self._started and self._form is not None
        if not self._ensure_started(url):
            self._desired_visible = False
            return False

        if was_started:
            base_url = url.split("?", 1)[0]
            if base_url == self._loaded_base_url:
                state_json = json.dumps(parse_map_state_from_url(url), ensure_ascii=False)
                js = f"if (window.__redbookApplyState) {{ window.__redbookApplyState({state_json}); }}"
                if self._page_ready:
                    self._eval_js_async(js)
                else:
                    self._pending_js = js
            else:
                self._loaded_base_url = base_url
                self._page_ready = False
                win = self._window

                def _nav():
                    try:
                        if win is not None:
                            win.load_url(url)
                    except Exception:
                        pass

                self._invoke_ui(_nav)

        # Немедленно пробуем показать и выровнять окно без ожидания следующего тика таймера
        self._last_rect = None
        self._invoke_ui(lambda: self._on_sync_tick(None, None))
        return True

    def update_insets(self, top_inset_dp: float, bottom_inset_dp: float) -> None:
        self._top_inset_dp = float(top_inset_dp)
        self._bottom_inset_dp = float(bottom_inset_dp)
        if self._desired_visible and self._form is not None:
            self._invoke_ui(lambda: self._on_sync_tick(None, None))

    def hide(self) -> None:
        """Мгновенно скрывает окно карты (WebView2 / WebKit2GTK), сохраняя её в памяти."""
        self._desired_visible = False
        self._last_shown = False
        if _is_linux():
            self._hide_linux()
            return
        child = self._child_hwnd
        if _is_win32() and child and _user32.IsWindow(child):
            try:
                _user32.ShowWindow(child, _SW_HIDE)
            except Exception:
                pass
        owner = self._owner_hwnd
        if _is_win32() and owner and _user32.IsWindow(owner):
            try:
                _user32.SetForegroundWindow(owner)
            except Exception:
                pass

    def shutdown(self) -> None:
        """Полностью завершает работу встроенного хоста карты при закрытии приложения."""
        self._desired_visible = False
        self._shutting_down = True
        if _is_linux():
            self._shutdown_linux()
            return
        form = self._form
        timer = self._timer
        if form is None:
            return

        def _close():
            try:
                if timer is not None:
                    timer.Stop()
                    timer.Dispose()
            except Exception:
                pass
            try:
                from System.Windows.Forms import Application

                if not form.IsDisposed:
                    form.Close()
                    form.Dispose()
                Application.ExitThread()
            except Exception:
                pass

        self._invoke_ui(_close)
        time.sleep(0.08)
        cache_dir = self._cache_dir
        self._cache_dir = None
        if cache_dir and os.path.isdir(cache_dir):
            shutil.rmtree(cache_dir, ignore_errors=True)


desktop_map_host = DesktopMapHost()

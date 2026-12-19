"""
Утилиты, кроссплатформенные пути хранения и вспомогательные функции
для приложения «Красная книга Республики Беларусь» (Desktop / Web / Android / iOS).
"""

import functools
import hashlib
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import webbrowser
from typing import Optional, Union
import flet as ft


def get_project_root() -> str:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return os.path.abspath(meipass)
        return os.path.abspath(os.path.dirname(sys.executable))
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def get_assets_dir() -> str:
    return os.path.join(get_project_root(), "assets")


def _is_dir_writable(directory: str) -> bool:
    try:
        os.makedirs(directory, exist_ok=True)
        probe = os.path.join(directory, f".write_probe_{os.getpid()}")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def get_app_data_dir() -> str:
    """
    Возвращает доступную для записи пользовательскую директорию данных:
    1. На Android / iOS / упакованных сборках Flet — FLET_APP_STORAGE_DATA.
    2. В замороженном Windows EXE (PyInstaller --onefile) — %LOCALAPPDATA%\\RedBookBelarus (не временный _MEIPASS).
    3. На десктопе в режиме разработки — корень проекта (если доступен для записи).
    4. Резервный путь — ~/.redbook_belarus или системный temp.
    """
    flet_data = os.environ.get("FLET_APP_STORAGE_DATA", "").strip()
    if flet_data and _is_dir_writable(flet_data):
        return os.path.abspath(flet_data)

    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app_data:
            win_data_dir = os.path.join(local_app_data, "RedBookBelarus")
            if _is_dir_writable(win_data_dir):
                return os.path.abspath(win_data_dir)
    else:
        proj_root = get_project_root()
        if _is_dir_writable(proj_root):
            return proj_root

    home_dir = os.path.join(os.path.expanduser("~"), ".redbook_belarus")
    if _is_dir_writable(home_dir):
        return home_dir

    fallback = os.path.join(tempfile.gettempdir(), "redbook_belarus_data")
    os.makedirs(fallback, exist_ok=True)
    return fallback


def _compute_file_fingerprint(file_path: str) -> str:
    size = os.path.getsize(file_path)
    h = hashlib.sha1()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return f"{size}-{h.hexdigest()[:16]}"


def resolve_writable_db_path(
    bundled_db: Optional[str] = None,
    target_dir: Optional[str] = None,
) -> str:
    """
    Возвращает путь к рабочей SQLite-базе redbook.db, гарантированно доступный для записи.
    Если приложение запущено в read-only окружении (.apk / .ipa / Program Files) или задан
    FLET_APP_STORAGE_DATA, копирует эталонную БД в пользовательское хранилище и при обновлении
    версии эталона переносит пользовательские таблицы (observations, bookmarks).
    """
    is_default_call = (bundled_db is None and target_dir is None)
    bundled_path = bundled_db or os.path.join(get_project_root(), "redbook.db")
    flet_data = os.environ.get("FLET_APP_STORAGE_DATA", "").strip()

    if is_default_call and not flet_data and not getattr(sys, "frozen", False) and _is_dir_writable(get_project_root()):
        return bundled_path

    dest_dir = target_dir or get_app_data_dir()
    os.makedirs(dest_dir, exist_ok=True)
    writable_db = os.path.join(dest_dir, "redbook.db")
    marker_path = os.path.join(dest_dir, "redbook.db.bundle_version")

    if not os.path.exists(bundled_path):
        return writable_db

    version_tag = _compute_file_fingerprint(bundled_path)

    if not os.path.exists(writable_db):
        try:
            shutil.copy2(bundled_path, writable_db)
            with open(marker_path, "w", encoding="utf-8") as mf:
                mf.write(version_tag)
        except OSError:
            pass
        return writable_db

    current_marker = ""
    if os.path.exists(marker_path):
        try:
            with open(marker_path, "r", encoding="utf-8") as mf:
                current_marker = mf.read().strip()
        except OSError:
            current_marker = ""

    if current_marker == version_tag:
        return writable_db

    tmp_new = os.path.join(dest_dir, "redbook.db.new")
    conn: Optional[sqlite3.Connection] = None
    try:
        shutil.copy2(bundled_path, tmp_new)
        conn = sqlite3.connect(tmp_new)
        conn.execute("ATTACH DATABASE ? AS old", (writable_db,))
        old_tables = {
            str(r[0])
            for r in conn.execute("SELECT name FROM old.sqlite_master WHERE type='table'").fetchall()
        }
        for table in ("observations", "bookmarks"):
            if table not in old_tables:
                continue
            new_cols = [str(r[1]) for r in conn.execute(f"PRAGMA main.table_info({table})").fetchall()]
            old_cols = {str(r[1]) for r in conn.execute(f"PRAGMA old.table_info({table})").fetchall()}
            common_cols = [c for c in new_cols if c in old_cols]
            if common_cols:
                cols_sql = ", ".join(f'"{c}"' for c in common_cols)
                conn.execute(
                    f"INSERT OR IGNORE INTO {table} ({cols_sql}) SELECT {cols_sql} FROM old.{table}"
                )
        conn.commit()
        conn.execute("DETACH DATABASE old")
        conn.close()
        conn = None
        os.replace(tmp_new, writable_db)
        with open(marker_path, "w", encoding="utf-8") as mf:
            mf.write(version_tag)
    except Exception:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        if os.path.exists(tmp_new):
            try:
                os.remove(tmp_new)
            except OSError:
                pass

    return writable_db


def get_temp_uploads_dir() -> str:
    """
    Директория для временных снимков ИИ-сканера (вне read-only папки assets/).
    """
    flet_temp = os.environ.get("FLET_APP_STORAGE_TEMP", "").strip()
    base = flet_temp if flet_temp else os.path.join(tempfile.gettempdir(), "redbook_belarus_uploads")
    os.makedirs(base, exist_ok=True)
    return base


def cleanup_temp_uploads(max_files: int = 25) -> None:
    """Ограничивает количество временных снимков сканера, удаляя самые старые."""
    try:
        temp_dir = get_temp_uploads_dir()
        entries = [
            os.path.join(temp_dir, name)
            for name in os.listdir(temp_dir)
            if os.path.isfile(os.path.join(temp_dir, name))
        ]
        if len(entries) <= max_files:
            return
        entries.sort(key=lambda p: os.path.getmtime(p))
        for old_path in entries[: len(entries) - max_files]:
            try:
                os.remove(old_path)
            except OSError:
                pass
    except OSError:
        pass


def get_observation_photos_dir() -> str:
    """Постоянная папка для прикреплённых фотографий полевого дневника."""
    photos_dir = os.path.join(get_app_data_dir(), "observation_photos")
    os.makedirs(photos_dir, exist_ok=True)
    return photos_dir


def load_image_src(path_or_url: Optional[str]) -> Union[str, bytes]:
    """
    Преобразует локальный путь вне assets/ в bytes для корректного рендера ft.Image
    одновременно на Desktop, в Web-режиме (--web) и на Android/iOS.
    Пути внутри assets ('/images/...') и URL оставляет строками.
    """
    if not path_or_url:
        return ""
    if (
        path_or_url.startswith("/")
        or path_or_url.startswith("http://")
        or path_or_url.startswith("https://")
        or path_or_url.startswith("data:")
    ):
        return path_or_url
    if os.path.exists(path_or_url):
        try:
            with open(path_or_url, "rb") as f:
                return f.read()
        except OSError:
            return path_or_url
    return path_or_url


@functools.lru_cache(maxsize=96)
def _cached_thumbnail_bytes(abs_path: str, mtime_ns: int, max_side: int) -> bytes:
    try:
        from PIL import Image

        with Image.open(abs_path) as img:
            rgb = img.convert("RGB")
            rgb.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=82, optimize=True)
            return buf.getvalue()
    except Exception:
        with open(abs_path, "rb") as f:
            return f.read()


def load_thumbnail_src(path_or_url: Optional[str], max_side: int = 180) -> Union[str, bytes]:
    """
    Возвращает компактные JPEG-байты миниатюры из LRU-кэша для локальных файлов вне assets/,
    чтобы не перечитывать многомегабайтные снимки с диска при каждой перерисовке списка.
    """
    if not path_or_url:
        return ""
    if (
        path_or_url.startswith("/")
        or path_or_url.startswith("http://")
        or path_or_url.startswith("https://")
        or path_or_url.startswith("data:")
    ):
        return path_or_url
    if os.path.exists(path_or_url):
        try:
            abs_p = os.path.abspath(path_or_url)
            st = os.stat(abs_p)
            return _cached_thumbnail_bytes(abs_p, st.st_mtime_ns, max_side)
        except OSError:
            return path_or_url
    return path_or_url


def is_native_desktop(page: Optional[ft.Page]) -> bool:
    """
    Возвращает True ТОЛЬКО если клиент запущен локально как нативное десктопное окно
    (не в браузере --web и не на Android / iOS). Защищает от вызова серверного ImageGrab.
    """
    if page is None:
        return False
    if getattr(page, "web", False):
        return False
    plat = getattr(page, "platform", None)
    if plat is not None:
        plat_name = str(getattr(plat, "value", plat)).lower()
        if "android" in plat_name or "ios" in plat_name:
            return False
    return sys.platform in ("win32", "darwin", "linux")


def is_mobile_native(page: Optional[ft.Page]) -> bool:
    """Возвращает True для нативного мобильного приложения (Android / iOS APK/IPA)."""
    if page is None or getattr(page, "web", False):
        return False
    plat = getattr(page, "platform", None)
    if plat is None:
        return False
    plat_name = str(getattr(plat, "value", plat)).lower()
    return ("android" in plat_name) or ("ios" in plat_name)


def open_target(target: str, page: Optional[ft.Page] = None) -> bool:
    """
    Универсальное и безопасное открытие локальных ресурсов (например, /map/index.html)
    и внешних ссылок в Desktop, Web и мобильных сборках Flet.
    """
    if not target:
        return False

    is_external = target.startswith("http://") or target.startswith("https://") or target.startswith("file://")
    if not is_external:
        clean_rel = target.lstrip("/\\").split("?", 1)[0]
        query_suffix = f"?{target.split('?', 1)[1]}" if "?" in target else ""
        file_path = os.path.join(get_assets_dir(), clean_rel)
        if os.path.exists(file_path):
            target_uri = f"file:///{file_path.replace(os.sep, '/')}{query_suffix}"
        else:
            target_uri = target
    else:
        target_uri = target

    is_web = bool(page and getattr(page, "web", False))
    is_mobile = is_mobile_native(page)

    if page and (is_web or is_mobile):
        try:
            launch_ref = target if (target.startswith("/") or target.startswith("http")) else target_uri
            launcher = getattr(page, "_redbook_url_launcher", None)
            if launcher is None:
                launcher = ft.UrlLauncher()
                try:
                    setattr(page, "_redbook_url_launcher", launcher)
                except Exception:
                    pass
            if hasattr(page, "run_task"):
                page.run_task(launcher.launch_url, launch_ref)
                return True
            import asyncio
            loop = asyncio.get_running_loop()
            loop.create_task(launcher.launch_url(launch_ref))
            return True
        except Exception as err:
            print(f"[open_target url_launcher error] {err}")
            return False

    try:
        webbrowser.open(target_uri)
        return True
    except Exception as err:
        print(f"[open_target desktop error] {err}")
        return False


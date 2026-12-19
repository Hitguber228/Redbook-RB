"""
Локальный HTTP/1.1 сервер для быстрой раздачи статических ресурсов из assets/
встроенному WebView на Android и iOS (с Keep-Alive, кэшированием и без листинга папок).
"""

import functools
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import threading
from typing import Optional

from ..utils import get_assets_dir


class _QuietHandler(SimpleHTTPRequestHandler):
    """HTTP/1.1 обработчик с кэшированием статики и запретом просмотра директорий."""

    protocol_version = "HTTP/1.1"

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "public, max-age=3600")
        super().end_headers()

    def list_directory(self, path: str):
        self.send_error(HTTPStatus.FORBIDDEN, "Directory listing is disabled")
        return None

    def log_message(self, format: str, *args) -> None:
        return


class LocalAssetServer:
    """Потокобезопасный синглтон локального сервера статических ассетов."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._port: Optional[int] = None

    def ensure_started(self) -> int:
        """Запускает сервер на свободном локальном порту 127.0.0.1 и возвращает порт."""
        with self._lock:
            if (
                self._server is not None
                and self._port is not None
                and self._thread is not None
                and self._thread.is_alive()
            ):
                return self._port

            assets_dir = get_assets_dir()
            handler = functools.partial(_QuietHandler, directory=assets_dir)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            port = int(server.server_address[1])

            thread = threading.Thread(
                target=server.serve_forever,
                name="RedbookLocalAssetServer",
                daemon=True,
            )
            thread.start()

            self._server = server
            self._thread = thread
            self._port = port
            return port

    def asset_url(self, rel_path_with_query: str) -> str:
        """Возвращает полный http://127.0.0.1:<port>/... URL для ресурса из assets/."""
        port = self.ensure_started()
        rel = rel_path_with_query.lstrip("/")
        return f"http://127.0.0.1:{port}/{rel}"


local_asset_server = LocalAssetServer()

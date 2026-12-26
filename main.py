import atexit
import flet as ft
from src.main import main
from src.services.desktop_map_host import desktop_map_host
from src.utils import get_assets_dir

if __name__ == "__main__":
    atexit.register(desktop_map_host.shutdown)
    try:
        ft.run(main, assets_dir=get_assets_dir())
    finally:
        desktop_map_host.shutdown()

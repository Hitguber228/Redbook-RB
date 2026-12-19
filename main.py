import flet as ft
from src.main import main
from src.utils import get_assets_dir

if __name__ == "__main__":
    ft.run(main, assets_dir=get_assets_dir())

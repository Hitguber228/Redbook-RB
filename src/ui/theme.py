import flet as ft
from typing import Dict, Any, List, Optional


class Radius:
    CARD = 20
    BANNER = 24
    BUTTON = 14
    CHIP = 999
    INPUT = 16
    PHOTO_INNER = 16
    PHOTO_PAGE = 20
    BADGE = 10
    NAV_INDICATOR = 16


class Fonts:
    SERIF = "Georgia"
    SANS = "Roboto"


LIGHT_TOKENS: Dict[str, Any] = {
    "bg_canvas": "#F3EFE6",
    "surface_card": "#FBF9F4",
    "surface_elevated": "#FFFFFF",
    "border_subtle": "#E2DBCB",
    "text_primary": "#1E2A25",
    "text_secondary": "#5F6B64",
    "primary": "#1F4D3A",
    "on_primary": "#F6F3EA",
    "primary_container": "#D5E5D9",
    "accent_crimson": "#9E2B3A",
    "accent_amber": "#C58A1B",
    "accent_slate": "#3F5E73",
    "accent_voice": "#5B84A0",
    "accent_earth": "#7A5A3C",
    "cat_i": "#9E2B3A",
    "cat_ii": "#C2571A",
    "cat_iii": "#C58A1B",
    "cat_iv": "#4F7A3A",
    "appbar_grad": ["#1F4D3A", "#2B5E4A"],
    "cert_bg": "#FBF6E9",
    "is_dark": False,
}

DARK_TOKENS: Dict[str, Any] = {
    "bg_canvas": "#12171A",
    "surface_card": "#1B2226",
    "surface_elevated": "#243037",
    "border_subtle": "#2E3A40",
    "text_primary": "#ECE8DD",
    "text_secondary": "#9AA8A3",
    "primary": "#6FBF9A",
    "on_primary": "#0B1F17",
    "primary_container": "#244636",
    "accent_crimson": "#E07A86",
    "accent_amber": "#E3B04B",
    "accent_slate": "#7FA6BF",
    "accent_voice": "#8DB4CE",
    "accent_earth": "#C19A72",
    "cat_i": "#E07A86",
    "cat_ii": "#E8925A",
    "cat_iii": "#E3B04B",
    "cat_iv": "#8DBF6E",
    "appbar_grad": ["#1B2226", "#1F2D2B"],
    "cert_bg": "#1D2427",
    "is_dark": True,
}


def get_tokens(is_dark: bool = False) -> Dict[str, Any]:
    return DARK_TOKENS if is_dark else LIGHT_TOKENS


def get_card_shadow(is_dark: bool = False, hovered: bool = False) -> List[ft.BoxShadow]:
    if is_dark:
        return [
            ft.BoxShadow(
                spread_radius=0,
                blur_radius=24 if hovered else 20,
                offset=ft.Offset(0, 10 if hovered else 8),
                color=ft.Colors.with_opacity(0.45 if hovered else 0.35, "#000000"),
            )
        ]
    if hovered:
        return [
            ft.BoxShadow(
                spread_radius=0,
                blur_radius=4,
                offset=ft.Offset(0, 2),
                color=ft.Colors.with_opacity(0.08, "#3A2E1A"),
            ),
            ft.BoxShadow(
                spread_radius=0,
                blur_radius=28,
                offset=ft.Offset(0, 12),
                color=ft.Colors.with_opacity(0.14, "#3A2E1A"),
            ),
        ]
    return [
        ft.BoxShadow(
            spread_radius=0,
            blur_radius=2,
            offset=ft.Offset(0, 1),
            color=ft.Colors.with_opacity(0.06, "#3A2E1A"),
        ),
        ft.BoxShadow(
            spread_radius=0,
            blur_radius=16,
            offset=ft.Offset(0, 6),
            color=ft.Colors.with_opacity(0.08, "#3A2E1A"),
        ),
    ]


def get_card_border(
    is_dark: bool = False,
    hovered: bool = False,
    accent_color: Optional[str] = None,
) -> Optional[ft.Border]:
    tokens = get_tokens(is_dark)
    if hovered and accent_color:
        return ft.Border.all(1.5, accent_color)
    if is_dark:
        return ft.Border.all(1, tokens["border_subtle"])
    return None


class AppColors:
    # Обратная совместимость + обновлённая природная палитра полевого атласа
    PRIMARY = LIGHT_TOKENS["primary"]
    PRIMARY_LIGHT = "#2B5E4A"
    PRIMARY_CONTAINER = LIGHT_TOKENS["primary_container"]
    SECONDARY = "#B7E4C7"

    # Фоны
    BG_LIGHT = LIGHT_TOKENS["bg_canvas"]
    BG_DARK = DARK_TOKENS["bg_canvas"]
    SURFACE_LIGHT = LIGHT_TOKENS["surface_card"]
    SURFACE_DARK = DARK_TOKENS["surface_card"]

    # Текст
    TEXT_MAIN_LIGHT = LIGHT_TOKENS["text_primary"]
    TEXT_MUTED_LIGHT = LIGHT_TOKENS["text_secondary"]
    TEXT_MAIN_DARK = DARK_TOKENS["text_primary"]
    TEXT_MUTED_DARK = DARK_TOKENS["text_secondary"]

    # Акценты
    CRIMSON = LIGHT_TOKENS["accent_crimson"]
    AMBER = LIGHT_TOKENS["accent_amber"]
    SLATE = LIGHT_TOKENS["accent_slate"]
    EARTH = LIGHT_TOKENS["accent_earth"]

    # Официальные охранные категории Красной книги РБ
    CAT_I = LIGHT_TOKENS["cat_i"]
    CAT_II = LIGHT_TOKENS["cat_ii"]
    CAT_III = LIGHT_TOKENS["cat_iii"]
    CAT_IV = LIGHT_TOKENS["cat_iv"]

    BORDER_COLOR = LIGHT_TOKENS["border_subtle"]


def get_category_color(cat: str, is_dark: bool = False) -> str:
    tokens = get_tokens(is_dark)
    mapping = {
        "I": tokens["cat_i"],
        "II": tokens["cat_ii"],
        "III": tokens["cat_iii"],
        "IV": tokens["cat_iv"],
    }
    return mapping.get(cat, tokens["primary"])


def get_category_label(cat: str, lang: str = "ru") -> str:
    if lang == "be":
        labels = {
            "I": "I Катэгорыя (На мяжы знікнення)",
            "II": "II Катэгорыя (Знікаючыя)",
            "III": "III Катэгорыя (Уразлівыя)",
            "IV": "IV Катэгорыя (Пад кантролем)",
        }
    else:
        labels = {
            "I": "I Категория (На грани исчезновения)",
            "II": "II Категория (Исчезающие)",
            "III": "III Категория (Уязвимые)",
            "IV": "IV Категория (Требующие контроля)",
        }
    return labels.get(cat, f"Категория {cat}")

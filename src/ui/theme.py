import flet as ft
from typing import Dict, Any, List, Optional


class Radius:
    PHOTO = 4
    CHIP = 6
    BUTTON = 10
    INPUT = 10
    ANSWER = 10
    CARD = 12
    PANEL = 20
    BANNER = 20
    NAV_INDICATOR = 16


class Fonts:
    SERIF = "Literata"
    SANS = "Golos Text"


LIGHT_TOKENS: Dict[str, Any] = {
    "bg_canvas": "#E4E9E0",
    "surface_card": "#F4F6F0",
    "surface_elevated": "#FAFBF5",
    "border_subtle": "#CBD3C6",
    "input_fill": "#FAFBF5",
    "input_border": "#B9C4B4",
    "input_border_hover": "#97A596",
    "text_primary": "#16201C",
    "text_secondary": "#55645C",
    "primary": "#1C4234",
    "on_primary": "#EEF3EA",
    "primary_container": "#CFDFD3",
    "accent_crimson": "#A8243A",
    "accent_amber": "#B7791F",
    "accent_slate": "#35596B",
    "accent_voice": "#5E8599",
    "accent_earth": "#6F5A45",
    "warn_bg": "#F4E9CF",
    "warn_border": "#B7791F",
    "warn_text": "#5A3C07",
    "conf_high": "#3F6A2E",
    "conf_mid": "#8F5A0E",
    "conf_low": "#A8243A",
    "cat_i": "#A8243A",
    "cat_ii": "#B04A12",
    "cat_iii": "#8F5A0E",
    "cat_iv": "#3F6A2E",
    "cat_i_tint": "#F0DCDD",
    "cat_ii_tint": "#F2E0D2",
    "cat_iii_tint": "#F0E7D3",
    "cat_iv_tint": "#E0EBD8",
    "cat_i_ontint": "#7E1B2C",
    "cat_ii_ontint": "#8A3A0D",
    "cat_iii_ontint": "#7A4F0E",
    "cat_iv_ontint": "#2F5A1F",
    "appbar_bg": "#1C4234",
    "cert_bg": "#F5F2E8",
    "map_bg": "#DDE3D8",
    "is_dark": False,
}

DARK_TOKENS: Dict[str, Any] = {
    "bg_canvas": "#0F1613",
    "surface_card": "#172019",
    "surface_elevated": "#1F2A23",
    "border_subtle": "#2B3830",
    "input_fill": "#1F2A23",
    "input_border": "#3A4A40",
    "input_border_hover": "#52665A",
    "text_primary": "#E3E8E0",
    "text_secondary": "#9BAAA1",
    "primary": "#7CC4A4",
    "on_primary": "#0A1A13",
    "primary_container": "#234637",
    "accent_crimson": "#E4808F",
    "accent_amber": "#E2AE55",
    "accent_slate": "#86AFC2",
    "accent_voice": "#A8C6D6",
    "accent_earth": "#BFA68A",
    "warn_bg": "#2B2414",
    "warn_border": "#E2AE55",
    "warn_text": "#F0D9A6",
    "conf_high": "#8DBF6E",
    "conf_mid": "#E2AE55",
    "conf_low": "#E4808F",
    "cat_i": "#E4808F",
    "cat_ii": "#E8925A",
    "cat_iii": "#E2AE55",
    "cat_iv": "#8DBF6E",
    "cat_i_tint": "#2E1A1E",
    "cat_ii_tint": "#2E2118",
    "cat_iii_tint": "#2B2416",
    "cat_iv_tint": "#1D2B1A",
    "cat_i_ontint": "#F2A3AD",
    "cat_ii_ontint": "#F2B089",
    "cat_iii_ontint": "#EDC77E",
    "cat_iv_ontint": "#B3DB98",
    "appbar_bg": "#172019",
    "cert_bg": "#172019",
    "map_bg": "#141C19",
    "is_dark": True,
}


def get_tokens(is_dark: bool = False) -> Dict[str, Any]:
    return DARK_TOKENS if is_dark else LIGHT_TOKENS


def get_elevated_shadow(is_dark: bool = False) -> List[ft.BoxShadow]:
    """Тень только для приподнятых элементов: панелей карты, модалок, поля ввода, FAB."""
    if is_dark:
        return [
            ft.BoxShadow(
                spread_radius=0,
                blur_radius=24,
                offset=ft.Offset(0, 10),
                color=ft.Colors.with_opacity(0.40, "#000000"),
            )
        ]
    return [
        ft.BoxShadow(
            spread_radius=0,
            blur_radius=3,
            offset=ft.Offset(0, 1),
            color=ft.Colors.with_opacity(0.08, "#16201C"),
        ),
        ft.BoxShadow(
            spread_radius=0,
            blur_radius=24,
            offset=ft.Offset(0, 10),
            color=ft.Colors.with_opacity(0.12, "#16201C"),
        ),
    ]


def get_card_shadow(is_dark: bool = False, hovered: bool = False) -> Optional[List[ft.BoxShadow]]:
    """В v2 карточки плоские: без тени в покое и без подъёма при hover."""
    return None


def get_card_border(
    is_dark: bool = False,
    hovered: bool = False,
    accent_color: Optional[str] = None,
) -> ft.Border:
    tokens = get_tokens(is_dark)
    if hovered:
        return ft.Border.all(1, ft.Colors.with_opacity(0.45, tokens["primary"]))
    return ft.Border.all(1, tokens["border_subtle"])


class AppColors:
    PRIMARY = LIGHT_TOKENS["primary"]
    PRIMARY_LIGHT = "#2B5E4A"
    PRIMARY_CONTAINER = LIGHT_TOKENS["primary_container"]
    SECONDARY = "#CFDFD3"

    BG_LIGHT = LIGHT_TOKENS["bg_canvas"]
    BG_DARK = DARK_TOKENS["bg_canvas"]
    SURFACE_LIGHT = LIGHT_TOKENS["surface_card"]
    SURFACE_DARK = DARK_TOKENS["surface_card"]

    TEXT_MAIN_LIGHT = LIGHT_TOKENS["text_primary"]
    TEXT_MUTED_LIGHT = LIGHT_TOKENS["text_secondary"]
    TEXT_MAIN_DARK = DARK_TOKENS["text_primary"]
    TEXT_MUTED_DARK = DARK_TOKENS["text_secondary"]

    CRIMSON = LIGHT_TOKENS["accent_crimson"]
    AMBER = LIGHT_TOKENS["accent_amber"]
    SLATE = LIGHT_TOKENS["accent_slate"]
    EARTH = LIGHT_TOKENS["accent_earth"]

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


def get_category_style(cat: str, is_dark: bool = False) -> Dict[str, str]:
    tokens = get_tokens(is_dark)
    key_map = {"I": "cat_i", "II": "cat_ii", "III": "cat_iii", "IV": "cat_iv"}
    k = key_map.get(cat)
    if not k:
        return {
            "solid": tokens["primary"],
            "tint": tokens["primary_container"],
            "on_tint": tokens["primary"],
            "on_solid": tokens["on_primary"],
        }
    return {
        "solid": tokens[k],
        "tint": tokens[f"{k}_tint"],
        "on_tint": tokens[f"{k}_ontint"],
        "on_solid": "#0F1613" if is_dark else "#FFFFFF",
    }


def get_category_label(cat: str, lang: str = "ru") -> str:
    if lang == "be":
        labels = {
            "I": "Катэгорыя I: на мяжы знікнення",
            "II": "Катэгорыя II: знікаючы від",
            "III": "Катэгорыя III: уразлівы від",
            "IV": "Катэгорыя IV: патрабуе кантролю",
        }
    else:
        labels = {
            "I": "Категория I: на грани исчезновения",
            "II": "Категория II: исчезающий вид",
            "III": "Категория III: уязвимый вид",
            "IV": "Категория IV: требует контроля",
        }
    return labels.get(cat, f"Категория {cat}")

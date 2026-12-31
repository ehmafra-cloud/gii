"""Cores de cada tema."""

from typing import Literal

ThemeName = Literal["dark", "light"]

PALETTES: dict[ThemeName, dict[str, str]] = {
    "dark": {
        "background": "#0E1A24",
        "surface": "#15242F",
        "text": "#E8EEF2",
        "accent": "#2EC4B6",
        "alert": "#F2B134",
        "error": "#F0777A",
        "info": "#6FA8DC",
    },
    "light": {
        "background": "#F7FAFB",
        "surface": "#FFFFFF",
        "text": "#14212B",
        "accent": "#0B7A70",
        "alert": "#8A5A00",
        "error": "#B3262B",
        "info": "#1F5FA8",
    },
}

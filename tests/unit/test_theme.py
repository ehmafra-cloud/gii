import tomllib
from pathlib import Path

import pytest

from gii.ui.theme import PALETTES, plotly_template

CONFIG = tomllib.loads(
    (Path(__file__).resolve().parents[2] / ".streamlit" / "config.toml").read_text("utf-8")
)
SAME_COLOR = {
    "backgroundColor": "background",
    "secondaryBackgroundColor": "surface",
    "textColor": "text",
    "primaryColor": "accent",
    "greenTextColor": "accent",
    "orangeTextColor": "alert",
    "yellowTextColor": "alert",
    "redTextColor": "error",
    "blueTextColor": "info",
}


def luminance(color: str) -> float:
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear, strict=True))


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_palette_matches_config_and_is_readable(theme):
    colors = PALETTES[theme]
    for option, name in SAME_COLOR.items():
        assert CONFIG["theme"][theme][option] == colors[name], option
    for name in ("text", "accent", "alert", "error", "info"):
        for behind in ("background", "surface"):
            low, high = sorted((luminance(colors[name]), luminance(colors[behind])))
            assert (high + 0.05) / (low + 0.05) >= 4.5, (name, behind)
    layout = plotly_template(theme).layout
    assert layout.font.color == colors["text"]
    assert layout.xaxis.automargin and layout.yaxis.automargin


def test_first_run_does_not_stop_to_ask_for_an_email():
    assert CONFIG["server"]["showEmailPrompt"] is False

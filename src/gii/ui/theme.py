"""Cores da seção 7.1 e o modelo de gráfico de cada tema."""

from typing import Literal

import streamlit as st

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


def current_theme() -> ThemeName:
    """Tema em uso na tela. Sem essa informação, vale o claro."""
    return "dark" if st.context.theme.type == "dark" else "light"


def plotly_template(theme: ThemeName):
    """Modelo Plotly do tema. Usar com `fig.update_layout(template=...)`."""
    import plotly.graph_objects as go  # só carrega quando há gráfico

    colors = PALETTES[theme]
    axis = {"gridcolor": colors["surface"], "linecolor": colors["text"], "zeroline": False}
    axis["automargin"] = True  # sem isto, os números do eixo saem cortados
    return go.layout.Template(
        layout={
            "paper_bgcolor": colors["background"],
            "plot_bgcolor": colors["background"],
            "font": {"color": colors["text"]},
            "colorway": [colors[name] for name in ("accent", "info", "alert", "error")],
            "xaxis": axis,
            "yaxis": axis,
        }
    )

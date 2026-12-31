"""Tela Juros do Brasil: Selic, Focus e curva aproximada do Tesouro Direto (E10)."""

import pandas as pd
import streamlit as st

from gii.calc.curve_br import BONDS, LABEL, curve_points, curve_table
from gii.core.clock import to_local
from gii.core.text import number
from gii.data.asof import asof_series, current_row, latest_by_prefix
from gii.data.db import open_db
from gii.ui.components import (
    credit,
    database_or_notice,
    explain_box,
    kpi_card,
    kpi_grid,
    line_figure,
    missing_data,
    open_context,
    run_view,
    series_points,
    time_travel_bar,
)


def render() -> None:
    context = open_context()
    st.title("Juros do Brasil")
    st.markdown("Onde a Selic está, para onde o mercado acha que vai e quanto pagam os títulos.")
    known_at = time_travel_bar(context)
    path = database_or_notice(context, ["bcb_sgs", "tesouro_direto"])
    if path:
        show(context, path, known_at)
    explain_box(
        "A meta Selic, as medianas do Focus e uma curva de juros montada com o Tesouro Direto.",
        "A curva liga por retas as taxas de compra dos títulos sem juros semestrais, no dia mais "
        "recente. A inflação implícita iguala o prefixado ao IPCA+.",
        "Banco Central (SGS e Focus) e Tesouro Direto, capturados pelo GII.",
        f"{LABEL}. As taxas incluem o custo do Tesouro Direto, e a inflação implícita inclui "
        "prêmio de risco: não é uma previsão.",
    )


def show(context, path, known_at) -> None:
    today = to_local(known_at).date()
    with open_db(path) as con:
        selic = current_row(asof_series(con, "bcb_sgs:432", known_at), known_at)
        history = series_points(con, "bcb_sgs:432", known_at)
        focus = {
            year: series_points(con, f"bcb_focus:selic:{year}:mediana", known_at)
            for year in (today.year, today.year + 1, today.year + 2)
        }
        points = {
            name: curve_points(
                latest_by_prefix(con, f"tesouro_direto:{slug}:", ":taxa_compra", known_at), today
            )
            for name, slug in BONDS.items()
        }
    columns = kpi_grid()
    with columns[0]:
        kpi_card("Meta Selic", f"{number(selic['value'])}%" if selic is not None else "sem dado")
    for column, (year, values) in zip(columns[1:], focus.items(), strict=True):
        with column:
            text = f"{number(values.iloc[-1])}%" if len(values) else "sem dado"
            kpi_card(f"Focus: Selic no fim de {year}", text)
    if len(history):
        st.subheader("Meta Selic")
        recent = history[history.index >= pd.Timestamp(today) - pd.DateOffset(years=10)]
        st.plotly_chart(line_figure({"Meta Selic": recent}, "% ao ano"), theme=None)

    st.subheader("Curva de juros")
    st.caption(LABEL)
    if len(points["prefixado"]) < 2 and len(points["ipca"]) < 2:
        missing_data(context, "tesouro_direto")
    else:
        names = {"prefixado": "Prefixado (% ao ano)", "ipca": "IPCA+ (% ao ano, além do IPCA)"}
        lines = {
            names[k]: pd.Series([r for _, r in p], index=[y for y, _ in p])
            for k, p in points.items()
            if p
        }
        figure = line_figure(lines, "% ao ano", dates="")
        figure.update_traces(mode="lines+markers")
        figure.update_xaxes(title="anos até o vencimento")
        st.plotly_chart(figure, theme=None)

        def cell(value) -> str:
            return "sem título" if value is None else f"{number(value)}%"

        st.dataframe(
            [
                {
                    "Prazo": f"{r['anos']} ano" + ("s" if r["anos"] > 1 else ""),
                    "Prefixado": cell(r["prefixado"]),
                    "IPCA+": cell(r["ipca"]),
                    "Inflação implícita": cell(r["implicita"]),
                }
                for r in curve_table(points["prefixado"], points["ipca"])
            ],
            hide_index=True,
        )
    credit(context, "bcb_sgs", "bcb_focus", "tesouro_direto")


run_view("Juros do Brasil", render)

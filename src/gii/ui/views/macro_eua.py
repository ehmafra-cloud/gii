"""Tela Macro EUA: inflação, atividade e juros (E11)."""

import pandas as pd
import streamlit as st

from gii.core.clock import to_local
from gii.core.text import number, signed
from gii.data.asof import list_all_vintages
from gii.data.db import open_db
from gii.sources.usa import TREASURY_YEARS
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

SOURCES = ["bls", "fed_board", "philly_rtdsm", "bea"]
OFFICIAL = "A fonte publica as versões de cada época"
OWN = "Só as versões que o GII capturou"


def year_change(values: pd.Series) -> pd.Series:
    """Variação em 12 meses. Mês que falta não é estimado."""
    before = values.copy()
    before.index = before.index + pd.DateOffset(years=1)
    return ((values / before.reindex(values.index) - 1) * 100).dropna()


def render() -> None:
    context = open_context()
    st.title("Macro EUA")
    st.markdown("Inflação, emprego, atividade e juros dos Estados Unidos.")
    known_at = time_travel_bar(context)
    path = database_or_notice(context, SOURCES[:3])
    if path:
        show(context, path, known_at)
    explain_box(
        "Os principais números da economia dos EUA, como o GII os conhecia na data escolhida.",
        "A inflação em 12 meses é calculada pelo GII a partir do índice sem ajuste sazonal. A "
        "curva liga os prazos publicados pelo Federal Reserve.",
        "BLS, Federal Reserve Board e Fed da Filadélfia, sem cadastro. O BEA só entra se você "
        "tiver uma chave.",
        "Só o Fed da Filadélfia publica as versões antigas dos números. A base de preços do PIB "
        "real muda entre versões, e os níveis de épocas diferentes não se comparam.",
    )


def show(context, path, known_at) -> None:
    today = pd.Timestamp(to_local(known_at).date())
    with open_db(path) as con:

        def read(series_id):
            return series_points(con, series_id, known_at)

        cpi, core = read("bls:CUUR0000SA0"), read("bls:CUUR0000SA0L1E")
        jobless, jobs = read("bls:LNS14000000"), read("bls:CES0000000001")
        treasury = {name: read(f"fed_board:{name}") for name in TREASURY_YEARS}
        bea = read("bea:t10101-1")
        vintages = list_all_vintages(con, "philly_rtdsm:routput", known_at)

    st.header("Inflação e emprego")
    st.caption(OWN)
    if cpi.empty:
        missing_data(context, "bls")
    else:
        annual, annual_core = year_change(cpi), year_change(core)
        columns = kpi_grid()
        for column, (title, values, form) in zip(
            columns,
            (
                ("Inflação em 12 meses", annual, lambda v: f"{number(v)}%"),
                ("Sem alimentos e energia", annual_core, lambda v: f"{number(v)}%"),
                ("Desemprego", jobless, lambda v: f"{number(v, 1)}%"),
                ("Vagas criadas no mês", jobs.diff().dropna(), lambda v: f"{signed(v, 0)} mil"),
            ),
            strict=True,
        ):
            with column:
                text = form(values.iloc[-1]) if len(values) else "sem dado"
                kpi_card(title, text, ajuda=f"{values.index[-1]:%m/%Y}" if len(values) else "")
        lines = {"Cheia": annual, "Sem alimentos e energia": annual_core}
        st.plotly_chart(
            line_figure({k: v for k, v in lines.items() if len(v)}, "% em 12 meses"), theme=None
        )
        credit(context, "bls")
        st.caption(f"Dados consultados até {context.when(known_at)}.")

    st.header("Juros")
    st.caption(OWN)
    ten = treasury["RIFLGFCY10"]
    if ten.empty:
        missing_data(context, "fed_board")
    else:
        day = ten.index[-1]
        curve = pd.Series(
            {TREASURY_YEARS[n]: v.loc[day] for n, v in treasury.items() if day in v.index}
        )
        two = treasury["RIFLGFCY02"]
        columns = st.columns(3)
        with columns[0]:
            kpi_card("10 anos", f"{number(ten.iloc[-1])}%", ajuda=f"{day:%d/%m/%Y}")
        with columns[1]:
            kpi_card("2 anos", f"{number(two.iloc[-1])}%" if len(two) else "sem dado")
        with columns[2]:
            gap = f"{signed(ten.iloc[-1] - two.iloc[-1])} p.p." if len(two) else "sem dado"
            kpi_card("Diferença, 10 menos 2 anos", gap, ajuda="Negativa: curva invertida.")
        figure = line_figure({f"Curva em {day:%d/%m/%Y}": curve}, "% ao ano", dates="")
        figure.update_traces(mode="lines+markers")
        figure.update_xaxes(title="prazo em anos")
        st.plotly_chart(figure, theme=None)
        since = today - pd.DateOffset(years=5)
        history = {"10 anos": ten[ten.index >= since], "2 anos": two[two.index >= since]}
        st.plotly_chart(line_figure(history, "% ao ano"), theme=None)
        credit(context, "fed_board")

    st.header("Atividade")
    if len(bea):
        kpi_card("PIB no trimestre, anualizado", f"{signed(bea.iloc[-1], 1)}%")
        credit(context, "bea")
    st.markdown("**PIB real: como o número de um trimestre mudou**")
    st.caption(OFFICIAL)
    if vintages.empty:
        missing_data(context, "philly_rtdsm")
        return
    growth = vintage_growth(vintages)
    periods = sorted(growth["valid_start"].unique(), reverse=True)[:40]
    chosen = st.selectbox(
        "Trimestre",
        periods,
        format_func=lambda d: f"{pd.Timestamp(d).quarter}º trimestre de {pd.Timestamp(d).year}",
        key="trimestre",
    )
    versions = growth[growth["valid_start"] == chosen]
    st.dataframe(
        [
            {
                "Publicado até": f"{r.published_at:%m/%Y}",
                "Variação anualizada": f"{signed(r.growth, 1)}%",
            }
            for r in versions.itertuples()
        ],
        hide_index=True,
    )
    credit(context, "philly_rtdsm")


def vintage_growth(vintages: pd.DataFrame) -> pd.DataFrame:
    """Variação anualizada contra o trimestre anterior, sempre dentro da MESMA versão."""
    data = vintages.sort_values(["published_at", "valid_start"])
    grouped = data.groupby("published_at")
    previous, day = grouped["value"].shift(), grouped["valid_start"].shift()
    data["growth"] = ((data["value"] / previous) ** 4 - 1) * 100
    near = (data["valid_start"] - day).dt.days <= 93
    data = data[near].dropna(subset=["growth"])
    shown = data["growth"].round(1)
    same = data.assign(shown=shown).groupby("valid_start")["shown"].shift() == shown
    return data[~same].sort_values(["valid_start", "published_at"])


run_view("Macro EUA", render)

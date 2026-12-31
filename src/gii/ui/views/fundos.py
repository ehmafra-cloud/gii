"""Tela Fundos: captação líquida por classe (E10)."""

from datetime import timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from gii.calc.funds import last_days, net_flow, split_flows
from gii.core.clock import to_local
from gii.core.text import fixed, signed
from gii.data.asof import asof_fund_flows, captures_stamp
from gii.data.db import open_db
from gii.ui.components import (
    credit,
    database_or_notice,
    explain_box,
    line_figure,
    missing_data,
    open_context,
    run_view,
    time_travel_bar,
)

DAYS = 400
PERIODS = {"5 pregões": 5, "21 pregões": 21, "63 pregões": 63, "252 pregões": 252}


@st.cache_data(show_spinner="Somando os fundos...", max_entries=10)
def read_flows(path: str, since, known_at, stamp: str) -> pd.DataFrame:
    """`stamp` muda quando o banco lê algo novo, e o cache se refaz."""
    with open_db(Path(path)) as con:
        return asof_fund_flows(con, since, known_at)


def render() -> None:
    context = open_context()
    st.title("Fundos")
    st.markdown("Para que classes de fundos o dinheiro está indo.")
    known_at = time_travel_bar(context)
    path = database_or_notice(context, ["cvm_informe_diario", "cvm_cadastro"])
    if path:
        with open_db(path) as con:
            stamp = captures_stamp(con)
        day = to_local(known_at).date()
        is_today = day == to_local(context.clock.now()).date()
        # Hoje, a hora muda a cada clique: arredonda para o cache servir.
        rounded = known_at if not is_today else known_at.replace(minute=59, second=59)
        show(context, read_flows(str(path), day - timedelta(days=DAYS), rounded, stamp))
    explain_box(
        "Quanto entrou menos quanto saiu de cada classe de fundos.",
        "Captação menos resgate, dividido pelo patrimônio do dia anterior, somados por classe. "
        "Fundos de cotas ficam fora da soma, para não contar o mesmo dinheiro duas vezes.",
        "Informe diário e cadastro da CVM, capturados toda semana.",
        "Os dias mais recentes ainda estão incompletos, porque os fundos entregam com atraso. "
        "Captação não diz por que o dinheiro se moveu.",
    )


def show(context, raw: pd.DataFrame) -> None:
    flows, coverage = split_flows(raw)
    if flows.empty:
        missing_data(context, "cvm_informe_diario" if raw.empty else "cvm_cadastro")
        return
    table = net_flow(flows)
    st.caption(
        f"Dados até {table['ref_date'].max():%d/%m/%Y}. Do patrimônio desse dia, "
        f"{fixed(coverage['classificado'] * 100, 1)}% está nas classes abaixo, "
        f"{fixed(coverage['cotas'] * 100, 1)}% é de fundos de cotas, fora da soma, e "
        f"{fixed(coverage['sem_classe'] * 100, 1)}% não tem classificação no cadastro."
    )
    chosen = st.radio("Período", list(PERIODS), index=1, horizontal=True, key="periodo_fundos")
    summary = last_days(table, PERIODS[chosen])
    st.dataframe(
        [
            {
                "Classe": r.fund_class,
                "Captação líquida (R$ milhões)": signed(r.net / 1e6, 1),
                "% do patrimônio": f"{signed(r.share * 100)}%",
            }
            for r in summary.itertuples()
        ],
        hide_index=True,
    )
    st.subheader("Captação acumulada")
    options = list(summary["fund_class"])
    biggest = list(summary.reindex(summary["net"].abs().sort_values().index[::-1])["fund_class"])
    picked = st.multiselect("Classes", options, default=biggest[:3], key="classes_fundos")
    lines = {}
    dates = sorted(table["ref_date"].unique())[-PERIODS[chosen] :]
    for name in picked:
        part = table[(table["fund_class"] == name) & table["ref_date"].isin(dates)]
        lines[name] = part.set_index("ref_date")["net"].cumsum() / 1e9
    if lines:
        st.plotly_chart(line_figure(lines, "R$ bilhões", dates="%d/%m/%Y"), theme=None)
    credit(context, "cvm_informe_diario", "cvm_cadastro")


run_view("Fundos", render)

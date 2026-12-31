"""Tela Posicionamento: futuros por categoria de participante (E11)."""

from datetime import timedelta

import streamlit as st

from gii.core.clock import to_local
from gii.core.text import fixed, signed
from gii.data.asof import asof_series
from gii.data.db import from_db, open_db
from gii.data.state import moment
from gii.sources.usa import COT_MARKETS
from gii.ui.components import (
    credit,
    database_or_notice,
    explain_box,
    kpi_card,
    line_figure,
    missing_data,
    open_context,
    run_view,
    series_points,
    time_travel_bar,
)
from gii.ui.theme import PALETTES, current_theme

GROUP_NAMES = {
    "alavancados": "Fundos alavancados",
    "gestoras": "Gestoras",
    "bancos": "Bancos e corretoras",
}


def render() -> None:
    context = open_context()
    st.title("Posicionamento")
    st.markdown("Quem está comprado e quem está vendido em futuros nos Estados Unidos.")
    known_at = time_travel_bar(context)
    path = database_or_notice(context, ["cftc_cot"])
    if path:
        show(context, path, known_at)
    explain_box(
        "A posição líquida de cada grupo: contratos comprados menos vendidos.",
        "A posição é dividida pelo total de contratos em aberto. O percentil diz em quantas "
        "semanas do histórico ela esteve igual ou abaixo da atual.",
        "Relatório de futuros financeiros da CFTC, só futuros.",
        "Os números são de terça-feira e costumam sair na sexta: nunca são de hoje. A CFTC pode "
        "mudar um participante de grupo, o que cria saltos sem negociação.",
    )


def show(context, path, known_at) -> None:
    left, right = st.columns(2)
    market = left.selectbox("Contrato", list(COT_MARKETS), format_func=COT_MARKETS.get)
    group = right.selectbox("Grupo", list(GROUP_NAMES), format_func=GROUP_NAMES.get)
    prefix = f"cftc_cot:{market.lower()}"
    with open_db(path) as con:
        net = series_points(con, f"{prefix}:{group}", known_at)
        total = series_points(con, f"{prefix}:total", known_at)
        raw = asof_series(con, f"{prefix}:{group}", known_at)
    share = (net / total.reindex(net.index) * 100).dropna()
    if share.empty:
        missing_data(context, "cftc_cot")
        return
    day = share.index[-1].date()
    captured = from_db(raw["available_at"].iloc[-1].to_pydatetime())
    columns = st.columns(3)
    with columns[0]:
        kpi_card(
            "Posição líquida",
            f"{signed(share.iloc[-1], 1)}%",
            ajuda="Em % do total de contratos em aberto.",
        )
    with columns[1]:
        change = share.iloc[-1] - share.iloc[-2] if len(share) > 1 else None
        text = "sem dado" if change is None else f"{signed(change, 1)} p.p."
        kpi_card("Variação na semana", text)
    with columns[2]:
        rank = (share <= share.iloc[-1]).mean() * 100
        kpi_card("Percentil do histórico", f"{fixed(rank, 0)}%", ajuda=f"{len(share)} semanas.")
    st.markdown(
        f"**Data de referência:** {day:%d/%m/%Y}. **Divulgação prevista:** "
        f"{day + timedelta(days=3):%d/%m/%Y}. **Conhecido pelo GII em:** {context.when(captured)}."
    )
    figure = line_figure({GROUP_NAMES[group]: share}, "% dos contratos em aberto")
    breaks = [r for r in context.state.read("rupturas") if moment(r) <= known_at]
    for item in breaks:
        if item["contrato"] in (market, "todos"):
            figure.add_vline(x=item["data"], line_dash="dash", annotation_text=item["motivo"])
    figure.add_hline(y=0, line_width=1, line_color=PALETTES[current_theme()]["text"])
    st.plotly_chart(figure, theme=None)
    credit(context, "cftc_cot")

    with st.expander("Anotar um aviso de reclassificação da CFTC"):
        st.markdown(
            "Se a CFTC avisar que mudou participantes de grupo, anote aqui. A marca aparece no "
            "gráfico."
        )
        with st.form("ruptura", border=False, clear_on_submit=True):
            when = st.date_input(
                "Data", value=to_local(context.clock.now()).date(), format="DD/MM/YYYY"
            )
            scope = st.radio(
                "Vale para", [market, "todos"], horizontal=True, format_func=_scope_name
            )
            reason = st.text_input("Motivo, com o endereço do aviso")
            if st.form_submit_button("Anotar"):
                if reason.strip():
                    context.state.append(
                        "rupturas",
                        {"data": when.isoformat(), "contrato": scope, "motivo": reason.strip()},
                    )
                    st.success("Anotado. Recarregue para ver no gráfico.")
                else:
                    st.warning("Escreva o motivo.")
        if breaks:
            st.dataframe(
                [
                    {
                        "Data": b["data"],
                        "Vale para": _scope_name(b["contrato"]),
                        "Motivo": b["motivo"],
                    }
                    for b in breaks
                ],
                hide_index=True,
            )


def _scope_name(code: str) -> str:
    return "Todos os contratos" if code == "todos" else COT_MARKETS.get(code, code)


run_view("Posicionamento", render)

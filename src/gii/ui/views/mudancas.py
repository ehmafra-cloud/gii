"""Tela O que mudou: movimentos fora do padrão, amplitude e divergências (E12)."""

import pandas as pd
import streamlit as st

from gii.calc.risk import after_last_break
from gii.core.clock import to_local
from gii.core.text import fixed
from gii.data.db import database_path, open_db
from gii.detect.breadth import weekly_breadth
from gii.detect.changes import Detection, detect_changes
from gii.detect.divergence import MARKETS, detect_divergence
from gii.portfolio.loader import read_version, version_on
from gii.report.bulletin import WATCHED
from gii.sources.price_files import find_files, load_history, price_folders
from gii.ui.components import (
    empty_state,
    explain_box,
    kpi_card,
    open_context,
    run_view,
    series_points,
    time_travel_bar,
)

KINDS = {
    "variacao": ("Variação fora do padrão", ":material/show_chart:"),
    "volatilidade": ("Oscilação diferente", ":material/ssid_chart:"),
    "residuo": ("Andou diferente do mercado", ":material/call_split:"),
}


def render() -> None:
    context = open_context()
    st.title("O que mudou")
    st.markdown("Movimentos que fogem do padrão. São **convites a investigar**, nunca sinais.")
    known_at = time_travel_bar(context)
    day = pd.Timestamp(to_local(known_at).date())

    found: list[Detection] = []
    path = database_path(context.root)
    if path.exists():
        with open_db(path) as con:
            for series_id, name, is_rate in WATCHED:
                found += detect_changes(name, series_points(con, series_id, known_at), is_rate)

    version = version_on(context.root, day.date())
    held = {p.instrument_id for p in read_version(version)} if version else set()
    wanted = {i for i in held if i} | set(context.config.app.precos.acompanhar)
    files = find_files(price_folders(context.config, context.env))
    prices = {}
    if files.b3 or files.us:
        with st.spinner("Lendo os seus arquivos de preço..."):
            history = load_history(files, wanted | set(MARKETS.values()))
        for problem in history.problems:
            st.warning(problem, icon=":material/warning:")
        for name, series in history.series.items():
            cut = series[series.index <= day]
            if len(cut) > 1:
                prices[name] = after_last_break(cut)[0]
    followed = {name: series for name, series in prices.items() if name in wanted}
    for name, series in followed.items():
        found += detect_changes(name, series)
        market = MARKETS.get(name[-3:])
        if market in prices and name != market:
            found += detect_divergence(name, series, prices[market])

    breadth = weekly_breadth(followed)
    if breadth.total:
        kpi_card(
            "Subiram na semana",
            f"{breadth.rising} de {breadth.total} ({fixed(breadth.share * 100, 0)}%)",
            ajuda="Entre os ativos da carteira e os da lista acompanhar.",
        )
    else:
        empty_state(
            "Sem preços de ativos para comparar.",
            "Baixe os arquivos em Carteira, aba Arquivos de preço.",
        )
    st.subheader("Movimentos")
    if not found:
        st.markdown("Nada fora do padrão no último dia com dado.")
    for item in sorted(found, key=lambda d: d.day, reverse=True):
        title, icon = KINDS[item.kind]
        with st.container(border=True):
            st.markdown(f"{icon} **{item.name}. {title}**")
            st.markdown(f"{item.text[0].upper()}{item.text[1:]}.")
            st.caption("Causa indeterminada até você investigar. Pode não haver nenhuma.")
    st.page_link("views/teses.py", label="Registrar uma hipótese", icon=":material/lightbulb:")
    explain_box(
        "Uma lista do que se moveu mais do que costuma.",
        "Variação maior que 3 desvios-padrão dos 250 pregões anteriores; oscilação de 20 pregões "
        "acima do dobro ou abaixo da metade da de 250; e retorno da semana que sobra depois de "
        "descontar o índice do mercado.",
        "Dólar e juros dos EUA guardados pelo GII, e preços dos arquivos que você baixou, que "
        "ficam só na memória.",
        "Cerca de um pregão em cada cem passa do limite sem motivo nenhum. Exige 250 pregões de "
        "histórico. Dividendo e desdobramento podem aparecer como movimento.",
    )


run_view("O que mudou", render)

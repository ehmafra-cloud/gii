"""Tela Sinais: o estado atual do sinal, sem nenhum número de desempenho (E8)."""

from datetime import timedelta

import streamlit as st

from gii.calc.a0 import managed_weights, recent_volatility
from gii.core.clock import to_local
from gii.core.errors import GiiError
from gii.core.text import fixed, number
from gii.data.db import open_db
from gii.report.bulletin import count_bulletins
from gii.ui.components import (
    credit,
    database_or_notice,
    empty_state,
    explain_box,
    kpi_card,
    kpi_grid,
    open_context,
    run_view,
)
from gii.validation.decision import TEXTS
from gii.validation.registry import build_report, list_experiments, load_factors


def render() -> None:
    context = open_context()
    st.title("Sinais")
    st.markdown("Momentum brasileiro com risco gerenciado: quanto o método aplicaria agora.")
    show_state(context)
    explain_box(
        "O peso que a regra do experimento A0 daria hoje ao fator momentum do NEFIN.",
        "O peso é a volatilidade-alvo dividida pela volatilidade dos últimos pregões, com um "
        "máximo. É definido no primeiro pregão do mês, só com dados até o pregão anterior.",
        "Fatores do NEFIN, capturados pelo GII. Os parâmetros estão em configs/experimento.yaml.",
        "O fator é uma carteira teórica, que não se compra. Esta tela não mostra retorno nem "
        "gráfico de resultado: ver o desempenho antes do teste estragaria o teste.",
    )


def show_state(context) -> None:
    path = database_or_notice(context, ["nefin_factors"])
    if path is None:
        return
    now = context.clock.now()
    today = to_local(now).date()
    experiments = list_experiments(context.root)
    with open_db(path) as con:
        try:
            factors = load_factors(con, context.config, today + timedelta(days=1), now)
        except GiiError as exc:
            empty_state(f"{exc}.".capitalize(), exc.hint)
            return
        decisions = [
            build_report(
                con,
                context.state,
                context.config,
                context.env,
                e,
                now,
                count_bulletins(context.root),
            ).decision
            for e in experiments
        ]
    decided = [d for d in decisions if d != "em_validacao"]
    if decided:
        st.info(f"Decisão no Laboratório: {TEXTS[decided[-1]]}.", icon=":material/science:")
    else:
        st.warning("Sinal não validado. Não use para decidir nada.", icon=":material/warning:")

    a0 = context.config.experiment.a0
    last = factors.index[-1].date()
    volatility = recent_volatility(factors["WML"], a0.janela_pregoes)
    weights = managed_weights(factors["WML"], a0.vol_alvo, a0.janela_pregoes, a0.peso_maximo)
    weight = weights.iloc[-1]
    columns = kpi_grid()
    with columns[0]:
        kpi_card("Última data do NEFIN", f"{last:%d/%m/%Y}")
    with columns[1]:
        kpi_card("Atraso", f"{(today - last).days} dias", ajuda="O NEFIN publica com meses.")
    with columns[2]:
        kpi_card(
            "Volatilidade recente",
            f"{number(volatility * 100)}%" if volatility else "sem dado",
            ajuda=f"Anual, dos últimos {a0.janela_pregoes} pregões.",
        )
    with columns[3]:
        kpi_card(
            "Peso atual",
            fixed(weight, 2) if weight == weight else "sem dado",
            ajuda=f"1 é a posição inteira. O máximo é {fixed(a0.peso_maximo, 0)}.",
        )
    credit(context, "nefin_factors")


run_view("Sinais", render)

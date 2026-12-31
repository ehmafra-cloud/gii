"""Tela Laboratório: experimentos, portões e decisão (E9 e E13)."""

import streamlit as st

from gii.core.errors import GiiError
from gii.core.text import fixed, number, signed
from gii.data.db import open_db
from gii.report.bulletin import count_bulletins
from gii.ui.components import (
    Context,
    credit,
    database_or_notice,
    empty_state,
    explain_box,
    kpi_card,
    kpi_grid,
    open_context,
    run_view,
    status_badge,
)
from gii.validation.decision import TEXTS
from gii.validation.gates import can_open
from gii.validation.history import LABEL
from gii.validation.registry import (
    Report,
    build_report,
    experiment_id,
    list_experiments,
    mark_useful,
    open_reserved,
    register,
    run_development,
)
from gii.validation.tracking import LIMIT_TEXT
from gii.validation.tracking import TEXTS as TRACKING

GATE_NAMES = {
    "dados": "Dados",
    "reproducao": "Reprodução",
    "robustez": "Robustez",
    "estatistica": "Estatística",
    "llm": "Sem dado gerado por IA",
    "termos": "Termos de uso",
    "incremental": "Ganho incremental",
    "operacao": "Operação",
}
GATE_BADGES = {
    "passou": ("concluido", "Passou"),
    "falhou": ("erro", "Falhou"),
    "pendente": ("pendente", "Pendente"),
    "nao_se_aplica": ("informacao", "Não se aplica"),
}
RULES = {
    "rigida": "Rígida: t de 3 ou mais e DSR de 0,95 ou mais",
    "moderada": "Moderada: DSR de 0,95 ou mais",
}


def render() -> None:
    context = open_context()
    st.title("Laboratório")
    st.markdown("Testa o sinal com regras definidas **antes** de ver o resultado.")
    if message := st.session_state.pop("lab_mensagem", None):
        st.success(message, icon=":material/check_circle:")
    path = database_or_notice(context, ["nefin_factors"])
    if path:
        show_registration(context)
        experiments = list_experiments(context.root)
        if not experiments:
            empty_state("Nenhum experimento registrado.", "Confira a regra acima e registre.")
        else:
            ids = [e.id for e in reversed(experiments)]
            chosen = st.selectbox("Experimento", ids, key="experimento")
            experiment = next(e for e in experiments if e.id == chosen)
            with st.spinner("Conferindo os portões."), open_db(path) as con:
                report = build_report(
                    con,
                    context.state,
                    context.config,
                    context.env,
                    experiment,
                    context.clock.now(),
                    count_bulletins(context.root),
                )
            show_report(context, report)
        credit(context, "nefin_factors")
    explain_box(
        "O teste do experimento A0, com todas as tentativas contadas.",
        "Uma regressão semanal separa o ganho do que mercado, tamanho, valor e iliquidez explicam. "
        "O DSR desconta o número de tentativas. O período de 2021 em diante fica oculto até você "
        "abrir, e só abre uma vez.",
        "Fatores do NEFIN, como capturados até a hora do registro.",
        "Aprovar mostra que o método se sustenta nos dados, e não que você deva comprar algo. "
        "Os custos são premissas, sem fonte.",
    )


def attempt(action, message: str) -> None:
    """Roda uma ação e recarrega a tela, ou mostra por que não deu."""
    try:
        with st.spinner("Calculando."):
            action()
    except GiiError as exc:
        st.error(f"{exc}. {exc.hint}", icon=":material/error:")
        return
    st.session_state["lab_mensagem"] = message
    st.rerun()


def show_registration(context: Context) -> None:
    config = context.config.experiment
    known = {e.id for e in list_experiments(context.root)}
    if config.regra and experiment_id(config) in known:
        return
    with st.container(border=True):
        st.markdown("**Registrar a configuração atual**")
        costs = config.custos
        st.markdown(
            f"Premissas de custo: {number(costs.por_lado * 100)}% por lado, troca de "
            f"{fixed(costs.giro_mensal_por_ponta * 100, 0)}% por mês e aluguel de "
            f"{number(costs.aluguel_ao_ano * 100)}% ao ano. Confira antes: elas pesam muito."
        )
        if config.regra is None:
            st.info(
                "Falta você escolher a regra. Abra configs/experimento.yaml no VS Code, troque "
                "`regra: null` por `regra: rigida` ou `regra: moderada`, salve e recarregue.",
                icon=":material/edit:",
            )
            for name, text in RULES.items():
                st.markdown(f"- `{name}`. {text}.")
            return
        st.markdown(f"Regra escolhida: **{RULES[config.regra]}**.")
        if st.button("Registrar experimento", icon=":material/lock:"):
            attempt(
                lambda: register(context.state, context.config, context.env),
                "Experimento registrado. A configuração está congelada.",
            )


def show_report(context: Context, report: Report) -> None:
    experiment = report.experiment
    config = experiment.config
    st.header(TEXTS[report.decision])
    st.caption(
        f"Registrado em {context.when(experiment.registered_at)}. Regra: {RULES[config.regra]}. "
        f"Tentativas da família {config.familia}: {report.attempts}."
    )
    show_actions(context, report)
    if report.development:
        st.warning(LABEL, icon=":material/history:")
        until = f"{config.desenvolvimento_ate:%d/%m/%Y}"
        show_measures(f"Desenvolvimento, até {until}", report.development)
    if report.final:
        show_measures("Período inteiro, com o reservado", report.final)

    st.subheader("Portões")
    for name, gate in report.gates.items():
        with st.container(border=True):
            left, right = st.columns([3, 1], vertical_alignment="center")
            left.markdown(f"**{GATE_NAMES[name]}.** {gate.evidence}")
            with right:
                status_badge(*GATE_BADGES[gate.state])
            st.caption(f"Limite: {gate.limit}")

    if report.final:
        st.subheader("Acompanhamento com dados novos")
        tracking = report.tracking
        st.markdown(
            f"**{TRACKING[tracking.state]}.** {tracking.weeks} semana(s) novas desde o registro; "
            f"são precisas {config.acompanhamento.semanas_minimas}."
        )
        if tracking.mean is not None:
            st.markdown(
                f"Média semanal: {signed(tracking.mean * 100, 3)}%. Limite inferior: "
                f"{signed(tracking.bound * 100, 3)}%."
            )
        st.caption(LIMIT_TEXT)
    st.subheader("O que este resultado não prova")
    st.markdown(
        "- Que o ganho vai se repetir: o teste usa o passado.\n"
        "- Que dá para comprar isto: o fator é uma carteira teórica, e o aluguel pode sair caro.\n"
        "- Que os custos reais são estes: são premissas declaradas, sem fonte."
    )


def show_actions(context: Context, report: Report) -> None:
    identifier, config = report.experiment.id, report.experiment.config
    if report.development is None:
        st.markdown("Próximo passo: calcular o período de desenvolvimento. Conta como tentativa.")
        if st.button("Rodar o desenvolvimento", icon=":material/play_arrow:"):
            attempt(
                lambda: run_development(context.state, context.config, identifier),
                "Desenvolvimento calculado.",
            )
        return
    opened = report.gates["estatistica"].evidence.startswith("Período reservado já usado")
    if report.final is None and not opened and can_open(report.development, config):
        with st.container(border=True):
            st.markdown(
                "**Abrir o período reservado.** Só pode ser feito **uma vez** por família. Depois "
                "disso, nenhuma outra configuração pode ser aprovada."
            )
            typed = st.text_input(f"Para confirmar, digite {identifier}", key="confirmar_abertura")
            if st.button("Abrir agora", icon=":material/lock_open:"):
                attempt(
                    lambda: open_reserved(context.state, context.config, identifier, typed),
                    "Período reservado aberto.",
                )
    if report.decision in ("descartado", "contexto"):
        if report.useful:
            st.caption(f"Marcado por você como útil: {report.useful}")
        else:
            with st.expander("Marcar como útil para contexto"):
                reason = st.text_input("Por quê?", key="motivo_util")
                if st.button("Marcar como útil"):
                    attempt(
                        lambda: mark_useful(context.state, identifier, reason), "Marca gravada."
                    )


def show_measures(title: str, m: dict) -> None:
    st.subheader(title)

    def percent(value: float) -> str:
        return f"{signed(value * 100)}%"

    values = [
        ("Ganho ao ano", percent(m["ganho_anual"]), "Já sem custos e sem os quatro fatores."),
        ("Estatística t", number(m["t"]), "Quanto maior, menos parece acaso."),
        ("DSR", fixed(m["dsr"], 3), "Chance de o Sharpe ser real, descontadas as tentativas."),
        ("Sharpe anual", number(m["sharpe_anual"]), "Ganho dividido pela oscilação."),
    ]
    for column, (name, value, help_text) in zip(kpi_grid(), values, strict=True):
        with column:
            kpi_card(name, value, ajuda=help_text)
    with st.expander("Todas as medidas"):
        worst = m["pior_ano"]
        simple = m["momentum_simples"]
        rows = {
            "Período": f"{m['de']} a {m['ate']}, {m['semanas']} semanas",
            "Volatilidade anual": percent(m["volatilidade_anual"]),
            "Maior queda": percent(m["maior_queda"]),
            "Pior ano": f"{worst['ano']}: {percent(worst['retorno'])}",
            "Giro ao ano": f"{number(m['giro_anual'])} vezes",
            "Custo ao ano": percent(m["custo_anual"]),
            "Peso médio": number(m["peso_medio"]),
            "Ganho com custos dobrados": percent(m["ganho_custos_dobrados"]),
            "t sem as 52 melhores semanas": number(m["t_sem_melhores_52_semanas"]),
            "Momentum simples (peso 1)": (
                f"{percent(simple['ganho_anual'])} ao ano, t de {number(simple['t'])}"
            ),
        }
        rows |= {f"Exposição a {name}": number(beta) for name, beta in m["exposicoes"].items()}
        rows |= {
            f"Ganho de {p['de']} a {p['ate']}": percent(p["ganho_anual"]) for p in m["subperiodos"]
        }
        st.dataframe([{"Medida": k, "Valor": v} for k, v in rows.items()], hide_index=True)


run_view("Laboratório", render)

"""Tela Fontes e termos: catálogo, estado de cada fonte e o aceite, que é sempre do usuário."""

import streamlit as st

from gii.core.config import ActiveSource, BlockedSource, Source
from gii.data.state import moment
from gii.sources.registry import has_connector
from gii.sources.terms import (
    SourceStatus,
    acknowledge,
    current_acks,
    questions_for,
    reason,
    source_status,
)
from gii.ui.components import Context, explain_box, open_context, run_view, status_badge

BADGES = {
    SourceStatus.BLOCKED: "erro",
    SourceStatus.OFF: "informacao",
    SourceStatus.PENDING: "pendente",
    SourceStatus.FORBIDDEN: "erro",
    SourceStatus.MISSING_KEY: "atencao",
    SourceStatus.MANUAL: "informacao",
    SourceStatus.RELEASED: "concluido",
}


def available(source: Source) -> bool:
    live = isinstance(source, ActiveSource) and source.consulta == "na_hora"
    return live or has_connector(source)


def show_source(context: Context, source: ActiveSource, ack: dict | None) -> None:
    status = source_status(source, ack, context.env)
    with st.container(border=True):
        name, badge = st.columns([5, 2], vertical_alignment="center")
        name.markdown(f"**{source.nome}**")
        with badge:
            status_badge(BADGES[status], str(status))
        st.markdown(f"{source.dados}. Espaço: {source.tamanho}.")
        st.caption(f"{reason(source, status)} {source.atribuicao}")
        if ack:
            st.caption(f"Último aceite: {context.when(moment(ack))}")
            if ack.get("storage") == "license_bound":
                st.caption(
                    f"Lembrete: apague estes dados quando a licença terminar, com "
                    f"`gii purge {source.id}`."
                )
        with st.expander("Ler os termos e responder", icon=":material/gavel:"):
            st.markdown(f"1. Abra e leia: [{source.termos_url}]({source.termos_url})")
            st.markdown(
                f"2. O que lemos nessa página, por resumo automático e sem revisão jurídica: "
                f"*{source.leitura_dos_termos}*"
            )
            st.markdown("3. Responda pelo que **você** entendeu:")
            answer_form(context, source)


def answer_form(context: Context, source: ActiveSource) -> None:
    with st.form(f"termos_{source.id}", border=False):
        answers = {
            name: st.radio(
                question,
                list(options),
                format_func=options.get,
                index=None,  # nenhuma resposta vem marcada
                horizontal=True,
                key=f"{source.id}_{name}",
            )
            for name, (question, options) in questions_for(source).items()
        }
        confirmed = st.form_submit_button("Li os termos e confirmo", icon=":material/check:")
    if not confirmed:
        return
    if None in answers.values():
        st.warning("Responda a todas as perguntas antes de confirmar.", icon=":material/warning:")
        return
    entry = acknowledge(context.state, source, answers)
    status = source_status(source, entry, context.env)
    st.session_state["aceite_gravado"] = f"{source.nome}: aceite gravado. Estado: {status}."
    st.rerun()


def render() -> None:
    context = open_context()
    st.title("Fontes e termos")
    st.markdown("Nada é baixado de uma fonte antes de você ler os termos dela e responder.")
    if message := st.session_state.pop("aceite_gravado", None):
        st.success(message, icon=":material/check_circle:")
    for problem in context.env.problems:
        st.warning(problem, icon=":material/warning:")

    acks = current_acks(context.state)
    sources = context.config.sources.fontes
    st.header("Disponíveis agora")
    for source in sources:
        if available(source):
            show_source(context, source, acks.get(source.id))

    st.header("Você baixa à mão")
    st.markdown("O GII não acessa estes sites. Ele só lê o arquivo que você baixou.")
    for source in context.config.sources.manuais:
        st.markdown(
            f"**{source.nome}.** {source.dados}. {source.leitura_dos_termos}. "
            f"[Página e termos]({source.pagina})"
        )
    st.page_link(
        "views/carteira.py", label="Abrir os links de download", icon=":material/download:"
    )

    st.header("Próximas etapas")
    st.dataframe(
        [
            {
                "Fonte": s.nome,
                "Dados": s.dados,
                "Etapa": "em espera" if s.captura_na_etapa == "E5" else s.captura_na_etapa,
            }
            for s in context.config.sources.ativas
            if not available(s)
        ],
        hide_index=True,
    )

    st.header("Bloqueadas")
    for source in sources:
        if isinstance(source, BlockedSource):
            st.markdown(f"**{source.nome}.** {source.motivo}. [Termos]({source.termos_url})")

    explain_box(
        "O catálogo de fontes e o que cada uma pode fazer no seu computador.",
        "O estado é calculado a partir das suas respostas. Vale sempre a última.",
        "O catálogo em configs/fontes.yaml e os seus aceites em dados/estado/termos.jsonl.",
        "O resumo dos termos foi feito por leitura automática e não é parecer jurídico. "
        "Se a página mudar o texto sem mudar de endereço, o GII não percebe.",
    )


run_view("Fontes e termos", render)

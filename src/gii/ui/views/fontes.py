"""Fontes e termos: aceite em grupo ou individual, que é sempre do usuário, e links da B3."""

import streamlit as st

from gii.core.config import ActiveSource, BlockedSource
from gii.data.state import moment
from gii.sources.price_files import find_files, price_folders, wanted_years
from gii.sources.terms import (
    GROUP_ANSWERS,
    QUESTIONS,
    SourceStatus,
    acknowledge,
    acknowledge_group,
    current_acks,
    pending_group,
    questions_for,
    reason,
    source_status,
)
from gii.ui.components import Context, open_context, run_view, status_badge

BADGES = {
    SourceStatus.BLOCKED: "erro",
    SourceStatus.OFF: "informacao",
    SourceStatus.PENDING: "pendente",
    SourceStatus.FORBIDDEN: "erro",
    SourceStatus.MISSING_KEY: "informacao",
    SourceStatus.MANUAL: "informacao",
    SourceStatus.RELEASED: "concluido",
}


def show_group(context: Context, group: list[ActiveSource]) -> None:
    """Todas as de licença aberta, com o link de cada uma, num clique."""
    st.header("Aceite em grupo")
    st.markdown(
        f"Estas {len(group)} fontes são de órgãos públicos ou têm licença aberta. "
        "O texto de cada uma é um resumo automático, e não um parecer jurídico."
    )
    with st.expander("Ver a lista e os termos", expanded=True):
        for source in group:
            st.markdown(
                f"- **{source.nome}**: {source.dados}. *{source.leitura_dos_termos}.* "
                f"[Termos]({source.termos_url})"
            )
    answers = "; ".join(
        f"{QUESTIONS[name][0]} {QUESTIONS[name][1][value]}" for name, value in GROUP_ANSWERS.items()
    )
    st.caption(f"Resposta que será gravada para cada uma: {answers}.")
    read = st.checkbox("Li a lista e aceito os termos destas fontes", key="li_grupo")
    if st.button("Aceitar todas", type="primary", disabled=not read, icon=":material/check:"):
        entries = acknowledge_group(context.state, group)
        st.session_state["aceite_gravado"] = f"{len(entries)} fontes aceitas."
        st.rerun()


def show_source(context: Context, source: ActiveSource, ack: dict | None) -> None:
    status = source_status(source, ack, context.env)
    with st.container(border=True):
        name, badge = st.columns([5, 2], vertical_alignment="center")
        name.markdown(f"**{source.nome}**")
        with badge:
            status_badge(BADGES[status], str(status))
        st.markdown(f"{source.dados}. Espaço: {source.tamanho}.")
        accepted = f" Último aceite: {context.when(moment(ack))}." if ack else ""
        st.caption(f"{reason(source, status)}{accepted}")
        with st.expander("Ler os termos e responder", icon=":material/gavel:"):
            st.markdown(f"[Abrir os termos]({source.termos_url}). *{source.leitura_dos_termos}*")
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


def show_downloads(context: Context) -> None:
    """O programa não acessa a B3 nem o Stooq: só mostra o link e lê o arquivo baixado."""
    st.header("Arquivos que você baixa")
    folders = price_folders(context.config, context.env)
    files = find_files(folders)
    b3 = next(s for s in context.config.sources.manuais if s.id == "b3_cotahist")
    st.markdown(
        "**B3, um arquivo por ano.** Clique no ano, espere baixar e pronto: o GII procura sozinho "
        "na pasta Downloads. Os anos antigos, uma vez só. O ano atual, antes de cada pacote."
    )
    years = wanted_years(context.clock.now())
    for start in range(0, len(years), 5):
        for column, year in zip(st.columns(5), years[start : start + 5], strict=False):
            done = year in files.b3
            column.link_button(
                f"{year} ✓" if done else str(year),
                b3.arquivo.replace("{AAAA}", str(year)),
                type="secondary" if done else "primary",
                width="stretch",
            )
    st.caption(
        "Com 10 anos ou mais, o GII consegue testar as estratégias com os seus dados. "
        f"{b3.leitura_dos_termos}. [Página da B3]({b3.pagina})"
    )
    if files.us:
        st.markdown(
            ":material/check_circle: **Stooq (EUA):** arquivo encontrado. A fonte encerrou: guarde "
            "uma cópia fora do computador."
        )
    else:
        st.markdown(
            "**Stooq (EUA):** o arquivo `d_us_txt.zip` não foi encontrado. A fonte encerrou em "
            "01/01/2027, e o programa funciona sem ele."
        )


def render() -> None:
    context = open_context()
    st.title("Fontes e termos")
    st.markdown("Nada é baixado de uma fonte antes do seu aceite.")
    if message := st.session_state.pop("aceite_gravado", None):
        st.success(message, icon=":material/check_circle:")
    for problem in context.env.problems:
        st.warning(problem, icon=":material/warning:")
    acks = current_acks(context.state)
    group = pending_group(context.config.sources.fontes, acks)
    if group:
        show_group(context, group)
    active = context.config.sources.ativas
    waiting = [s for s in active if s.grupo == "propria"]
    waiting = [
        s for s in waiting if source_status(s, acks.get(s.id), context.env) == SourceStatus.PENDING
    ]
    if waiting:
        st.header("Fontes com regra própria")
        st.markdown("Estas pedem uma resposta individual. Todas são opcionais.")
        for source in waiting:
            show_source(context, source, acks.get(source.id))
    show_downloads(context)
    done = [s for s in active if s not in waiting and s not in group]
    if done:
        with st.expander(f"Fontes já respondidas ({len(done)})", icon=":material/task_alt:"):
            for source in done:
                show_source(context, source, acks.get(source.id))
    with st.expander("Fontes que o programa não acessa", icon=":material/block:"):
        for source in context.config.sources.fontes:
            if isinstance(source, BlockedSource):
                st.markdown(f"**{source.nome}.** {source.motivo}. [Termos]({source.termos_url})")


run_view("Fontes e termos", render)

"""Tela Teses: hipóteses que possam ser cobradas depois (E12)."""

from dataclasses import replace
from datetime import timedelta

import streamlit as st

from gii.core.clock import to_local
from gii.core.errors import GiiError
from gii.thesis.store import (
    ANSWERS,
    QUESTIONS,
    Thesis,
    list_theses,
    list_versions,
    save_thesis,
)
from gii.ui.components import (
    Context,
    empty_state,
    explain_box,
    open_context,
    run_view,
    status_badge,
)

BADGES = {
    "aberta": ("informacao", "Aberta"),
    "vencida": ("atencao", "Vencida, sem avaliação"),
    "avaliada": ("concluido", "Avaliada"),
}
FIELDS = {
    "hipotese": "O que você acha que vai acontecer, e por quê?",
    "concorrente": "Que outra explicação caberia nos mesmos fatos?",
    "a_favor": "Evidência a favor",
    "contra": "Evidência contra",
    "invalidacao": "O que faria você desistir da ideia?",
    "referencia": "Com o que comparar o resultado? Ex.: CDI no período",
    "fontes": "Fontes",
}


def render() -> None:
    context = open_context()
    st.title("Teses")
    st.markdown("Escreva a hipótese antes, com prazo, e cobre depois.")
    if message := st.session_state.pop("tese_gravada", None):
        st.success(message, icon=":material/check_circle:")
    today = to_local(context.clock.now()).date()
    theses = list_theses(context.root)
    overdue = [t for t in theses if t.state(today) == "vencida"]
    if overdue:
        names = "\n".join(f"- {t.titulo}, venceu em {t.due:%d/%m/%Y}" for t in overdue)
        st.warning(f"**Teses vencidas, esperando avaliação**\n{names}", icon=":material/warning:")
    with st.expander("Nova tese", icon=":material/add:", expanded=not theses):
        form(context, None)
    if not theses:
        empty_state("Nenhuma tese registrada.", "Comece por uma ideia que você já tem.")
    order = {"vencida": 0, "aberta": 1, "avaliada": 2}
    for thesis in sorted(theses, key=lambda t: order[t.state(today)]):
        show(context, thesis, today)
    explain_box(
        "Um registro das suas hipóteses, com critério para desistir e prazo.",
        "Cada alteração cria uma versão nova. As antigas não mudam. No vencimento, três perguntas "
        "separadas evitam confundir acertar o cenário com ganhar dinheiro.",
        "O que você escreveu, guardado em dados/estado/teses/, só no seu computador.",
        "O GII não confere se a hipótese é boa nem avalia por você.",
    )


def show(context: Context, thesis: Thesis, today) -> None:
    with st.container(border=True):
        name, badge = st.columns([5, 2], vertical_alignment="center")
        name.markdown(f"**{thesis.titulo}**, prazo {thesis.due:%d/%m/%Y}")
        with badge:
            status_badge(*BADGES[thesis.state(today)])
        with st.expander(f"Ver a tese (versão {thesis.versao})"):
            for field, label in FIELDS.items():
                st.markdown(f"**{label}**")
                st.text(getattr(thesis, field) or "(vazio)")
            if thesis.avaliacao:
                st.markdown("**Avaliação**")
                for field, question in QUESTIONS.items():
                    st.markdown(f"- {question} {ANSWERS[thesis.avaliacao[field]]}")
                st.text(thesis.avaliacao.get("comentario", ""))
        versions = list_versions(context.root, thesis.id)
        if len(versions) > 1:
            with st.expander(f"Versões anteriores ({len(versions) - 1})"):
                for old in reversed(versions[:-1]):
                    st.markdown(f"Versão {old.versao}, prazo {old.due:%d/%m/%Y}")
                    st.text(old.hipotese)
        if thesis.state(today) == "vencida":
            assess(context, thesis)
        elif thesis.state(today) == "aberta":
            with st.expander("Alterar, criando uma versão nova"):
                form(context, thesis)


def form(context: Context, thesis: Thesis | None) -> None:
    key = thesis.id if thesis else "nova"
    today = to_local(context.clock.now()).date()
    with st.form(f"tese_{key}", border=False):
        title = st.text_input("Título", value=thesis.titulo if thesis else "")
        values = {
            field: st.text_area(label, value=getattr(thesis, field) if thesis else "", height=80)
            for field, label in FIELDS.items()
        }
        due = st.date_input(
            "Prazo para avaliar",
            value=thesis.due if thesis else today + timedelta(days=180),
            min_value=today + timedelta(days=1),
            format="DD/MM/YYYY",
        )
        sent = st.form_submit_button("Gravar", icon=":material/save:")
    if sent:
        new = Thesis(
            titulo=title, vencimento=due.isoformat(), id=thesis.id if thesis else "", **values
        )
        store(context, new, "Tese gravada")


def assess(context: Context, thesis: Thesis) -> None:
    with st.form(f"avaliar_{thesis.id}", border=False):
        st.markdown("**Avaliar agora**")
        answers = {
            field: st.radio(
                question, list(ANSWERS), format_func=ANSWERS.get, index=None, horizontal=True
            )
            for field, question in QUESTIONS.items()
        }
        comment = st.text_area("O que você aprendeu?", height=80)
        sent = st.form_submit_button("Gravar avaliação", icon=":material/check:")
    if sent:
        store(
            context,
            replace(thesis, avaliacao={**answers, "comentario": comment}),
            "Avaliação gravada",
        )


def store(context: Context, thesis: Thesis, message: str) -> None:
    try:
        saved = save_thesis(context.state, thesis)
    except GiiError as exc:
        st.error(f"{exc}. {exc.hint}", icon=":material/error:")
        return
    st.session_state["tese_gravada"] = f"{message}: {saved.titulo}, versão {saved.versao}."
    st.rerun()


run_view("Teses", render)

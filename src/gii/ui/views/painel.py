"""Painel: um botão faz tudo. Nenhum número econômico aparece aqui: quem lê o pacote é a IA."""

from datetime import datetime, timedelta

import streamlit as st

from gii.core.config import ActiveSource
from gii.core.processes import open_folder, read_progress, start_command
from gii.package.publish import current_package, read_manifest
from gii.package.skill import FILE, build_skill
from gii.reply.beliefs import list_replies
from gii.reply.inbox import scan
from gii.report.health import RUN_STATUS, executions
from gii.server.bundle import FILE as EXTENSION
from gii.server.bundle import build_bundle
from gii.sources.price_files import missing_years
from gii.sources.terms import SourceStatus, current_acks, pending_group, source_status
from gii.ui.components import Context, empty_state, open_context, run_view, status_badge

OLD_DAYS = 10
PROMPT = (
    "Analise o pacote do GII, usando a habilidade gii-analista se ela estiver instalada. "
    "Me explique em português simples para onde a economia está indo, os cenários, os riscos e as "
    "oportunidades a estudar, e gere o bloco técnico no fim."
)


def run_everything(context: Context) -> None:
    before = len(context.state.read("tentativas"))
    with st.status("Trabalhando. Pode deixar esta janela aberta e usar o computador.") as box:
        line, bar = st.empty(), st.progress(0.0)
        process = start_command(context.root, "run")
        started = context.clock.now()
        while process.poll() is None:
            runs = executions(context.state.read("execucoes"), context.clock.now())
            packing = runs and runs[0].kind == "package" and runs[0].started >= started
            if packing:
                step = read_progress(context.root)
                line.markdown(f"Calculando: {step.get('passo', 'começando')}")
                bar.progress(0.5 + 0.5 * min(step.get("parte", 0.0), 1.0))
            else:
                done = len(context.state.read("tentativas")) - before
                line.markdown(f"Baixando os dados: {done} itens verificados")
                bar.progress(min(0.5 * done / max(done + 40, 1), 0.5))
            context.clock.sleep(1)
        bar.progress(1.0)
        code = process.returncode
        text = {0: "Pronto", 1: "Pronto, com avisos", 3: "Já havia um trabalho em andamento"}
        label = text.get(code, f"O trabalho parou com o código {code}")
        box.update(label=label, state="complete" if code == 0 else "error")
    st.session_state["terminou"] = code
    st.rerun()


def show_package(context: Context) -> None:
    folder = current_package(context.root)
    if folder is None:
        empty_state(
            "Ainda não há pacote.",
            "Aceite as fontes e clique no botão acima. A primeira vez demora mais.",
        )
        return
    known = datetime.fromisoformat(read_manifest(folder)["conhecido_ate"])
    old = context.clock.now() - known > timedelta(days=OLD_DAYS)
    with st.container(border=True):
        name, badge = st.columns([3, 1], vertical_alignment="center")
        name.markdown(f"**Último pacote:** {context.when(known)}")
        with badge:
            status_badge("atencao" if old else "concluido", "Antigo" if old else "Em dia")
        zipped = folder.with_suffix(".zip")
        if zipped.is_file():
            left, right = st.columns(2)
            left.download_button(
                "Baixar o pacote",
                zipped.read_bytes(),
                zipped.name,
                "application/zip",
                icon=":material/download:",
                width="stretch",
            )
            if right.button("Abrir a pasta", icon=":material/folder_open:", width="stretch"):
                if not open_folder(zipped):
                    st.info(f"O pacote está em {zipped}")
        st.markdown("Arraste o arquivo para uma conversa com o Claude e cole este pedido:")
        st.code(PROMPT, language=None, wrap_lines=True)


def missing(context: Context) -> list[tuple[str, str, str]]:
    """(o que falta, tela, texto do link). Só o que melhora o pacote."""
    found = []
    acks = current_acks(context.state)
    group = pending_group(context.config.sources.fontes, acks)
    own = [
        s
        for s in context.config.sources.fontes
        if isinstance(s, ActiveSource)
        and s.grupo == "propria"
        and source_status(s, acks.get(s.id), context.env) == SourceStatus.PENDING
    ]
    if group:
        text = f"{len(group)} fontes de licença aberta esperam o seu aceite, num clique só."
        found.append((text, "fontes", "Aceitar as fontes"))
    if own:
        text = f"{len(own)} fontes com regra própria esperam a sua resposta."
        found.append((text, "fontes", "Ver as fontes"))
    years = missing_years(context.config, context.env, context.clock.now())
    if years:
        listed = ", ".join(str(y) for y in years)
        text = (
            f"Baixe o arquivo da B3 de {listed} para atualizar bolsa, fundos imobiliários e BDRs."
        )
        found.append((text, "fontes", "Abrir os links"))
    folder = current_package(context.root)
    if folder and not any(p.name.startswith(folder.name) for p in list_replies(context.root)):
        text = "A resposta da IA sobre o último pacote ainda não chegou ao GII."
        found.append((text, "respostas", "Registrar a resposta"))
    return found


def render() -> None:
    context = open_context()
    st.title("GII")
    st.markdown("O programa junta e calcula os dados. O Claude interpreta e explica para você.")
    for received in scan(context.state):
        icon = ":material/check_circle:" if received.result else ":material/warning:"
        st.info(f"{received.file}: {received.text()}", icon=icon)
    if st.button(
        "Atualizar e gerar pacote", type="primary", icon=":material/bolt:", width="stretch"
    ):
        run_everything(context)
    if (code := st.session_state.pop("terminou", None)) is not None:
        runs = executions(context.state.read("execucoes"), context.clock.now())
        message = runs[0].summary.get("message", "") if runs else ""
        result = RUN_STATUS.get(runs[0].status, "") if runs else ""
        (st.success if code == 0 else st.warning)(f"{result}. {message}".strip())
    show_package(context)

    todo = missing(context)
    if todo:
        st.subheader("Para o pacote ficar melhor")
        for number, (text, view, label) in enumerate(todo):
            left, right = st.columns([3, 2], vertical_alignment="center")
            left.markdown(text)
            right.page_link(f"views/{view}.py", label=label, icon=":material/arrow_forward:")
            if number < len(todo) - 1:
                st.divider()

    with st.expander("Uma vez só: ensinar o Claude a ler o pacote", icon=":material/school:"):
        st.markdown(
            "1. Baixe a habilidade abaixo.\n"
            "2. No Claude, abra as configurações, procure por **Habilidades** (Skills) e envie o "
            "arquivo.\n"
            "3. Pronto. Sem ela o pacote também funciona, com respostas menos completas."
        )
        st.download_button(
            "Baixar a habilidade para o Claude",
            build_skill(context.root),
            FILE,
            "application/zip",
            icon=":material/download:",
        )
    with st.expander("Opcional: ligar o Claude direto ao GII", icon=":material/link:"):
        st.markdown(
            "Com o aplicativo do Claude **neste computador**, a extensão dispensa baixar e arrastar o "
            "pacote: o Claude lê, registra a resposta e, se você pedir, atualiza os dados.\n\n"
            "1. Baixe a extensão abaixo.\n"
            "2. Dê dois cliques no arquivo, ou arraste-o para as configurações do aplicativo, em "
            "**Extensões**.\n"
            "3. Confirme a instalação e peça: *Analise o último pacote do GII.*"
        )
        st.download_button(
            "Baixar a extensão do Claude",
            build_bundle(context.root),
            EXTENSION,
            "application/zip",
            icon=":material/download:",
        )
    st.caption(
        "Tudo aqui é informação para você decidir, e não recomendação de investimento. "
        "Nada é enviado a ninguém pelo programa."
    )


run_view("Painel", render)

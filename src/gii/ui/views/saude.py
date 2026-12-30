"""Tela Saúde dos dados: última verificação, novidades, falhas, atrasos e Atualizar agora."""

import streamlit as st

from gii.core.config import ActiveSource
from gii.data.backup import last_backup
from gii.data.state import moment
from gii.report.health import (
    RUN_STATUS,
    current_attempts,
    disk_share,
    executions,
    lost_weeks,
    source_health,
)
from gii.report.weeks import week_name
from gii.sources.registry import has_connector
from gii.sources.terms import REASONS, SourceStatus, current_acks, source_status
from gii.ui.components import (
    Context,
    disk_usage,
    empty_state,
    explain_box,
    open_context,
    run_view,
    status_badge,
    trace_panel,
)
from gii.ui.updater import start_command

OUTCOMES = {
    "new": "novo",
    "unchanged": "sem mudança",
    "not_published": "ainda não publicado",
    "failed": "falhou",
    "quota": "parado pela cota",
}

RUN_KINDS = {
    "update": "Atualização",
    "fetch": "Captura de uma fonte",
    "backup": "Backup",
    "restore": "Restauração",
    "purge": "Expurgo",
    "rebuild": "Banco refeito",
    "bulletin": "Boletim",
}


def run_update(context: Context) -> None:
    before = len(context.state.read("tentativas"))
    with st.status("Atualizando. A primeira vez pode levar alguns minutos.", expanded=True) as box:
        line = st.empty()
        process = start_command(context.root, "update")
        while process.poll() is None:
            done = context.state.read("tentativas")[before:]
            if done:
                last = done[-1]
                line.markdown(
                    f"{len(done)} verificados. Último: `{last['resource']}`, "
                    f"{OUTCOMES.get(last['outcome'], last['outcome'])}"
                )
            context.clock.sleep(1)
        code = process.returncode
        label = {
            0: "Atualização concluída",
            1: "Atualização com falhas: veja abaixo",
            3: "Já existe uma atualização em andamento",
        }.get(code, f"A atualização parou com o código {code}")
        box.update(label=label, state="complete" if code == 0 else "error")
    runs = executions(context.state.read("execucoes"), context.clock.now())
    if runs and runs[0].summary.get("message"):
        st.info(runs[0].summary["message"], icon=":material/info:")


def show_source(context: Context, source: ActiveSource, attempts: list[dict], ack) -> None:
    status = source_status(source, ack, context.env)
    health = source_health(attempts, source.id, source.frequencia, context.clock.now())
    usable = status in (SourceStatus.RELEASED, SourceStatus.MANUAL)
    with st.container(border=True):
        name, badge = st.columns([5, 2], vertical_alignment="center")
        name.markdown(f"**{source.nome}**")
        with badge:
            if not usable:
                kind = "informacao" if status == SourceStatus.OFF else "pendente"
                status_badge(kind, str(status))
            elif health.failures_in_a_row:
                status_badge("erro", f"Falha: {health.failures_in_a_row} seguida(s)")
            elif health.late:
                status_badge("atencao", "Atrasada")
            elif health.last_check:
                status_badge("concluido", "Em dia")
            else:
                status_badge("pendente", "Ainda não verificada")
        if not usable:
            st.caption(REASONS[status])
        check, news = st.columns(2)
        check.markdown(f"Última verificação: {context.when(health.last_check)}")
        news.markdown(f"Última novidade: {context.when(health.last_news)}")
        if health.last_failure:
            st.text(f"Última falha: {health.last_failure}")  # texto da fonte: sem formatação
        if health.last_capture_id and st.toggle("Ver a última captura", key=f"ver_{source.id}"):
            trace_panel(context, source, health.last_capture_id)
        else:
            st.caption(source.atribuicao)


def run_backup(context: Context) -> None:
    with st.spinner("Copiando. A primeira vez pode levar alguns minutos."):
        code = start_command(context.root, "backup").wait()
    runs = executions(context.state.read("execucoes"), context.clock.now())
    message = runs[0].summary.get("message", "") if runs else ""
    if code == 0:
        st.success(f"Backup concluído: {message}", icon=":material/check_circle:")
    else:
        st.error(f"O backup não foi feito. {message}", icon=":material/error:")


def show_space_and_backup(context: Context) -> None:
    st.header("Espaço e backup")
    limit = context.config.app.captura.limite_disco_gb
    used = disk_usage(str(context.root))
    share = disk_share(context.config, used)
    st.progress(min(share, 1.0), f"Espaço: {used / 1024**3:.2f} de {limit:g} GB ({share:.0%})")
    if not context.env.backup_dir:
        empty_state(
            "Backup não configurado.",
            "Escreva GII_BACKUP_DIR= e uma pasta fora do GII no arquivo .env. "
            "O passo a passo está no README.",
        )
        return
    last = last_backup(context.state.read("backups"))
    st.markdown(f"Último backup: {context.when(moment(last)) if last else 'nunca'}")
    st.text(f"Pasta: {context.env.backup_dir}")
    if st.button("Fazer backup agora", icon=":material/backup:"):
        run_backup(context)


def render() -> None:
    context = open_context()
    st.title("Saúde dos dados")
    st.markdown("O que foi verificado, o que mudou e o que falhou em cada fonte.")
    if st.button("Atualizar agora", icon=":material/refresh:"):
        run_update(context)

    attempts = current_attempts(context.state)
    acks = current_acks(context.state)
    st.header("Fontes")
    for source in context.config.sources.fontes:
        if has_connector(source):
            show_source(context, source, attempts, acks.get(source.id))

    lost = lost_weeks(context.state.read("tentativas"), context.clock.now())
    if lost:
        st.markdown(
            ":material/warning: **Semanas perdidas**, sem nenhuma verificação: "
            + ", ".join(week_name(week) for week in lost[-10:])
        )
    show_space_and_backup(context)

    st.header("Últimas execuções")
    runs = executions(context.state.read("execucoes"), context.clock.now())[:10]
    if not runs:
        empty_state(
            "Nenhuma execução até agora.",
            "Aceite os termos de uma fonte e clique em Atualizar agora.",
        )
    else:
        st.dataframe(
            [
                {
                    "Início": context.when(run.started),
                    "O quê": RUN_KINDS.get(run.kind, run.kind),
                    "Resultado": RUN_STATUS.get(run.status, run.status),
                    **{
                        label.capitalize(): (run.summary.get("outcomes") or {}).get(name, 0)
                        for name, label in OUTCOMES.items()
                    },
                }
                for run in runs
            ],
            hide_index=True,
        )

    explain_box(
        "O funcionamento da captura, fonte por fonte.",
        "Verificação é a última consulta que deu certo; novidade é a última que trouxe conteúdo "
        "diferente. Há atraso quando a verificação passa de 4 dias (fonte diária), 10 (semanal) "
        "ou 40 (mensal).",
        "Os registros de tentativas e de execuções, em dados/estado/.",
        "Verificação em dia não garante que o número da fonte esteja certo. Compare "
        "com o site de origem quando o número for importante.",
    )


run_view("Saúde dos dados", render)

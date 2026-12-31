"""Saúde: falhas em português, backup, conferência, diagnóstico e versão."""

import streamlit as st

from gii.core.diagnostics import code_version, describe_error, write_diagnostic
from gii.core.logs import recent_errors
from gii.core.processes import start_command
from gii.core.redact import redact
from gii.data.backup import last_backup
from gii.data.state import moment
from gii.report.health import (
    RUN_STATUS,
    current_attempts,
    disk_share,
    executions,
    source_health,
)
from gii.sources.registry import has_connector
from gii.sources.terms import SourceStatus, current_acks, source_status
from gii.ui.components import Context, disk_usage, empty_state, open_context, run_view

RUN_KINDS = {
    "update": "Atualização",
    "package": "Pacote",
    "fetch": "Captura de uma fonte",
    "backup": "Backup",
    "restore": "Restauração",
    "purge": "Expurgo",
    "rebuild": "Banco refeito",
    "bulletin": "Boletim (versão antiga)",
}


def show_sources(context: Context) -> None:
    st.header("Fontes")
    attempts, acks = current_attempts(context.state), current_acks(context.state)
    rows = []
    for source in context.config.sources.ativas:
        status = source_status(source, acks.get(source.id), context.env)
        if not has_connector(source) or status not in (SourceStatus.RELEASED, SourceStatus.MANUAL):
            continue
        health = source_health(attempts, source.id, source.frequencia, context.clock.now())
        state = "Em dia"
        if health.failures_in_a_row:
            state = f"Falhou {health.failures_in_a_row} vez(es)"
        elif health.late:
            state = "Atrasada"
        elif health.last_check is None:
            state = "Ainda não verificada"
        rows.append(
            {
                "Fonte": source.nome,
                "Situação": state,
                "Verificada": context.when(health.last_check),
                "Novidade": context.when(health.last_news),
                "Última falha": redact(health.last_failure or "", context.env.secrets),
            }
        )
    if rows:
        rows.sort(key=lambda r: r["Situação"] == "Em dia")
        st.dataframe(rows, hide_index=True)
    else:
        empty_state("Nenhuma fonte aceita.", "Aceite em Fontes e termos.")


def show_errors(context: Context) -> None:
    st.header("Últimos erros")
    history = recent_errors(context.root, limit=5)
    if not history.errors:
        st.markdown("Nenhum erro registrado.")
    for number, error in enumerate(history.errors):
        with st.expander(redact(error.get("event", "erro"), context.env.secrets)):
            text = redact(describe_error(error), context.env.secrets)
            st.code(text, language="text", wrap_lines=True)
            if number == 0:
                st.caption("Este é o mais recente.")


def show_backup(context: Context) -> None:
    st.header("Espaço e backup")
    limit = context.config.app.captura.limite_disco_gb
    used = disk_usage(str(context.root))
    share = disk_share(context.config, used)
    st.progress(min(share, 1.0), f"Espaço: {used / 1024**3:.2f} de {limit:g} GB ({share:.0%})")
    if not context.env.backup_dir:
        empty_state(
            "Backup não configurado.",
            "Escreva GII_BACKUP_DIR= e uma pasta fora do GII no arquivo .env.",
        )
        return
    last = last_backup(context.state.read("backups"))
    st.markdown(f"Último backup: {context.when(moment(last)) if last else 'nunca'}")
    if st.button("Fazer backup agora", icon=":material/backup:"):
        with st.spinner("Copiando."):
            code = start_command(context.root, "backup").wait()
        runs = executions(context.state.read("execucoes"), context.clock.now())
        message = runs[0].summary.get("message", "") if runs else ""
        (st.success if code == 0 else st.error)(message or "Terminado.")


def show_tools(context: Context) -> None:
    st.header("Conferência e suporte")
    left, right = st.columns(2)
    if left.button("Conferir tudo", icon=":material/fact_check:", width="stretch"):
        with st.spinner("Conferindo."):
            code = start_command(context.root, "verify").wait()
        found = sorted((context.root / "logs").glob("verificacao_*.md"))
        if found:
            (st.success if code == 0 else st.warning)("Conferência terminada.")
            st.markdown(found[-1].read_text("utf-8"))
    if right.button("Gerar diagnóstico", icon=":material/description:", width="stretch"):
        path = write_diagnostic(context.root, context.clock)
        st.success(f"Gravado em logs/{path.name}. Não contém chaves: pode colar numa conversa.")
        st.code(path.read_text("utf-8"), language="markdown", wrap_lines=True)


def show_help(context: Context) -> None:
    with st.expander("Atualização automática (desligada)", icon=":material/schedule:"):
        st.markdown(
            "O GII só trabalha quando você pede. Se quiser uma rotina semanal, crie uma tarefa no "
            "Agendador de Tarefas do Windows que rode o arquivo `atualizar_dados.bat`."
        )
    with st.expander("Dados da versão antiga", icon=":material/history:"):
        found = [n for n in ("dados/carteira", "resultados") if (context.root / n).is_dir()]
        if found:
            st.markdown(
                f"As pastas {' e '.join(f'`{n}`' for n in found)} vieram da versão 0.2.0. O "
                "programa não as usa mais. Se não quiser guardá-las, apague pelo Explorador."
            )
        else:
            st.markdown("Não há nada da versão antiga nesta pasta.")
    st.caption(f"Versão {code_version(context.root)}")


def render() -> None:
    context = open_context()
    st.title("Saúde")
    show_sources(context)
    show_errors(context)
    show_backup(context)
    show_tools(context)
    st.header("Últimas execuções")
    runs = executions(context.state.read("execucoes"), context.clock.now())[:10]
    if runs:
        st.dataframe(
            [
                {
                    "Início": context.when(run.started),
                    "O quê": RUN_KINDS.get(run.kind, run.kind),
                    "Resultado": RUN_STATUS.get(run.status, run.status),
                    "Resumo": run.summary.get("message", ""),
                }
                for run in runs
            ],
            hide_index=True,
        )
    else:
        empty_state("Nenhuma execução até agora.", "Use o botão do Painel.")
    show_help(context)


run_view("Saúde", render)

"""Linha de comando: `gii <comando>` ou `python -m gii.cli <comando>`."""

import logging
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer
from typer.core import TyperGroup
from typer.exceptions import TyperException

from gii.core.clock import Clock
from gii.core.config import load_config, load_env
from gii.core.diagnostics import code_version, describe_error, write_diagnostic
from gii.core.errors import GiiError
from gii.core.logs import Kind, log_event, recent_errors, start_logging, stop_logging
from gii.core.paths import project_root, real_path
from gii.core.redact import redact
from gii.data import normalize as normalize_module
from gii.data.backup import make_backup, purge_source, restore_backup
from gii.data.db import BUSY_MESSAGE, DatabaseBusy
from gii.data.runs import RunResult, locked_run
from gii.data.state import State
from gii.report.bulletin import publish_pending, republish
from gii.report.dossier import REMINDER, build_dossier
from gii.report.verify import run_checks
from gii.sources.registry import find_source
from gii.sources.runner import Runner
from gii.sources.terms import (
    acknowledge,
    current_acks,
    latest_acks,
    questions_for,
    reason,
    refuse_unavailable,
    source_status,
)
from gii.validation.registry import (
    list_experiments,
    open_reserved,
    register,
    run_development,
)


class _Commands(TyperGroup):
    """Todo erro não previsto vai para o log e vira uma mensagem em português (regra R4)."""

    def invoke(self, ctx: typer.Context):
        root = project_root()
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):  # o console do Windows pode não ter todas as letras
                stream.reconfigure(errors="replace")
        secrets: tuple[str, ...] = ()
        try:
            start_logging(root, "comando", Clock())
            secrets = load_env(root).secrets
            start_logging(root, "comando", Clock(), secrets)
            return super().invoke(ctx)
        # Uso errado do comando e saídas normais: o Typer já explica ao usuário.
        except (TyperException, typer.Exit, typer.Abort):
            raise
        except Exception as exc:
            log_event(logging.ERROR, f"falha no comando {ctx.invoked_subcommand or 'gii'}", exc)
            message = BUSY_MESSAGE if isinstance(exc, DatabaseBusy) else str(exc)
            typer.echo(f"ERRO: {redact(message, secrets)}", err=True)
            if isinstance(exc, GiiError) and exc.hint:
                typer.echo(f"O que fazer: {exc.hint}", err=True)
            typer.echo("Detalhes: gii logs --last-error", err=True)
            raise typer.Exit(1) from exc
        finally:
            stop_logging()


app = typer.Typer(
    cls=_Commands,
    help="GII: informação rastreável, boletim semanal e carteira.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)


@app.callback()
def main() -> None:
    """GII: informação rastreável, boletim semanal e carteira."""


@app.command()
def version() -> None:
    """Mostra a versão do programa."""
    typer.echo(f"GII {code_version(project_root())}")


@app.command()
def diagnose() -> None:
    """Grava um diagnóstico em logs/, sem chaves, para colar quando pedir ajuda."""
    path = write_diagnostic(project_root(), Clock())
    log_event(logging.INFO, "diagnóstico gerado")
    typer.echo(f"Diagnóstico gravado em: {path}")


@app.command()
def logs(
    last_error: Annotated[
        bool, typer.Option("--last-error", help="Mostra o último erro completo.")
    ] = False,
) -> None:
    """Mostra o último erro registrado."""
    root = project_root()
    if not last_error:
        typer.echo(f"Os registros ficam em: {root / 'logs'}")
        typer.echo("Para ver o último erro: gii logs --last-error")
        return
    history = recent_errors(root, limit=1)
    if history.errors:
        typer.echo(redact(describe_error(history.errors[0]), load_env(root).secrets))
    else:
        typer.echo("Nenhum erro registrado.")
    if history.unreadable:
        typer.echo(f"Aviso: {history.unreadable} linha(s) de log não puderam ser lidas.")


terms = typer.Typer(help="Termos de uso das fontes.", no_args_is_help=True)
app.add_typer(terms, name="terms")

OUTCOMES = {
    "new": "novos",
    "unchanged": "sem mudança",
    "not_published": "ainda não publicados",
    "failed": "com falha",
    "quota": "parados pela cota",
}


def _open_state(kind: Kind = "comando") -> State:
    root = project_root()
    secrets = load_env(root).secrets
    session = start_logging(root, kind, Clock(), secrets)
    return State(root, Clock(), session.run_id, secrets)


@terms.command("list")
def terms_list() -> None:
    """Mostra o estado de cada fonte."""
    root = project_root()
    env = load_env(root)
    acks = current_acks(_open_state())
    for source in load_config(root).sources.fontes:
        typer.echo(f"{source.id:20} {source_status(source, acks.get(source.id), env)}")


@terms.command("ack")
def terms_ack(fonte: Annotated[str, typer.Argument(help="Nome da fonte, como bcb_sgs.")]) -> None:
    """Registra o SEU aceite dos termos de uma fonte."""
    root = project_root()
    source = find_source(load_config(root).sources, fonte)
    refuse_unavailable(source)
    typer.echo(f"{source.nome}\nAbra e leia: {source.termos_url}")
    typer.echo(f"O que lemos nos termos: {source.leitura_dos_termos}")
    typer.echo(f"Espaço: {source.tamanho}\n")
    answers = {}
    for name, (question, options) in questions_for(source).items():
        typer.echo(question)
        for number, label in enumerate(options.values(), start=1):
            typer.echo(f"  {number}. {label}")
        choice = 0
        while choice not in range(1, len(options) + 1):
            choice = typer.prompt(f"Resposta (1 a {len(options)})", type=int)
        answers[name] = list(options)[choice - 1]
    confirmed = typer.prompt("Você leu os termos e confirma estas respostas? Digite SIM")
    if confirmed.strip().lower() != "sim":
        typer.echo("Nada foi gravado.")
        raise typer.Exit(1)
    entry = acknowledge(_open_state(), source, answers)
    status = source_status(source, entry, load_env(root))
    typer.echo(f"Aceite gravado. Estado da fonte: {status}. {reason(source, status)}")


def _run(kind: Kind, action: Callable[[Runner], RunResult]) -> None:
    root = project_root()
    state = _open_state(kind)
    result = action(Runner(root, load_config(root), load_env(root), state, Clock()))
    names = {"ok": "concluída", "partial": "com falhas", "failed": "FALHOU", "busy": "não iniciada"}
    counts = [f"{n} {OUTCOMES[name]}" for name, n in result.outcomes.items()]
    typer.echo(f"Atualização {names[result.status]}. " + ", ".join(counts))
    if result.message:
        typer.echo(result.message)
    if result.status in ("partial", "failed"):
        typer.echo("Detalhes: gii logs --last-error", err=True)
    raise typer.Exit(result.exit_code)


@app.command()
def update() -> None:
    """Captura o que está na hora, de todas as fontes liberadas."""
    _run("rotina", Runner.update)


@app.command()
def fetch(fonte: Annotated[str, typer.Argument(help="Nome da fonte, como bcb_sgs.")]) -> None:
    """Captura uma fonte agora, sem olhar a periodicidade."""
    _run("comando", lambda runner: runner.fetch(fonte))


def _finish(result: RunResult, done: str) -> None:
    if result.status == "busy":
        typer.echo(result.message)
    else:
        typer.echo(f"{done} {result.message}".strip())
    raise typer.Exit(result.exit_code)


@app.command()
def backup() -> None:
    """Copia capturas, registros, carteira e resultados para GII_BACKUP_DIR."""
    state = _open_state()
    folder = load_env(state.root).backup_dir
    result = locked_run(
        state, "backup", lambda: RunResult("ok", message=make_backup(state, folder).text())
    )
    _finish(result, "Backup concluído:")


def _restore_and_rebuild(state: State, folder: Path) -> str:
    copied = restore_backup(state, folder).text()
    report = normalize_module.rebuild(state.root, load_config(state.root).sources)
    return f"{copied}. {report.text()}"


@app.command()
def rebuild() -> None:
    """Refaz o banco do zero, a partir das capturas guardadas."""
    state = _open_state()

    def action() -> RunResult:
        report = normalize_module.rebuild(state.root, load_config(state.root).sources)
        return RunResult("partial" if report.errors else "ok", message=report.text())

    _finish(locked_run(state, "rebuild", action), "Banco refeito.")


@app.command()
def restore(pasta: Annotated[Path, typer.Argument(help="Pasta do backup.")]) -> None:
    """Traz um backup de volta para uma instalação ainda sem capturas."""
    state = _open_state()
    result = locked_run(
        state,
        "restore",
        lambda: RunResult("ok", message=_restore_and_rebuild(state, real_path(pasta))),
    )
    _finish(result, "Restauração concluída:")


@app.command()
def purge(fonte: Annotated[str, typer.Argument(help="Nome da fonte, como bcb_sgs.")]) -> None:
    """Apaga os dados de uma fonte, aqui e no backup, quando a licença termina."""
    state = _open_state()
    source = find_source(load_config(state.root).sources, fonte)
    ack = latest_acks(state.read("termos")).get(source.id, {})
    if ack.get("storage") != "license_bound":
        raise GiiError(
            f"{source.nome}: o expurgo só vale para fonte aceita com prazo de licença",
            "Se a licença mudou, responda de novo aos termos e escolha "
            "'Só enquanto a licença durar'.",
        )
    typer.echo(f"Isto apaga TODAS as capturas de {source.nome}, aqui e no backup, para sempre.")
    typed = typer.prompt(f"Para confirmar, digite {source.id}")
    reason = typer.prompt("Motivo") if typed == source.id else ""
    folder = load_env(state.root).backup_dir

    def action() -> RunResult:
        count = purge_source(state, source.id, typed, reason, folder)
        normalize_module.forget_source(state.root, source.id)
        note = "" if folder else " Não há backup configurado: confira se existe outra cópia."
        return RunResult("ok", message=f"{count} captura(s) apagada(s).{note}")

    _finish(locked_run(state, "purge", action), "Expurgo concluído:")


@app.command()
def bulletin(
    again: Annotated[
        str, typer.Option("--republish", help="Semana a publicar de novo, como 2027-S03.")
    ] = "",
) -> None:
    """Gera os boletins que faltam, ou uma nova edição de um deles."""
    state = _open_state()
    config = load_config(state.root)

    def action() -> RunResult:
        if again:
            return RunResult("ok", message=f"publicado {republish(state, config, again)}")
        done = publish_pending(state, config)
        return RunResult("ok", message=f"publicado {', '.join(done)}" if done else "nada a gerar")

    _finish(locked_run(state, "bulletin", action), "Boletim:")


@app.command()
def dossier(
    valores: Annotated[
        bool, typer.Option("--valores", help="Inclui totais em reais, além dos percentuais.")
    ] = False,
) -> None:
    """Grava em resultados/dossies/ um texto para você levar a uma IA."""
    state = _open_state()
    path = build_dossier(state, load_config(state.root), load_env(state.root), with_values=valores)
    typer.echo(f"Dossiê gravado em: {path}\n{REMINDER}")


@app.command()
def verify() -> None:
    """Confere cada etapa com os SEUS dados e grava o resultado em logs/."""
    state = _open_state()
    report = run_checks(state, load_config(state.root), load_env(state.root))
    for check in report.checks:
        typer.echo(f"{check.stage:4} {check.state:9} {check.name}: {check.detail}")
    typer.echo(f"\n{report.summary()}\nRelatório: {report.path}")
    raise typer.Exit(1 if report.failed else 0)


experiments = typer.Typer(help="Experimentos do Laboratório.", no_args_is_help=True)
app.add_typer(experiments, name="exp")
_ExperimentId = Annotated[str, typer.Argument(help="Código do experimento, de: gii exp list.")]


@experiments.command("list")
def exp_list() -> None:
    """Mostra os experimentos registrados."""
    found = list_experiments(project_root())
    for experiment in found:
        typer.echo(f"{experiment.id}  registrado em {experiment.record['registrado_em'][:16]} UTC")
    if not found:
        typer.echo("Nenhum experimento registrado.")


@experiments.command("register")
def exp_register() -> None:
    """Congela configs/experimento.yaml, o código e as capturas atuais."""
    state = _open_state()
    experiment = register(state, load_config(state.root), load_env(state.root))
    typer.echo(f"Registrado: {experiment.id}")


@experiments.command("run")
def exp_run(codigo: _ExperimentId) -> None:
    """Calcula só o período de desenvolvimento."""
    state = _open_state()
    measures = run_development(state, load_config(state.root), codigo)["medidas"]
    typer.echo(
        f"Desenvolvimento, {measures['de']} a {measures['ate']}: ganho de "
        f"{measures['ganho_anual']:.2%} ao ano, t de {measures['t']:.2f}. Veja o Laboratório."
    )


@experiments.command("open")
def exp_open(codigo: _ExperimentId) -> None:
    """Abre o período reservado, UMA vez por família."""
    state = _open_state()
    typer.echo("Isto só pode ser feito uma vez por família de experimentos.")
    typed = typer.prompt(f"Para confirmar, digite {codigo}")
    measures = open_reserved(state, load_config(state.root), codigo, typed)["medidas"]
    typer.echo(f"Período inteiro: t de {measures['t']:.2f}. Veja a decisão no Laboratório.")


if __name__ == "__main__":
    app()

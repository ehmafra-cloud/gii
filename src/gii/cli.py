"""Linha de comando: `gii <comando>` ou `python -m gii.cli <comando>`."""

import logging
import sys
from collections.abc import Callable
from typing import Annotated

import typer
from typer.core import TyperGroup
from typer.exceptions import TyperException

from gii.core.clock import Clock
from gii.core.config import load_config, load_env
from gii.core.diagnostics import code_version, describe_error, write_diagnostic
from gii.core.errors import GiiError
from gii.core.logs import Kind, log_event, recent_errors, start_logging, stop_logging
from gii.core.paths import project_root
from gii.core.redact import redact
from gii.data.state import State
from gii.sources.registry import find_source
from gii.sources.runner import Runner, RunResult
from gii.sources.terms import REASONS, acknowledge, latest_acks, questions_for, source_status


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
            typer.echo(f"ERRO: {redact(str(exc), secrets)}", err=True)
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
    acks = latest_acks(_open_state().read("termos"))
    for source in load_config(root).sources.fontes:
        typer.echo(f"{source.id:20} {source_status(source, acks.get(source.id), env)}")


@terms.command("ack")
def terms_ack(fonte: Annotated[str, typer.Argument(help="Nome da fonte, como bcb_sgs.")]) -> None:
    """Registra o SEU aceite dos termos de uma fonte."""
    root = project_root()
    source = find_source(load_config(root).sources, fonte)
    if source.situacao == "bloqueada":
        raise GiiError(f"{source.nome}: fonte bloqueada", source.motivo)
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
    typer.echo(f"Aceite gravado. Estado da fonte: {status}. {REASONS[status]}")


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


if __name__ == "__main__":
    app()

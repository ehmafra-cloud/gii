"""Linha de comando: `gii <comando>` ou `python -m gii.cli <comando>`."""

import logging
import sys
from typing import Annotated

import typer
from typer.core import TyperGroup
from typer.exceptions import TyperException

from gii.core.clock import Clock
from gii.core.config import load_env
from gii.core.diagnostics import code_version, describe_error, write_diagnostic
from gii.core.errors import GiiError
from gii.core.logs import log_event, recent_errors, start_logging, stop_logging
from gii.core.paths import project_root
from gii.core.redact import redact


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


if __name__ == "__main__":
    app()

"""Versões e diagnóstico: o texto a colar quando pedir ajuda. Nunca contém chaves."""

import logging
import os
import platform
import subprocess
from importlib import metadata
from pathlib import Path

import gii
from gii.core.clock import Clock, to_local
from gii.core.config import KEY_VARIABLES, EnvSettings, load_config, load_env
from gii.core.errors import ConfigError
from gii.core.logs import log_event, recent_errors
from gii.core.paths import inside
from gii.core.redact import redact
from gii.data.backup import last_backup, used_bytes
from gii.data.state import State
from gii.report.health import executions
from gii.sources.terms import current_acks, source_status

PACKAGES = (
    "streamlit",
    "pandas",
    "numpy",
    "duckdb",
    "pydantic",
    "scipy",
    "statsmodels",
    "pyarrow",
    "httpx",
    "typer",
)


def code_version(root: Path) -> str:
    """Versão do pacote mais o código curto do commit, ou `sem-git`."""
    commit = "sem-git"
    if (root / ".git").exists():
        try:
            done = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            commit = done.stdout.strip() if done.returncode == 0 else commit
        except (OSError, subprocess.TimeoutExpired):
            pass  # Git não instalado ou sem resposta: "sem-git" é a resposta prevista em 5.10
    return f"{gii.__version__}+{commit}"


def versions(root: Path) -> dict[str, str]:
    found = {
        "GII": code_version(root),
        "Python": platform.python_version(),
        "Sistema": platform.platform(),
    }
    for name in PACKAGES:
        try:
            found[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            found[name] = "não instalado"
    return found


def build_diagnostic(root: Path, clock: Clock) -> str:
    """Monta o texto. Funciona mesmo com a configuração quebrada: é quando mais se precisa dele."""
    lines = [
        "# Diagnóstico do GII",
        "",
        f"Gerado em {to_local(clock.now()):%d/%m/%Y %H:%M:%S} (São Paulo).",
        "",
        "## Versões",
        "",
        *(f"- {name}: {value}" for name, value in versions(root).items()),
        "",
        "## Configuração",
        "",
    ]
    env = EnvSettings()
    try:
        env = load_env(root)
        lines.append(f"- Arquivo .env: {'existe' if (root / '.env').is_file() else 'não existe'}")
        lines.append(f"- Pasta de backup: {'informada' if env.backup_dir else 'não informada'}")
        for name in KEY_VARIABLES:
            lines.append(f"- {name}: {'preenchida' if env.has_key(name) else 'não preenchida'}")
        lines.extend(f"- Aviso: {problem}" for problem in env.problems)
    except ConfigError as exc:
        log_event(logging.ERROR, "configuração com problema", exc)
        lines.append(f"- ERRO: {exc}")
    config = None
    try:
        config = load_config(root)
        counts = {
            state: sum(source.situacao == state for source in config.sources.fontes)
            for state in ("ativa", "manual", "bloqueada")
        }
        lines.append(
            f"- Catálogo: {counts['ativa']} fontes ativas, "
            f"{counts['manual']} manuais, {counts['bloqueada']} bloqueadas"
        )
        app = config.app
        lines.append(f"- Fuso: {app.interface.fuso}")
        lines.append(f"- Limite de disco: {app.captura.limite_disco_gb:g} GB")
    except ConfigError as exc:
        log_event(logging.ERROR, "configuração com problema", exc)
        lines.append(f"- ERRO: {exc}")

    state = State(root, clock, run_id="diagnostico")
    lines += ["", "## Termos de uso", ""]
    if config is None:
        lines.append("Sem dado: a configuração tem problema.")
    else:
        acks = current_acks(state)
        for source in config.sources.fontes:
            lines.append(f"- {source.id}: {source_status(source, acks.get(source.id), env)}")
    last = last_backup(state.read("backups"))
    lines += ["", "## Espaço e backup", ""]
    lines.append(f"- Espaço usado: {used_bytes(root) / 1024**2:.1f} MB")
    lines.append(f"- Último backup: {last['at'] if last else 'nenhum'}")
    database = root / "dados" / "gii.duckdb"
    size = f"{database.stat().st_size / 1024**2:.1f} MB" if database.is_file() else "não existe"
    lines.append(f"- Banco: {size}")
    lines += ["", "## Últimas execuções", ""]
    runs = executions(state.read("execucoes"), clock.now())[:5]
    if not runs:
        lines.append("Nenhuma execução registrada.")
    for run in runs:
        counts = run.summary.get("outcomes") or {}
        detail = ", ".join(f"{name} {n}" for name, n in counts.items()) or "nada baixado"
        lines.append(f"- {run.started.isoformat()} {run.kind}: {run.status} ({detail})")
    lines += ["", "## Últimos erros", ""]
    history = recent_errors(root, limit=5)
    if not history.errors:
        lines.append("Nenhum erro registrado.")
    for error in history.errors:
        lines += [f"### {error['at']}", "", "```text", describe_error(error), "```", ""]
    if history.unreadable:
        lines += ["", f"Aviso: {history.unreadable} linha(s) de log não puderam ser lidas."]
    return redact("\n".join(lines).rstrip() + "\n", env.secrets)


def describe_error(error: dict) -> str:
    """Texto completo de um erro lido do log."""
    names = {
        "at": "Quando (UTC)",
        "run_id": "Execução",
        "event": "Evento",
        "source_id": "Fonte",
        "resource": "Recurso",
        "url": "Endereço",
        "http_status": "Status HTTP",
        "error_type": "Tipo",
        "error_message": "Mensagem",
        "hint": "O que fazer",
    }
    lines = [f"{label}: {error[name]}" for name, label in names.items() if error.get(name)]
    if error.get("traceback"):
        lines += ["", str(error["traceback"]).rstrip()]
    return "\n".join(lines)


def write_diagnostic(root: Path, clock: Clock) -> Path:
    """Grava logs/diagnostico_<data>.md. Gerar de novo no mesmo dia atualiza o arquivo."""
    text = build_diagnostic(root, clock)
    path = inside(root, f"logs/diagnostico_{to_local(clock.now()):%Y-%m-%d}.md")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
    return path

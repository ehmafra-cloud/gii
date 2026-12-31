"""Execução registrada: trava única, início e fim em execucoes.jsonl (seções 5.10 e E1)."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from filelock import FileLock, Timeout

from gii.core.diagnostics import code_version
from gii.core.logs import log_event
from gii.core.paths import inside
from gii.data.state import State


@dataclass(frozen=True)
class RunResult:
    status: str  # "ok", "partial", "failed" ou "busy"
    outcomes: dict[str, int] = field(default_factory=dict)
    message: str = ""

    @property
    def exit_code(self) -> int:
        return {"ok": 0, "busy": 3}.get(self.status, 1)


def _lock(root: Path) -> FileLock:
    return FileLock(str(inside(root, "dados/estado/update.lock")))


def is_working(root: Path) -> bool:
    """Há atualização, cópia ou cálculo em andamento? A trava some se o processo morrer."""
    lock = _lock(root)
    if not Path(lock.lock_file).exists():
        return False
    try:
        with lock.acquire(timeout=0):
            return False
    except Timeout:
        return True


def locked_run(state: State, kind: str, action: Callable[[], RunResult]) -> RunResult:
    """Captura, backup, restauração e expurgo usam a mesma trava: nunca rodam juntos."""
    version = code_version(state.root)
    state.append("execucoes", {"event": "start", "kind": kind, "code_version": version})
    result = RunResult("failed", message="interrompida antes do fim")
    lock = _lock(state.root)
    try:
        try:
            lock.acquire(timeout=1)  # a tela segura a trava por um instante
        except Timeout:
            result = RunResult("busy", message="Já existe uma atualização em andamento.")
            log_event(logging.WARNING, "atualização já em andamento")
            return result
        try:
            result = action()
        except Exception as exc:
            result = RunResult("failed", message=f"{exc}. {getattr(exc, 'hint', '')}".strip())
            raise
        finally:
            lock.release()
    finally:
        state.append(
            "execucoes",
            {
                "event": "end",
                "kind": kind,
                "status": result.status,
                "code_version": version,
                "summary": {"outcomes": result.outcomes, "message": result.message},
            },
        )
    return result

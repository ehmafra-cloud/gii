"""Respostas que a IA gravou em arquivo: na pasta `respostas` ou na Downloads do usuário."""

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from gii.core.errors import GiiError
from gii.core.logs import log_event
from gii.data.state import State
from gii.reply.check import CheckResult, accept, check

FOLDER = "respostas"
SEEN = "respostas_lidas"
_NAME = re.compile(r"GII_\d{8}_\d{4}[\w .()-]*\.(?:md|json|txt)", re.IGNORECASE)
MAX_BYTES = 2_000_000


@dataclass(frozen=True)
class Received:
    file: str
    result: CheckResult | None
    error: str = ""

    def text(self) -> str:
        return self.result.summary() if self.result else self.error


def receive(state: State, text: str, origin: str) -> CheckResult:
    """Confere e, se estiver em ordem, registra. Só o bloco técnico é lido."""
    result = check(state.root, text, state.clock.now())
    if result.accepted:
        accept(state, result, text)
    log_event(logging.INFO, "resposta da IA conferida", resource=origin, hint=result.summary())
    return result


def scan(state: State) -> list[Received]:
    """Lê os arquivos novos, uma vez cada um. O mesmo conteúdo em outra pasta não conta de novo."""
    seen = {r.get("sha256") for r in state.read(SEEN)}
    found = []
    for path in _files(state.root):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen or len(data) > MAX_BYTES:
            continue
        seen.add(digest)
        try:
            text = data.decode("utf-8-sig")
            result = receive(state, text, path.name)
            received = Received(path.name, result)
        except (GiiError, UnicodeDecodeError) as exc:
            log_event(logging.WARNING, "resposta da IA não pôde ser lida", exc, resource=path.name)
            hint = getattr(exc, "hint", "")
            received = Received(path.name, None, f"{exc}. {hint}".strip())
        ok = received.result is not None and received.result.accepted
        entry = {"file": path.name, "sha256": digest, "accepted": ok, "message": received.text()}
        state.append(SEEN, entry)
        found.append(received)
    return found


def _files(root: Path) -> list[Path]:
    """Na Downloads, só o nome exato de uma resposta do GII. Nada mais é aberto nem listado."""
    folders = [root / FOLDER, Path.home() / "Downloads"]
    return [
        path
        for folder in folders
        if folder.is_dir()
        for path in sorted(folder.iterdir())
        if _NAME.fullmatch(path.name) and path.is_file()
    ]

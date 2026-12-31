"""Registros locais em dados/estado/, um JSON por linha, só com acréscimo (seção 5.10)."""

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

from filelock import FileLock

from gii.core.clock import Clock
from gii.core.logs import log_event
from gii.core.paths import inside
from gii.core.redact import redact

StateFile = Literal["termos", "tentativas", "execucoes", "backups", "expurgos", "rupturas"]


@dataclass(frozen=True)
class State:
    """Acesso aos registros. Toda linha recebe `at` e `run_id`, e nenhuma guarda chave."""

    root: Path
    clock: Clock
    run_id: str
    secrets: tuple[str, ...] = field(default=(), repr=False)

    def path(self, name: StateFile | str) -> Path:
        return inside(self.root, f"dados/estado/{name}.jsonl")

    def append(self, name: StateFile | str, record: dict) -> dict:
        """Acrescenta uma linha e só termina depois de confirmada em disco."""
        path = self.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(f"{path}.lock"):
            entry = {
                "at": self.clock.now().isoformat(timespec="microseconds"),
                "run_id": self.run_id,
                **{key: self._clean(value) for key, value in record.items()},
            }
            line = json.dumps(entry, ensure_ascii=False) + "\n"
            with path.open("a+b") as file:
                if file.seek(0, os.SEEK_END) and _last_byte(file) != b"\n":
                    line = "\n" + line  # a gravação anterior foi interrompida: não emendar nela
                file.write(line.encode("utf-8"))
                file.flush()
                os.fsync(file.fileno())
        return entry

    def read(self, name: StateFile | str) -> list[dict]:
        """Todas as linhas, na ordem em que foram gravadas. Linha quebrada é avisada no log."""
        path = self.path(name)
        if not path.is_file():
            return []
        with FileLock(f"{path}.lock"):
            lines = path.read_bytes().split(b"\n")
        records = []
        for number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line.decode("utf-8"))
                datetime.fromisoformat(record["at"])
                records.append(record)
            except (ValueError, KeyError, TypeError) as exc:
                log_event(
                    logging.WARNING,
                    f"linha {number} ilegível em {path.name}: ignorada",
                    error_type=type(exc).__name__,
                    hint="Provável gravação interrompida. As outras linhas continuam valendo.",
                )
        return records

    def _clean(self, value: object) -> object:
        if isinstance(value, str):
            return redact(value, self.secrets)
        if isinstance(value, dict):
            return {key: self._clean(item) for key, item in value.items()}
        return value


def after_purges(records: list[dict], purges: list[dict]) -> list[dict]:
    """Tira os registros anteriores ao expurgo da fonte: ela volta a pedir aceite e captura."""
    last = {p["source_id"]: moment(p) for p in purges}
    return [r for r in records if (cut := last.get(r.get("source_id"))) is None or moment(r) > cut]


def _last_byte(file) -> bytes:
    file.seek(-1, os.SEEK_END)
    return file.read(1)


def moment(record: dict) -> datetime:
    return datetime.fromisoformat(record["at"])

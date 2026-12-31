"""Log por processo: um arquivo legível (.log) e um estruturado (.jsonl). Seção 9."""

import json
import logging
import os
import re
import secrets as random_source
import traceback
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from gii.core.clock import Clock, to_local
from gii.core.paths import inside
from gii.core.redact import redact

KEEP_DAYS = 90
FIELDS = (
    "source_id",
    "resource",
    "url",
    "http_status",
    "attempt",
    "elapsed_ms",
    "error_type",
    "error_message",
    "traceback",
    "hint",
)
_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})_(interface|rotina|comando|servidor)_\d+\.(log|jsonl)")

Kind = Literal["interface", "rotina", "comando", "servidor"]


def new_run_id(clock: Clock) -> str:
    """AAAAMMDDTHHMMSSZ- e quatro caracteres aleatórios."""
    return f"{clock.now():%Y%m%dT%H%M%SZ}-{random_source.token_hex(2)}"


class _Formatter(logging.Formatter):
    def __init__(self, clock: Clock, run_id: str, secrets: tuple[str, ...]) -> None:
        super().__init__()
        self.clock = clock
        self.run_id = run_id
        self.secrets = secrets

    def _entry(self, record: logging.LogRecord) -> dict:
        values = dict(getattr(record, "gii", {}))
        if record.exc_info and record.exc_info[1] is not None:
            error = record.exc_info[1]
            values.setdefault("error_type", type(error).__name__)
            values.setdefault("error_message", str(error))
            values.setdefault("traceback", "".join(traceback.format_exception(error)))
            values.setdefault("hint", getattr(error, "hint", "") or None)
        entry = {
            "at": self.clock.now().isoformat(timespec="microseconds"),
            "level": record.levelname,
            "run_id": self.run_id,
            "event": record.getMessage(),
            **{name: values.get(name) for name in FIELDS},
        }
        return {name: self._clean(value) for name, value in entry.items()}

    def _clean(self, value: object) -> object:
        # Limpa antes de virar JSON: o JSON troca aspas e barras, e a chave passaria despercebida.
        if value is None or isinstance(value, int | float):
            return value
        return redact(str(value), self.secrets)


class JsonFormatter(_Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(self._entry(record), ensure_ascii=False)


class TextFormatter(_Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = self._entry(record)
        when = to_local(self.clock.now()).strftime("%Y-%m-%d %H:%M:%S")
        details = [
            f"{name}={entry[name]}"
            for name in FIELDS
            if entry[name] is not None and name not in ("traceback", "hint")
        ]
        text = " | ".join([when, entry["level"], entry["event"], *details])
        if entry["hint"]:
            text += f"\n    O que fazer: {entry['hint']}"
        if entry["traceback"]:
            text += "\n" + entry["traceback"].rstrip()
        return text


@dataclass
class LogSession:
    root: Path
    kind: Kind
    run_id: str
    path: Path  # o arquivo .jsonl
    handlers: tuple[logging.Handler, ...]


_session: LogSession | None = None


def start_logging(
    root: Path, kind: Kind, clock: Clock, secrets: tuple[str, ...] = ()
) -> LogSession:
    """Liga o log deste processo. Repetir a chamada (a tela roda várias vezes) não duplica nada."""
    global _session
    if _session and (_session.root, _session.kind) == (root, kind):
        for handler in _session.handlers:  # chaves novas entram; as antigas continuam escondidas
            formatter = handler.formatter
            formatter.secrets = tuple({*formatter.secrets, *secrets})
        return _session
    stop_logging()

    folder = inside(root, "logs")
    folder.mkdir(parents=True, exist_ok=True)
    today = to_local(clock.now()).date()
    _purge(folder, today)
    run_id = new_run_id(clock)
    base = f"{today:%Y-%m-%d}_{kind}_{os.getpid()}"
    handlers = []
    for suffix, formatter in ((".log", TextFormatter), (".jsonl", JsonFormatter)):
        handler = logging.FileHandler(folder / f"{base}{suffix}", encoding="utf-8", delay=True)
        handler.setFormatter(formatter(clock, run_id, secrets))
        handler.addFilter(_relevant)
        handlers.append(handler)
        logging.getLogger().addHandler(handler)
    logging.getLogger("gii").setLevel(logging.INFO)
    # httpx e httpcore escrevem o endereço completo, com a chave.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    _session = LogSession(root, kind, run_id, folder / f"{base}.jsonl", tuple(handlers))
    return _session


def stop_logging() -> None:
    """Fecha os arquivos deste processo."""
    global _session
    if _session:
        for handler in _session.handlers:
            logging.getLogger().removeHandler(handler)
            handler.close()
    _session = None


def _relevant(record: logging.LogRecord) -> bool:
    """Do GII, tudo a partir de INFO. Das bibliotecas, só avisos e erros."""
    ours = record.name == "gii" or record.name.startswith("gii.")
    return record.levelno >= (logging.INFO if ours else logging.WARNING)


def log_event(level: int, event: str, error: BaseException | None = None, **fields) -> None:
    """Registra um evento com os campos da seção 9."""
    unknown = set(fields) - set(FIELDS)
    if unknown:
        raise ValueError(f"campos de log desconhecidos: {sorted(unknown)}")
    logging.getLogger("gii").log(level, event, exc_info=error, extra={"gii": fields})


def _purge(folder: Path, today: date) -> None:
    """Apaga só os arquivos de log do próprio GII com mais de 90 dias."""
    for path in folder.iterdir():
        match = _NAME.fullmatch(path.name)
        if match and date.fromisoformat(match[1]) < today - timedelta(days=KEEP_DAYS):
            try:
                path.unlink()
            except OSError as exc:
                logging.getLogger("gii").warning("log antigo não apagado: %s", exc)


@dataclass(frozen=True)
class ErrorHistory:
    errors: list[dict]  # do mais recente para o mais antigo
    unreadable: int  # linhas que não puderam ser lidas


def recent_errors(root: Path, limit: int = 10) -> ErrorHistory:
    """Últimos erros registrados por qualquer processo do GII."""
    folder = root / "logs"
    errors, unreadable = [], 0
    for path in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        if not _NAME.fullmatch(path.name):
            continue
        for line in path.read_text("utf-8", errors="replace").splitlines():
            try:
                entry = json.loads(line)
                if entry["level"] in ("ERROR", "CRITICAL"):
                    errors.append({**entry, "at": str(entry["at"])})
            except (ValueError, KeyError, TypeError):
                unreadable += 1  # contado e mostrado no diagnóstico
    errors.sort(key=lambda entry: entry["at"], reverse=True)
    return ErrorHistory(errors[:limit], unreadable)

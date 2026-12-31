"""Abertura do banco: código de referência da seção 5.8. Ninguém mais chama duckdb.connect."""

import os
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import duckdb
from filelock import FileLock, Timeout


class DatabaseBusy(RuntimeError):
    """Mensagem para o usuário: 'Banco em uso por outra tarefa. Tente de novo em instantes.'"""


@contextmanager
def open_db(path: Path, timeout: float = 30.0):
    """ÚNICA forma de abrir o banco, para ler ou gravar. Não aninhar chamadas."""
    lock = FileLock(str(path) + ".lock")
    try:
        lock.acquire(timeout=timeout)
    except Timeout as exc:
        raise DatabaseBusy(str(path)) from exc
    try:
        con = duckdb.connect(str(path))
        try:
            yield con
        finally:
            con.close()
    finally:
        lock.release()


BUSY_MESSAGE = "Banco em uso por outra tarefa. Tente de novo em instantes."
SCHEMA_VERSION = "3"
_SCHEMA = Path(__file__).with_name("schema.sql")


def database_path(root: Path) -> Path:
    return root / "dados" / "gii.duckdb"


def swap_database(fresh: Path, path: Path) -> None:
    """Põe o banco novo no lugar do atual, com a trava: ninguém o tem aberto nesse instante."""
    lock = FileLock(str(path) + ".lock")
    try:
        lock.acquire(timeout=60)
    except Timeout as exc:
        raise DatabaseBusy(str(path)) from exc
    try:
        path.with_name(path.name + ".wal").unlink(missing_ok=True)
        os.replace(fresh, path)
    finally:
        lock.release()


def ensure_schema(con) -> None:
    con.execute(_SCHEMA.read_text("utf-8"))
    con.execute(
        "INSERT INTO meta VALUES ('schema_version', $v) ON CONFLICT DO NOTHING",
        {"v": SCHEMA_VERSION},
    )


def to_db(instant: datetime) -> datetime:
    """O banco guarda instantes em UTC, sem fuso. A conversão acontece só em data/."""
    if instant.utcoffset() is None:
        raise ValueError("o instante precisa ter fuso")
    return instant.astimezone(UTC).replace(tzinfo=None)


def from_db(instant: datetime) -> datetime:
    return instant.replace(tzinfo=UTC)

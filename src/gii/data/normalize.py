"""Dos brutos para o banco (seção 5.5). O banco é derivado: pode ser apagado e refeito."""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from gii.core.config import ActiveSource, SourceCatalog
from gii.core.logs import log_event
from gii.data.db import (
    SCHEMA_VERSION,
    database_path,
    ensure_schema,
    open_db,
    swap_database,
    to_db,
)
from gii.data.quality import check_jumps, check_received
from gii.data.vault import SIDECAR, read_capture
from gii.sources.base import Connector, ParsedCapture
from gii.sources.registry import CONNECTORS

_ONLY_WHAT_CHANGED = """
-- "incoming" tem as linhas de UMA captura. Processar as capturas em ordem de tempo.
INSERT INTO observations
SELECT n.series_id, n.valid_start, n.valid_end, n.value, n.available_at,
       n.published_at, n.capture_id
FROM incoming n
LEFT JOIN (
  SELECT series_id, valid_start, valid_end, arg_max(value, available_at) AS last_value
  FROM observations
  GROUP BY series_id, valid_start, valid_end
) o USING (series_id, valid_start, valid_end)
WHERE o.last_value IS DISTINCT FROM n.value;
"""

_INCOMING = """
CREATE OR REPLACE TEMP TABLE incoming AS
SELECT series_id, valid_start, valid_end, value, CAST($at AS TIMESTAMP) AS available_at,
       published_at, $capture_id AS capture_id
FROM received
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY series_id, valid_start, valid_end ORDER BY position DESC) = 1
"""


# Tabelas próprias: (chave, valores). Gravam só o que mudou, como as séries.
# Sem PRIMARY KEY: a chave já sai única daqui, e o índice de milhões de linhas pesaria à toa.
TABLES = {
    "vintages": (("series_id", "valid_start", "valid_end", "published_at"), ("value",)),
    "fund_daily": (
        ("cnpj", "subclass", "ref_date"),
        ("net_worth", "quota", "inflow", "outflow", "holders"),
    ),
    "fund_registry": (("cnpj",), ("name", "fund_class", "is_fund_of_funds")),
    "texts": (("kind", "ref_date"), ("title", "body")),
    "statements": (
        ("cnpj", "kind", "ref_date", "version", "field", "start_date", "end_date"),
        ("scope", "received", "value"),
    ),
    "share_counts": (
        ("cnpj", "ref_date", "version"),
        ("common", "preferred", "treasury", "received"),
    ),
    "listings": (("cnpj", "ticker", "ref_date"), ("security",)),
    "companies": (("cnpj",), ("name", "trade_name", "sector", "status", "issuer_status")),
    "filings": (("protocol",), ("cnpj", "delivered", "category", "subject", "link")),
    "insiders": (("cnpj", "ref_date", "version", "role"), ("bought", "sold")),
    "fii_monthly": (
        ("cnpj", "ref_date", "version"),
        (
            "name",
            "isin",
            "segment",
            "mandate",
            "delivered",
            "net_worth",
            "assets",
            "quotas",
            "book_quota",
            "dividend_yield",
            "holders",
        ),
    ),
    "us_tickers": (("cik", "ticker"), ("name",)),
    "us_statements": (("cik", "field", "concept", "start_date", "end_date"), ("value",)),
}


@dataclass(frozen=True)
class NormalizeReport:
    captures: int  # capturas lidas agora
    rows: int  # valores novos ou mudados
    errors: int  # capturas que não puderam ser lidas

    def text(self) -> str:
        text = f"Banco: {self.captures} captura(s) lida(s), {self.rows} valor(es) novo(s)."
        return f"{text} {self.errors} NÃO puderam ser lidas." if self.errors else text


def readable_connectors(
    catalog: SourceCatalog, connectors: dict[str, Callable[[ActiveSource], Connector]] | None
) -> list[Connector]:
    """Fontes com leitura implementada."""
    known = CONNECTORS if connectors is None else connectors
    built = [known[s.id](s) for s in catalog.ativas if s.id in known]
    return [c for c in built if c.parser_version > 0]


def normalize(
    root: Path,
    catalog: SourceCatalog,
    connectors: dict[str, Callable[[ActiveSource], Connector]] | None = None,
) -> NormalizeReport:
    """Lê os brutos novos e atualiza o banco. O chamador tem a trava de execução."""
    path = database_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and _schema_version(path) != SCHEMA_VERSION:
        log_event(logging.WARNING, "estrutura do banco mudou: refazendo tudo")
        return rebuild(root, catalog, connectors)
    return _read_all(root, path, readable_connectors(catalog, connectors))


def rebuild(
    root: Path,
    catalog: SourceCatalog,
    connectors: dict[str, Callable[[ActiveSource], Connector]] | None = None,
) -> NormalizeReport:
    """Refaz num arquivo novo e troca no fim. Se falhar no meio, o banco atual continua valendo."""
    path = database_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name("gii.novo.duckdb")
    _remove(fresh)
    report = _read_all(root, fresh, readable_connectors(catalog, connectors))
    swap_database(fresh, path)
    _remove(fresh)  # sobra só o arquivo de trava
    return report


def forget_source(root: Path, source_id: str) -> None:
    """Apaga do banco as linhas de uma fonte (expurgo)."""
    path = database_path(root)
    if path.exists():
        with open_db(path) as con:
            _clear_source(con, source_id)


# ------------------------------------------------------------------------ passos


def _read_all(root: Path, path: Path, connectors: list[Connector]) -> NormalizeReport:
    with open_db(path) as con:
        ensure_schema(con)
    captures = rows = errors = 0
    for connector in connectors:
        for sidecar in _pending(root, path, connector):
            added = _read_one(path, connector, sidecar)
            captures += 1
            rows += added or 0
            errors += added is None
    return NormalizeReport(captures, rows, errors)


def _pending(root: Path, path: Path, connector: Connector) -> list[Path]:
    """Capturas ainda não lidas, em ordem de tempo na fonte inteira.

    A fonte é refeita do zero se o leitor mudou, se uma captura já lida sumiu do disco ou se
    apareceu uma mais antiga que a última lida (backup restaurado).
    """
    folder = root / "dados" / "brutos" / connector.source_id
    found = {
        f"{connector.source_id}/{p.parent.name}/{p.name.partition('_')[0]}": p
        for p in folder.rglob("*" + SIDECAR)
    }
    stamp = {capture_id: capture_id.rpartition("/")[2] for capture_id in found}
    with open_db(path) as con:
        read = con.execute(
            "SELECT capture_id, parser_version FROM captures WHERE source_id = $id",
            {"id": connector.source_id},
        ).fetchall()
        known = {capture_id for capture_id, _ in read}
        new = set(found) - known
        last = max((c.rpartition("/")[2] for c in known), default="")
        redo = (
            any(version != connector.parser_version for _, version in read)
            or bool(known - set(found))
            or any(stamp[c] < last for c in new)
        )
        if redo:
            log_event(logging.INFO, "fonte relida do início", source_id=connector.source_id)
            _clear_source(con, connector.source_id)
            new = set(found)
    return [found[c] for c in sorted(new, key=lambda c: (stamp[c], c))]


def _read_one(path: Path, connector: Connector, sidecar: Path) -> int | None:
    """Uma captura, uma transação. Devolve quantas linhas mudaram, ou None se a leitura falhou."""
    meta = json.loads(sidecar.read_text("utf-8"))  # leitura e interpretação antes de abrir o banco
    parsed, error = None, None
    try:
        meta, content = read_capture(sidecar)
        parsed = connector.parse(meta, content)
    except Exception as exc:  # uma captura ilegível não impede as seguintes
        error = f"{type(exc).__name__}: {exc}"
        log_event(
            logging.ERROR,
            "captura não pôde ser lida",
            exc,
            source_id=meta["source_id"],
            resource=meta["resource"],
            hint="O bruto está guardado. Corrigido o leitor, ele é relido sozinho.",
        )
    with open_db(path) as con:
        con.execute("BEGIN")
        try:
            rows = store(con, meta, parsed) if parsed else 0
            con.execute(
                "INSERT INTO captures VALUES ($id, $source, $resource, $at, $version, $rows, $e)",
                {
                    "id": meta["capture_id"],
                    "source": meta["source_id"],
                    "resource": meta["resource"],
                    "at": to_db(datetime.fromisoformat(meta["captured_at"])),
                    "version": connector.parser_version,
                    "rows": rows,
                    "e": error,
                },
            )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    return None if error else rows


def store(con, meta: dict, parsed: ParsedCapture) -> int:
    """Grava só o que mudou, com os avisos de qualidade. Roda dentro de uma transação."""
    frame = parsed.observations.reset_index(drop=True)
    frame["position"] = frame.index
    con.register("received_frame", frame)
    con.register("series_frame", parsed.series)
    con.execute(
        "CREATE OR REPLACE TEMP TABLE received AS SELECT series_id, "
        "CAST(valid_start AS DATE) AS valid_start, CAST(valid_end AS DATE) AS valid_end, value, "
        "CAST(published_at AS TIMESTAMP) AS published_at, position FROM received_frame"
    )
    capture_id = meta["capture_id"]
    at = to_db(datetime.fromisoformat(meta["captured_at"]))
    con.execute(_INCOMING, {"at": at, "capture_id": capture_id})
    con.execute(
        "INSERT INTO series SELECT series_id, $source, name, unit, currency, frequency "
        "FROM series_frame ON CONFLICT DO UPDATE SET name = excluded.name, "
        "unit = excluded.unit, currency = excluded.currency, frequency = excluded.frequency",
        {"source": meta["source_id"]},
    )
    check_received(con, capture_id, parsed)
    rows = con.execute(_ONLY_WHAT_CHANGED).fetchall()[0][0]
    if rows:
        check_jumps(con, capture_id)
    con.unregister("received_frame")
    con.unregister("series_frame")
    for table, content in parsed.tables.items():
        rows += _store_table(con, table, content, at, capture_id)
    return rows


def _store_table(con, table: str, content: pd.DataFrame, at: datetime, capture_id: str) -> int:
    keys, values = TABLES[table]
    key_list, value_list = ", ".join(keys), ", ".join(values)
    con.register(
        "table_frame", content.reset_index(drop=True).rename_axis("position").reset_index()
    )
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE incoming_table AS SELECT {key_list}, {value_list} "
        f"FROM table_frame QUALIFY ROW_NUMBER() OVER "
        f"(PARTITION BY {key_list} ORDER BY position DESC) = 1"
    )
    con.unregister("table_frame")
    kinds = {name: kind for name, kind, *_ in con.execute(f"DESCRIBE {table}").fetchall()}
    new = ", ".join(f"CAST(n.{name} AS {kinds[name]}) AS {name}" for name in (*keys, *values))
    changed = " OR ".join(
        f"o.{name} IS DISTINCT FROM CAST(n.{name} AS {kinds[name]})" for name in values
    )
    same = " AND ".join(f"t.{name} = CAST(i.{name} AS {kinds[name]})" for name in keys)
    joined = " AND ".join(f"o.{name} = CAST(n.{name} AS {kinds[name]})" for name in keys)
    return con.execute(
        f"""
        INSERT INTO {table} ({key_list}, {value_list}, available_at, capture_id)
        SELECT {new}, $at, $capture_id FROM incoming_table n
        LEFT JOIN (
          SELECT t.* FROM {table} t SEMI JOIN incoming_table i ON {same}
          QUALIFY ROW_NUMBER() OVER (
            PARTITION BY {", ".join("t." + name for name in keys)} ORDER BY t.available_at DESC) = 1
        ) o ON {joined}
        WHERE o.capture_id IS NULL OR {changed}
        """,
        {"at": at, "capture_id": capture_id},
    ).fetchall()[0][0]


def _clear_source(con, source_id: str) -> None:
    con.execute("BEGIN")
    for table in ("observations", "warnings", *TABLES):
        con.execute(
            f"DELETE FROM {table} WHERE starts_with(capture_id, $prefix)",
            {"prefix": f"{source_id}/"},
        )
    for table in ("series", "captures"):
        con.execute(f"DELETE FROM {table} WHERE source_id = $id", {"id": source_id})
    con.execute("COMMIT")


def _schema_version(path: Path) -> str | None:
    """None se o arquivo não puder ser usado: como o banco é derivado, ele é refeito."""
    try:
        with open_db(path) as con:
            ensure_schema(con)
            query = "SELECT value FROM meta WHERE key = 'schema_version'"
            return con.execute(query).fetchall()[0][0]
    except duckdb.Error as exc:
        log_event(logging.ERROR, "o banco não pôde ser aberto", exc)
        return None


def _remove(path: Path) -> None:
    for file in (path, path.with_name(path.name + ".wal"), path.with_name(path.name + ".lock")):
        file.unlink(missing_ok=True)

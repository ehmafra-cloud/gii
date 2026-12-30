"""Capturas sintéticas, escritas à mão no formato das fontes. Nenhum número é real."""

import json
from datetime import UTC, date, datetime

from gii.core.config import load_config
from gii.data.asof import asof_series
from gii.data.db import database_path, open_db
from gii.data.normalize import normalize
from gii.data.vault import save_capture

TESOURO_HEADER = (
    "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;"
    "PU Compra Manha;PU Venda Manha;PU Base Manha"
)


def at(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=UTC)


def save_sgs(root, when, rows, code=433, resource="recente", window=None) -> None:
    """rows: [('01/11/2026', '0,45')]. window: datas pedidas, como em '01/01/2026'."""
    content = json.dumps([{"data": day, "valor": value} for day, value in rows]).encode()
    first, last = window or (rows[0][0], rows[-1][0])
    url = f"https://x?formato=json&dataInicial={first}&dataFinal={last}"
    save_capture(root, "bcb_sgs", f"sgs_{code}_{resource}", "json", content, when, url, "teste")


def save_tesouro(root, when, lines) -> None:
    content = "\n".join([TESOURO_HEADER, *lines]).encode()
    save_capture(
        root, "tesouro_direto", "precos_e_taxas", "csv", content, when, "https://x", "teste"
    )


def read(root, connectors=None):
    return normalize(root, load_config(root).sources, connectors)


def known(root, series_id, when) -> dict[tuple[date, date], float]:
    with open_db(database_path(root)) as con:
        frame = asof_series(con, series_id, when)
    return {(row.valid_start.date(), row.valid_end.date()): row.value for row in frame.itertuples()}


def table(root, query) -> list[tuple]:
    with open_db(database_path(root)) as con:
        return con.execute(query).fetchall()

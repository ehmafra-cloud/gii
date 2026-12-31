"""Leitura do arquivo anual da B3 (COTAHIST), sem descompactar (A.1)."""

import zipfile
from collections.abc import Callable, Iterator

import numpy as np
import pandas as pd

FIELDS = (  # nome, posição inicial e final no layout oficial (contagem a partir de 1)
    ("tipreg", 1, 2), ("date", 3, 10), ("bdi", 11, 12), ("ticker", 13, 24), ("market", 25, 27),
    ("spec", 40, 49), ("open", 57, 69), ("high", 70, 82), ("low", 83, 95), ("avg", 96, 108),
    ("close", 109, 121), ("bid", 122, 134), ("ask", 135, 147), ("trades", 148, 152),
    ("quantity", 153, 170), ("value", 171, 188), ("strike", 189, 201), ("expiry", 203, 210),
    ("factor", 211, 217), ("isin", 231, 242), ("rights", 243, 245),
)  # fmt: skip
PRICES = ("open", "high", "low", "avg", "close", "bid", "ask")
CASH, CALLS, PUTS = b"010", b"070", b"080"
BLOCK = 200_000


def _blocks(stream, width: int, lines: int) -> Iterator[bytes]:
    """Blocos com linhas inteiras e da mesma largura.

    O arquivo real de 2026 tem um nome gravado em UTF-8 no meio do texto, com um byte a mais. Sem o
    conserto, todas as linhas seguintes sairiam do lugar.
    """
    while block := stream.read(width * lines):
        block += stream.readline()
        whole = len(block) // width * width
        ends = np.frombuffer(block[:whole], dtype="S1").reshape(-1, width)[:, -1]
        if whole != len(block) or not (ends == b"\n").all():
            block = b"".join(_repair(line, width) for line in block.splitlines(keepends=True))
        yield block


def _repair(line: bytes, width: int) -> bytes:
    if len(line) == width:
        return line
    text = line.rstrip(b"\r\n").decode("utf-8", "replace").encode("latin-1", "replace")
    return text.ljust(width - 2)[: width - 2] + b"\r\n"


def scan(path, keep: Callable[[np.ndarray], np.ndarray], lines: int = BLOCK) -> np.ndarray:
    """Linhas de cotação que `keep` escolhe, ainda como texto. Falta a linha final: recusa."""
    kept, last = [], b""
    with zipfile.ZipFile(path) as z:
        info = max(z.infolist(), key=lambda i: i.file_size)
        with z.open(info) as stream:
            header = stream.readline()
            width = len(header)
            if header[:2] != b"00" or width < 246:
                raise ValueError("arquivo da B3 sem o cabeçalho esperado")
            layout = np.dtype(
                {
                    "names": [n for n, _, _ in FIELDS],
                    "formats": [f"S{b - a + 1}" for _, a, b in FIELDS],
                    "offsets": [a - 1 for _, a, _ in FIELDS],
                    "itemsize": width,
                }
            )
            for block in _blocks(stream, width, lines):
                full = len(block) // width * width
                rows = np.frombuffer(block[:full], dtype=layout)
                last = block[full : full + 2] if full < len(block) else bytes(rows["tipreg"][-1])
                rows = rows[rows["tipreg"] == b"01"]
                kept.append(rows[keep(rows)].copy())
    if last != b"99":
        raise ValueError("arquivo da B3 incompleto: falta a linha final")
    return np.concatenate(kept)


def _table(rows: np.ndarray) -> pd.DataFrame:
    factor = rows["factor"].astype(np.int64).clip(1)
    out = {n: np.char.strip(rows[n]).astype("U12") for n in ("bdi", "ticker", "spec", "isin")}
    out["date"] = pd.to_datetime(rows["date"].astype("U8"), format="%Y%m%d")
    out |= {n: rows[n].astype(np.int64) / 100 / factor for n in PRICES}
    out |= {n: rows[n].astype(np.int64) for n in ("trades", "quantity", "rights")}
    out["value"] = rows["value"].astype(np.int64) / 100
    return pd.DataFrame(out)


def read_b3_year(path, lines_per_block: int = BLOCK) -> pd.DataFrame:
    """Todos os papéis do mercado à vista de um arquivo COTAHIST_A{AAAA}.ZIP, em blocos."""
    return _table(scan(path, lambda r: r["market"] == CASH, lines_per_block))


def read_b3_options(path, since: str) -> pd.DataFrame:
    """Opções negociadas a partir de `since` (AAAAMMDD), com preço de exercício e vencimento."""
    limit = since.encode()

    def keep(rows):
        market = (rows["market"] == CALLS) | (rows["market"] == PUTS)
        return market & (rows["date"] >= limit)

    rows = scan(path, keep)
    table = _table(rows).drop(columns=["rights", "bdi"])
    factor = rows["factor"].astype(np.int64).clip(1)
    table["strike"] = rows["strike"].astype(np.int64) / 100 / factor
    table["expiry"] = pd.to_datetime(rows["expiry"].astype("U8"), format="%Y%m%d", errors="coerce")
    table["call"] = rows["market"] == CALLS
    return table

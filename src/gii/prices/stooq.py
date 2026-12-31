"""Preços dos EUA: o arquivo do Stooq até o fim de 2026 e, depois, o BDR negociado na B3."""

import logging
import re
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from gii.core.clock import to_local
from gii.core.logs import log_event
from gii.prices.bdr import bdr_ratio
from gii.prices.cache import _index, _save, _save_index, _stamp, cache_folder
from gii.prices.market import Market

NAME = re.compile(r"data/daily/us/(?:nasdaq|nyse|nysemkt) stocks/.*?([a-z0-9._-]+)\.us\.txt", re.I)
KEEP = 252 * 4  # pregões guardados por papel
MIN_VALUE = 3_000_000.0  # US$ por dia, mediana dos últimos 3 meses
LINE = 100  # bytes: uma linha do arquivo tem menos do que isso
OVERLAP = 250  # pregões em comum para achar a paridade
MIN_TRADES = 20
STALE = 7
SAME_NOISE = 0.03  # espalhamento da paridade: outro papel fica muito acima disto
SAME_DAYS = 120
KNOWN_BDRS = {  # código que não lembra o dos EUA. O preço ainda precisa confirmar o par.
    "ABUD": "BUD", "AMZO": "AMZN", "ATTB": "T", "AXPB": "AXP", "BERK": "BRK-B", "BLAK": "BLK",
    "BMYB": "BMY", "BOAC": "BAC", "BOEI": "BA", "CATP": "CAT", "CHVX": "CVX", "COCA": "KO",
    "COLG": "CL", "COPH": "COP", "COWC": "COST", "CTGP": "C", "DEEC": "DE", "DISB": "DIS",
    "EXXO": "XOM", "FDMO": "F", "GEOO": "GE", "GMCO": "GM", "GOGL": "GOOGL", "GOGL35": "GOOG",
    "GSGI": "GS", "HOME": "HD", "IBMB": "IBM", "ITLC": "INTC", "JNJB": "JNJ", "JPMC": "JPM",
    "KHCB": "KHC", "LILY": "LLY", "LMTB": "LMT", "MCDC": "MCD", "MRCK": "MRK", "MSBR": "MS",
    "MSCD": "MA", "MUTC": "MU", "NVDC": "NVDA", "PEPB": "PEP", "PFIZ": "PFE", "PGCO": "PG",
    "PHMO": "PM", "SBUB": "SBUX", "SSFO": "CRM", "TSMC": "TSM", "TXSA": "TXN", "UNHH": "UNH",
    "VERZ": "VZ", "VISA": "V", "WALM": "WMT", "WFCO": "WFC",
}  # fmt: skip


def refresh_us(root: Path, path: Path | None) -> bool:
    """Lê o arquivo do Stooq uma vez. Volta True se o cache existe no fim."""
    folder = cache_folder(root)
    target = folder / "eua.parquet"
    if path is None:
        return target.is_file()
    folder.mkdir(parents=True, exist_ok=True)
    known, stamp = _index(root), _stamp(path)
    if known.get("eua") == stamp and target.is_file():
        return True
    try:
        _save(read_stooq(path), target)
    except Exception as exc:  # arquivo cortado ou de outro formato
        log_event(logging.ERROR, "arquivo do Stooq não pôde ser lido", exc, resource=path.name)
        return target.is_file()
    _save_index(folder, known | {"eua": stamp})
    return True


def read_stooq(path: Path) -> pd.DataFrame:
    """Fechamento ajustado e volume em US$ das ações com liquidez. Só o fim de cada arquivo."""
    parts = []
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            match = NAME.fullmatch(info.filename)
            if not match or info.file_size < 60 * 40:
                continue
            tail = archive.read(info)[-KEEP * LINE :]
            lines = tail.split(b"\n")[1:]  # a primeira pode estar cortada, ou é o cabeçalho
            rows = [x.rstrip(b"\r").split(b",") for x in lines if x.count(b",") >= 8][-KEEP:]
            if len(rows) < 40:
                continue
            day = np.array([r[2] for r in rows], dtype="S8").astype("U8")
            numbers = np.array([[r[4], r[5], r[6], r[7], r[8]] for r in rows], dtype="S24").astype(
                float
            )
            value = numbers[:, 3] * numbers[:, 4]
            if np.median(value[-63:]) < MIN_VALUE:
                continue
            parts.append(
                pd.DataFrame(
                    {
                        "date": pd.to_datetime(day, format="%Y%m%d"),
                        "ticker": match[1].upper(),
                        "open": numbers[:, 0],
                        "high": numbers[:, 1],
                        "low": numbers[:, 2],
                        "close": numbers[:, 3],
                        "value": value,
                    }
                )
            )
    if not parts:
        raise ValueError("nenhuma ação dos EUA reconhecida no arquivo do Stooq")
    return pd.concat(parts, ignore_index=True)


def bdr_candidates(root: str, tickers: set[str]) -> list[str]:
    """'M1TA' é META e 'A1MD' é AMD: o algarismo troca uma letra ou só completa o código."""
    found = {root} | {t for t in tickers if len(root) == 4 and t.startswith(root)}
    if any(c.isdigit() for c in root):
        without = re.sub(r"\d", "", root)
        shape = re.compile("".join("[A-Z]" if c.isdigit() else c for c in root))
        found |= {without} | {t for t in tickers if shape.fullmatch(t)}
    return sorted(found & tickers)


def load_us(
    root: Path, known_at: datetime, local: Market | None, dollar: pd.Series | None
) -> tuple[Market, dict[str, str]] | None:
    """(papéis dos EUA, papel -> BDR). Depois do fim do arquivo, o retorno vem do BDR em dólar."""
    path = cache_folder(root) / "eua.parquet"
    if not path.is_file():
        return None
    limit = pd.Timestamp(to_local(known_at).date()) - pd.Timedelta(days=1)
    data = pd.read_parquet(path)
    data = data[data["date"] <= limit]
    if data.empty:
        return None
    tables = {
        n: data.pivot(index="date", columns="ticker", values=n)
        for n in ("open", "high", "low", "close", "value")
    }
    pairs = {}
    if local is not None and dollar is not None:
        pairs = match_bdrs(tables["close"], local, dollar)
        tables = _extend(tables, local, dollar, pairs, limit)
    close = tables["close"]
    dates, ids = pd.DatetimeIndex(close.index), list(close.columns)
    shape = close.shape
    info = pd.DataFrame({"tipo": "us", "isin": "", "spec": ""}, index=ids)

    def array(name: str) -> np.ndarray:
        return tables[name].to_numpy("float32")

    market = Market(
        dates=dates,
        ids=ids,
        info=info,
        close=array("close"),
        adjusted=array("close"),
        value=np.nan_to_num(array("value")),
        trades=np.zeros(shape, "float32"),
        spread=np.full(shape, np.nan, "float32"),
        high=array("high"),
        low=array("low"),
        open=array("open"),
        broken=np.zeros(shape, "int16"),
        events=pd.DataFrame(),
    )
    return market, pairs


def match_bdrs(close: pd.DataFrame, local: Market, dollar: pd.Series) -> dict[str, str]:
    """Só aceita o par quando uma paridade explica os preços dos dois lados (A.3)."""
    tickers, pairs = set(close.columns), {}
    rate = dollar[~dollar.index.duplicated()].astype("float64")
    for n in local.of_kind("bdr"):
        name = local.ids[n]
        base = re.sub(r"\d{2}$", "", name)
        known = KNOWN_BDRS.get(name) or KNOWN_BDRS.get(base)
        options = [known] if known in tickers else bdr_candidates(base, tickers)
        if not options:
            continue
        mine = pd.Series(local.close[:, n].astype("float64"), index=local.dates)
        for option in options:
            both = pd.DataFrame({"b": mine, "s": close[option], "d": rate}).dropna().tail(OVERLAP)
            if same_company(both):
                pairs[option] = name
                break
    return pairs


def same_company(both: pd.DataFrame) -> bool:
    """A paridade é uma fração conhecida (A.3) ou, com provento ou cisão no meio, quase não varia."""
    bdr, stock, rate = (both[n].to_numpy() for n in "bsd")
    if len(both) >= 40 and bdr_ratio(bdr, stock, rate):
        return True
    gap = np.log(bdr) - np.log(stock) - np.log(rate)
    return len(both) >= SAME_DAYS and mad(gap) < SAME_NOISE


def mad(values: np.ndarray) -> float:
    return float(1.4826 * np.median(np.abs(values - np.median(values))))


def _extend(tables, local: Market, dollar: pd.Series, pairs: dict[str, str], limit) -> dict:
    """Continua a série de cada ação com o BDR. Sem BDR com negócios, fica sem preço recente."""
    last = tables["close"].index[-1]
    days = local.dates[(local.dates > last) & (local.dates <= limit)]
    if not len(days):
        return tables
    rate = dollar.reindex(local.dates, method="ffill", limit=5)
    price = pd.DataFrame(index=days, columns=tables["close"].columns, dtype="float64")
    value = pd.DataFrame(0.0, index=days, columns=price.columns)
    typical = tables["value"].tail(63).median()
    for stock, bdr in pairs.items():
        n = local.column(bdr)
        level = pd.Series(local.adjusted[:, n].astype("float64"), index=local.dates) / rate
        start = level[:last].dropna().tail(1)
        if start.empty or (last - start.index[-1]).days > STALE:
            continue
        base = float(tables["close"][stock].dropna().iloc[-1])
        price[stock] = base * level.reindex(days) / float(start.iloc[0])
        busy = local.trades[local.dates.isin(days), n] >= MIN_TRADES
        value[stock] = np.where(busy, typical[stock], 0.0)
    out = {n: pd.concat([tables[n], price]) for n in ("open", "high", "low", "close")}
    out["value"] = pd.concat([tables["value"], value])
    return out

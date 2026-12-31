"""Preços ajustados por desdobramento, de todos os papéis, em tabelas de dia por papel."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from gii.core.clock import to_local
from gii.prices.cache import cached_years, load_year
from gii.prices.events import split_factor

KINDS = {  # (código BDI, começo da especificação) -> tipo
    # 05 a 08 e 58: empresa em recuperação, sob sanção ou em outra situação especial. Sem elas,
    # as piores quedas (OGX, Azul) sumiriam da história e todo teste pareceria melhor.
    "acao": (("02", "05", "06", "07", "08", "58"), ("ON", "PN", "UNT")),
    "fii": (("12", "58"), ("CI",)),
    "etf": (("14", "02"), ("CI",)),  # de agosto a dezembro de 2019, os ETFs vieram com 02
    "bdr": (("34", "35"), ("DR",)),
    "bdr_etf": (("36",), ("DRE",)),
}
MIN_VALUE = 50_000.0  # R$ por dia, no melhor ano: abaixo disso o papel não entra em nada
MIN_DAYS = 40
RENAME_GAP = 30  # dias entre o fim de um código e o começo do outro, com o mesmo ISIN
EX_MARK = re.compile(r"E([A-Z]{1,3})")
SMALL_RIGHT = {"provento_em_dinheiro", "sem_ajuste", "subscricao"}

ShareChange = Callable[[str, pd.Timestamp, float], float | None]  # papel, dia, salto do preço


@dataclass
class Market:
    """Uma coluna por papel. `ret`: retorno de preço em log, NaN no dia sem negócio ou de quebra."""

    dates: pd.DatetimeIndex
    ids: list[str]
    info: pd.DataFrame  # índice: papel. tipo, isin, spec, inicio, fim, quebras
    close: np.ndarray  # preço negociado, sem ajuste
    adjusted: np.ndarray  # preço na base de hoje
    value: np.ndarray  # volume do dia em R$
    trades: np.ndarray
    spread: np.ndarray  # (venda - compra) / meio
    high: np.ndarray
    low: np.ndarray
    open: np.ndarray
    broken: np.ndarray  # quantas quebras houve até o dia
    events: pd.DataFrame
    _place: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._place = {name: n for n, name in enumerate(self.ids)}

    def __contains__(self, name: str) -> bool:
        return name in self._place

    def column(self, name: str) -> int:
        return self._place[name]

    def of_kind(self, *kinds: str) -> np.ndarray:
        return np.flatnonzero(self.info["tipo"].isin(kinds).to_numpy())

    def series(self, name: str) -> pd.Series:
        """Preço ajustado do papel, a partir da última quebra."""
        n = self._place[name]
        values = pd.Series(self.adjusted[:, n].astype("float64"), index=self.dates).dropna()
        clean = self.broken[:, n] == self.broken[-1, n]
        return values[clean[self.dates.isin(values.index)]]


def kind_of(bdi: str, spec: str) -> str:
    """O tipo sai da especificação; o código BDI só separa os que têm a mesma sigla."""
    if spec.startswith("DRE"):
        return "bdr_etf"
    if spec.startswith("DR"):
        return "bdr"
    for kind, (codes, starts) in KINDS.items():
        if bdi in codes and spec.startswith(starts):
            return kind
    return ""


def ex_flags(spec: str) -> str:
    """'ON  EDJ NM' vira 'DJ': os direitos que saíram do papel naquele dia."""
    found = [m[1] for part in spec.split()[1:] if (m := EX_MARK.fullmatch(part))]
    return "".join(found)


def load_market(
    root: Path,
    known_at: datetime,
    share_change: ShareChange | None = None,
    always: frozenset[str] = frozenset(),
) -> Market | None:
    """Lê o cache até `known_at`. O pregão de hoje só vale depois do fechamento (19h)."""
    now = to_local(known_at)
    limit = pd.Timestamp(now.date())
    if now.hour < 19:
        limit -= pd.Timedelta(days=1)
    parts = []
    for year in cached_years(root):
        if year > limit.year:
            continue
        table = load_year(root, year)
        table = table[table["date"] <= limit]
        table = _useful(table, always)
        if len(table):
            parts.append(table)
    if not parts:
        return None
    data = pd.concat(parts, ignore_index=True)
    return build_market(data, share_change)


def _useful(table: pd.DataFrame, always: frozenset[str]) -> pd.DataFrame:
    """Tipos conhecidos com volume mediano mínimo no ano, mais os do mapa de ativos."""
    pairs = table[["bdi", "spec"]].drop_duplicates()
    kinds = {(b, s): kind_of(b, s) for b, s in pairs.itertuples(index=False)}
    table = table.assign(kind=[kinds[p] for p in zip(table["bdi"], table["spec"], strict=True)])
    table = table[table["kind"] != ""]
    middle = table.groupby("ticker")["value"].transform("median")
    return table[(middle >= MIN_VALUE) | table["ticker"].isin(always)]


def build_market(data: pd.DataFrame, share_change: ShareChange | None = None) -> Market:
    if "kind" not in data:
        data = _useful(data, frozenset())
    data = data.sort_values(["ticker", "date", "value"]).drop_duplicates(
        ["ticker", "date"], keep="last"
    )
    data["id"] = data["ticker"].map(_renamed(data)).to_numpy()
    data = data.sort_values(["id", "date", "value"]).drop_duplicates(["id", "date"], keep="last")
    days = data.groupby("id")["date"].transform("size")
    data = data[days >= MIN_DAYS].reset_index(drop=True)
    dates = pd.DatetimeIndex(np.sort(data["date"].unique()))
    ids = sorted(data["id"].unique())
    row = dates.get_indexer(data["date"])
    column = pd.Index(ids).get_indexer(data["id"])

    def table(values: np.ndarray, empty: float = np.nan) -> np.ndarray:
        out = np.full((len(dates), len(ids)), empty, dtype="float32")
        out[row, column] = values
        return out

    factor, events = _factors(data, dates, row, share_change)
    broken = np.zeros((len(dates), len(ids)), dtype="int16")
    np.add.at(broken, (row, column), np.isnan(factor).astype("int16"))
    broken = np.cumsum(broken, axis=0, dtype="int16")
    # Um papel de hoje vale o produto dos fatores que vieram depois.
    step = np.log(np.where(np.isfinite(factor), factor, 1.0))
    total = pd.Series(step).groupby(data["id"].to_numpy()).cumsum().to_numpy()
    last = pd.Series(total).groupby(data["id"].to_numpy()).transform("last").to_numpy()
    scale = np.exp(total - last)
    middle = (data["bid"] + data["ask"]) / 2
    spread = ((data["ask"] - data["bid"]) / middle).where(
        (data["bid"] > 0) & (data["ask"] > data["bid"])
    )
    newest = data.groupby("id").last()
    grouped = data.groupby("id")["date"]
    info = pd.DataFrame(
        {
            "tipo": newest["kind"],
            "isin": newest["isin"],
            "spec": newest["spec"].str.split().str[0],
            "inicio": grouped.first(),
            "fim": grouped.last(),
        }
    ).loc[ids]
    return Market(
        dates=dates,
        ids=ids,
        info=info,
        close=table(data["close"].to_numpy()),
        adjusted=table(data["close"].to_numpy() * scale),
        value=table(data["value"].to_numpy(), 0.0),
        trades=table(data["trades"].to_numpy(), 0.0),
        spread=table(spread.to_numpy("float64")),
        high=table(data["high"].to_numpy() * scale),
        low=table(data["low"].to_numpy() * scale),
        open=table(data["open"].to_numpy() * scale),
        broken=broken,
        events=events,
    )


def _renamed(data: pd.DataFrame) -> dict[str, str]:
    """Troca de código: o mesmo ISIN some num código e aparece em outro poucos dias depois."""
    spans = data.groupby(["isin", "ticker"])["date"].agg(["min", "max"]).reset_index()
    follows: dict[str, str] = {}
    for _, group in spans[spans["isin"].duplicated(keep=False)].groupby("isin"):
        rows = group.sort_values("min").to_dict("records")
        for old, new in zip(rows, rows[1:], strict=False):
            gap = (new["min"] - old["max"]).days
            if 0 < gap <= RENAME_GAP:
                follows[old["ticker"]] = new["ticker"]
    final = {}
    for ticker in data["ticker"].unique():
        name, seen = ticker, {ticker}
        while name in follows and follows[name] not in seen:
            name = follows[name]
            seen.add(name)
        final[ticker] = name
    return final


def _factors(
    data: pd.DataFrame, dates: pd.DatetimeIndex, row: np.ndarray, share_change: ShareChange | None
) -> tuple[np.ndarray, pd.DataFrame]:
    """Fator de cada dia de evento; NaN onde a série quebra."""
    same = data["id"].eq(data["id"].shift()).to_numpy()
    before = data["close"].shift().where(same)
    gap = np.log(data["open"] / before).to_numpy()
    changed = same & data["rights"].ne(data["rights"].shift()).to_numpy()
    liquid = (data["trades"] >= 100).to_numpy() & ~changed & np.isfinite(gap)
    market_gap = (
        pd.Series(gap[liquid]).groupby(row[liquid]).median().reindex(range(len(dates))).fillna(0.0)
    ).to_numpy()
    quiet = pd.Series(np.where(changed, np.nan, gap - market_gap[row])).abs()
    # Desvio típico do papel, robusto, com a história inteira dele.
    sigma = (quiet.groupby(data["id"].to_numpy()).transform("median") * 1.4826).clip(lower=0.003)
    factor = np.ones(len(data))
    found = []
    opens, closes = data["open"].to_numpy(), before.to_numpy()
    names, days, specs = data["id"].to_numpy(), data["date"].to_numpy(), data["spec"].to_numpy()
    for n in np.flatnonzero(changed & np.isfinite(gap)):
        day = pd.Timestamp(days[n])
        move = float(gap[n] - market_gap[row[n]])
        change = share_change(names[n], day, move) if share_change else None
        flags = ex_flags(specs[n])
        factor[n], reason = split_factor(
            closes[n], opens[n], market_gap[row[n]], float(sigma[n]), change, flags
        )
        if reason not in SMALL_RIGHT:
            found.append((names[n], day, factor[n], reason, flags, float(np.exp(gap[n]))))
    columns = ["papel", "dia", "fator", "motivo", "marca", "abertura_sobre_fechamento"]
    return factor, pd.DataFrame(found, columns=columns)

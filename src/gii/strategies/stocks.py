"""Estratégias de ranking: nota, teste mensal com custo e candidatos de hoje (seção 13.3)."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from gii.companies.features import YEAR, Cross
from gii.core.config import Costs, Signal, Strategy

LEAST = {"acao": 24, "fii": 15}  # papéis com nota: abaixo disso, o mês não conta
TOP = 1 / 3
FAST = 1  # executa no fechamento do dia seguinte
ILLIQUID = 0.5  # sem compra e venda no arquivo: supõe meia vez a mais que a mediana do dia


def score(table: pd.DataFrame, signal: Signal) -> pd.Series:
    """Nota de 0 a 100: média das posições. Exige pelo menos metade das medidas."""
    total, weight = pd.Series(0.0, index=table.index), pd.Series(0.0, index=table.index)
    for name, sign in signal.items():
        if name not in table:
            continue
        place = 100 * (table[name] * np.sign(sign)).rank(pct=True)
        known = place.notna()
        total += place.fillna(0.0) * abs(sign)
        weight += known * abs(sign)
    need = sum(abs(s) for s in signal.values()) / 2
    return (total / weight.where(weight >= need)).where(weight > 0)


def passes(table: pd.DataFrame, strategy: Strategy) -> pd.Series:
    good = pd.Series(True, index=table.index)
    for name, least in strategy.filtro.items():
        place = 100 * table[name].rank(pct=True) if name in table else pd.Series(0, table.index)
        good &= place >= least
    return good


@dataclass(frozen=True)
class Walk:
    """Resultado mês a mês, em %. A referência é a média do mesmo universo."""

    months: pd.PeriodIndex
    top: np.ndarray  # terço de cima, depois do custo
    universe: np.ndarray
    long_short: np.ndarray  # terço de cima menos o de baixo, sem custo
    cost: np.ndarray
    turnover: float  # parte da carteira trocada por mês
    beat_median: float | None  # % dos papéis do topo que venceram a mediana em 12 meses

    @property
    def excess(self) -> np.ndarray:
        return self.top - self.universe

    @property
    def years(self) -> float:
        return len(self.top) / 12


class _Month:
    """A tabela de um mês em vetores: 40 testes leem os mesmos números."""

    def __init__(self, table: pd.DataFrame, place: list[int], income: pd.Series) -> None:
        table = table.sort_index()  # empate se resolve pela ordem do código
        self.table = table
        self.size = len(table)
        self.place = np.array(place, int)
        self.income = income.reindex(table.index).to_numpy("float64")
        self.spread = table["spread"].to_numpy("float64") if self.size else np.array([])
        self._rank: dict[str, np.ndarray | None] = {}

    def rank(self, name: str) -> np.ndarray | None:
        if name not in self._rank:
            found = None
            if name in self.table:
                found = 100 * self.table[name].rank(pct=True).to_numpy("float64")
            self._rank[name] = found
        return self._rank[name]

    def score(self, signal: Signal) -> np.ndarray:
        """O mesmo que `score`, com as posições guardadas."""
        total, weight = np.zeros(self.size), np.zeros(self.size)
        for name, sign in signal.items():
            place = self.rank(name)
            if place is None:
                continue
            if sign < 0:  # a posição invertida: maior vira menor, com o mesmo empate médio
                known = np.isfinite(place)
                place = 100 * (known.sum() + 1) / max(known.sum(), 1) - place
            known = np.isfinite(place)
            total += np.where(known, place, 0.0) * abs(sign)
            weight += known * abs(sign)
        need = sum(abs(s) for s in signal.values()) / 2
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where((weight >= need) & (weight > 0), total / weight, np.nan)

    def passes(self, strategy: Strategy) -> np.ndarray:
        good = np.ones(self.size, bool)
        for name, least in strategy.filtro.items():
            place = self.rank(name)
            good &= False if place is None else place >= least
        return good


class Backtest:
    def __init__(self, cross: Cross, costs: Costs, kind: str = "acao") -> None:
        self.cross, self.costs, self.kind = cross, costs, kind
        rows = [r for r in cross.month_ends if r >= YEAR]
        self.rows = [r for r in rows if r + FAST < len(cross.market.dates)]
        self._returns: dict[tuple[int, int], np.ndarray] = {}
        self._months: dict[int, _Month] = {}

    def month(self, row: int) -> _Month:
        if row not in self._months:
            table = self.cross.at(row, self.kind).sort_index()
            place = [self.cross.market.column(t) for t in table.index]
            self._months[row] = _Month(table, place, self._income(table))
        return self._months[row]

    def forward(self, row: int, end: int) -> np.ndarray:
        """Retorno de todos os papéis entre dois dias, em %. Quem saiu da bolsa conta até o fim.

        A série que quebra no meio (evento ambíguo) não tem retorno.
        """
        key = row, end
        if key not in self._returns:
            m = self.cross.market
            start, stop = min(row + FAST, len(m.dates) - 1), min(end + FAST, len(m.dates) - 1)
            piece = self.cross.log[start : stop + 1]
            seen = np.isfinite(piece)
            last = len(piece) - 1 - np.argmax(seen[::-1], axis=0)
            final = piece[last, np.arange(piece.shape[1])]
            with np.errstate(invalid="ignore"):
                value = 100 * np.expm1(final - piece[0])
            value[~seen[0]] = np.nan
            value[m.broken[stop] != m.broken[start]] = np.nan
            self._returns[key] = value
        return self._returns[key]

    def walk(self, signal: Signal, strategy: Strategy) -> Walk | None:
        market = self.cross.market
        months, tops, wholes, gaps, costs, turns, beats = [], [], [], [], [], [], []
        before: set[int] = set()
        for n, row in enumerate(self.rows[:-1]):
            end, month = self.rows[n + 1], self.month(row)
            if month.size < LEAST[self.kind]:
                before = set()
                continue
            mark = np.where(month.passes(strategy), month.score(signal), np.nan)
            future = self.forward(row, end)[month.place] + month.income / 12
            usable = np.flatnonzero(np.isfinite(mark) & np.isfinite(future))
            if len(usable) < LEAST[self.kind]:
                before = set()
                continue
            size = max(int(round(len(usable) * TOP)), 5)
            order = usable[np.argsort(-mark[usable], kind="stable")]
            chosen, bottom = order[:size], order[-size:]
            now = set(month.place[chosen].tolist())
            changed = len(now - before) / size
            cost = self._cost(month.spread[chosen], changed)
            months.append(market.dates[end].to_period("M"))
            tops.append(float(future[chosen].mean()) - cost)
            wholes.append(float(future[usable].mean()))
            gaps.append(float(future[chosen].mean() - future[bottom].mean()))
            costs.append(cost)
            if before:
                turns.append(changed)
            before = now
            if n + 12 < len(self.rows):
                year = self.forward(row, self.rows[n + 12])[month.place]
                kept = year[chosen][np.isfinite(year[chosen])]
                if len(kept) >= 5:
                    beats.append(float((kept > np.nanmedian(year[usable])).mean()))
        if len(tops) < 12:
            return None
        return Walk(
            pd.PeriodIndex(months),
            np.array(tops),
            np.array(wholes),
            np.array(gaps),
            np.array(costs),
            float(np.mean(turns)) if turns else 1.0,
            100 * float(np.mean(beats)) if beats else None,
        )

    def _income(self, table: pd.DataFrame) -> pd.Series:
        """Proventos estimados pelos dos últimos 12 meses. Sem dado, zero."""
        name = "proventos" if self.kind == "acao" else "fii_rendimento"
        if name not in table:
            return pd.Series(0.0, index=table.index)
        return table[name].clip(0, 20).fillna(0.0)

    def _cost(self, spread: np.ndarray, changed: float) -> float:
        """Entrada e saída: metade da diferença entre as duas pontas mais as taxas, dos dois lados."""
        fees = (self.costs.acoes if self.kind == "acao" else self.costs.fiis).taxa_bolsa_pct
        known = np.isfinite(spread)
        middle = float(np.median(spread[known])) if known.any() else 1.0
        spread = np.where(known, spread, middle * (1 + ILLIQUID))
        spread = np.maximum(spread, self.costs.spread_minimo_pct)
        return 2 * changed * (float(spread.mean()) / 2 + fees)

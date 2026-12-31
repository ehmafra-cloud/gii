"""Regressão direta: o valor no prazo contra poucos indicadores conhecidos hoje."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gii.core.clock import to_local
from gii.core.config import Target
from gii.forecast.history import History
from gii.forecast.targets import measured, shift_back

RIDGE = 6.0
MIN_ROWS = 60
MAX_ROWS = 300
MAX_BACK = 480
FEATURES = {  # alvo: (indicador, transformação). n: nível; d3 e d12: variação em meses
    "br_ipca": (("br_nucleo", "n"), ("br_dolar", "d3"), ("gl_indice_commodities", "d3")),
    "br_ipca_12m": (
        ("br_focus_ipca_12m", "n"),
        ("br_nucleo_12m", "n"),
        ("br_dolar", "d12"),
        ("gl_indice_commodities", "d12"),
        ("br_selic", "n"),
    ),
    "br_selic": (("br_juro_pre_1a", "n"), ("br_ipca_12m", "n"), ("br_focus_ipca_12m", "n")),
    "br_desemprego": (("br_ibcbr", "d12"), ("br_selic", "n")),
    "br_pib": (("br_ibcbr", "d3"), ("br_ibcbr", "d12"), ("gl_cli_brasil", "n"), ("br_selic", "n")),
    "us_cpi_12m": (("us_cpi_nucleo_12m", "n"), ("gl_petroleo", "d12"), ("us_desemprego", "n")),
    "us_desemprego": (("us_inclinacao_3m", "n"), ("us_premio_credito", "n"), ("us_emprego", "d3")),
    "us_juro_3m": (("us_juro_2a", "n"), ("us_cpi_12m", "n"), ("us_desemprego", "n")),
    "us_pib_nivel": (("us_industria", "d3"), ("us_premio_credito", "n"), ("us_emprego", "d3")),
}


@dataclass
class _Cases:
    """Uma linha por mês do passado, da mais recente para a mais antiga."""

    days: list[pd.Timestamp]
    x: np.ndarray  # NaN na linha inteira quando faltou dado
    y: np.ndarray
    known: np.ndarray  # quando o resultado ficou conhecido


@dataclass
class DirectModel:
    """Uma regressão por alvo e prazo, refeita em cada data só com o passado."""

    history: History
    _rows: dict = field(default_factory=dict)
    _cases: dict = field(default_factory=dict)

    def predict(
        self, history: History, target: Target, day: pd.Timestamp, goal: pd.Timestamp
    ) -> float:
        if target.id not in FEATURES or target.indicador not in self._usable(target):
            return np.nan
        x = self._features(target, day)
        if x is None:
            return np.nan
        months = (goal.year - day.year) * 12 + goal.month - day.month
        cases = self._past(target, months)
        # O que se sabia em `day`: resultado já publicado, e origem anterior a ele.
        use = (cases.known <= day.to_datetime64()) & np.isfinite(cases.y)
        use &= np.isfinite(cases.x).all(1)
        xs, ys = cases.x[use][:MAX_ROWS], cases.y[use][:MAX_ROWS]
        if len(ys) < MIN_ROWS:
            return np.nan
        mean, size = xs.mean(0), np.maximum(xs.std(0), 1e-9)
        z = (xs - mean) / size
        level = ys.mean()
        beta = np.linalg.solve(z.T @ z + RIDGE * np.eye(z.shape[1]), z.T @ (ys - level))
        guess = float(level + (x - mean) / size @ beta)
        low, high = ys.min(), ys.max()
        return float(np.clip(guess, low - 0.25 * (high - low), high + 0.25 * (high - low)))

    def _usable(self, target: Target) -> tuple[str, ...]:
        names = (target.indicador, *(name for name, _ in FEATURES[target.id]))
        return names if all(self.history.monthly(n) is not None for n in names) else ()

    def _features(self, target: Target, day: pd.Timestamp) -> np.ndarray | None:
        key = target.id, day
        if key not in self._rows:
            self._rows[key] = self._build(target, day)
        return self._rows[key]

    def _build(self, target: Target, day: pd.Timestamp) -> np.ndarray | None:
        data = self.history.monthly(target.indicador)
        known = measured(data.at(day), target.medida)
        if len(known) < 4:
            return None
        row = [float(known.iloc[-1]), float(known.iloc[-2]), float(known.iloc[-4])]
        for name, kind in FEATURES[target.id]:
            values = self.history.monthly(name).at(day).to_numpy("float64")
            back = {"n": 0, "d3": 3, "d12": 12}[kind]
            if len(values) <= back:
                return None
            if back and (values > 0).all():
                row.append(100 * float(np.log(values[-1] / values[-1 - back])))
            else:
                row.append(float(values[-1] - (values[-1 - back] if back else 0.0)))
        return np.array(row)

    def _past(self, target: Target, months: int) -> _Cases:
        """Todas as origens do passado de uma vez. Quem chama filtra pelo que já era conhecido."""
        key = target.id, months
        if key in self._cases:
            return self._cases[key]
        data = self.history.monthly(target.indicador)
        actual = measured(data.values, target.medida)
        known = pd.Series(data.known, index=data.values.index)
        quarterly = len(actual) > 1 and (actual.index[-1] - actual.index[-2]).days > 80
        width = 3 + len(FEATURES[target.id])
        today = pd.Timestamp(to_local(self.history.panel.known_at).date())
        days, xs, ys, when = [], [], [], []
        for back in range(1, MAX_BACK, 3 if quarterly else 1):
            then = shift_back(today, back, self.history.anchor)
            goal = then + pd.offsets.MonthEnd(0) + pd.offsets.MonthEnd(months)
            if quarterly:
                goal = goal + pd.offsets.QuarterEnd(0)
            goal = goal.normalize()
            if goal < actual.index[0]:
                break
            row = self._features(target, then) if goal in actual.index else None
            days.append(then)
            xs.append(row if row is not None else np.full(width, np.nan))
            ys.append(float(actual[goal]) if goal in actual.index else np.nan)
            when.append(known[goal] if goal in known.index else pd.NaT)
        self._cases[key] = _Cases(
            days,
            np.array(xs).reshape(-1, width),
            np.array(ys, dtype="float64"),
            np.array(when, dtype="datetime64[ns]"),
        )
        return self._cases[key]

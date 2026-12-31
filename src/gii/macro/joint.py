"""Prepara os dados do modelo conjunto e guarda estimação, trajetórias e previsões."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gii.core.config import Target
from gii.forecast.history import History
from gii.macro.bvar import (
    block_posterior,
    choose_tightness,
    conditional_mean,
    simulate,
)

LAGS = 6
PANDEMIC = (pd.Timestamp(2020, 3, 31), pd.Timestamp(2020, 8, 31))
PANDEMIC_WEIGHT = 0.15
MIN_MONTHS = 96
MAX_EDGE = 6  # meses em que uma variável pode estar atrasada em relação às outras


@dataclass(frozen=True)
class Variable:
    name: str
    indicator: str
    log: bool  # 100 x logaritmo
    outside: bool  # mundo e EUA: não reage ao Brasil


VARIABLES = (
    Variable("commodities", "gl_indice_commodities", True, True),
    Variable("us_atividade", "us_industria", True, True),
    Variable("us_inflacao", "us_cpi_12m", False, True),
    Variable("us_juro_curto", "us_juro_3m", False, True),
    Variable("us_juro_10a", "us_juro_10a", False, True),
    Variable("us_credito", "us_premio_credito", False, True),
    Variable("br_atividade", "br_ibcbr", True, False),
    Variable("br_inflacao", "br_ipca_12m", False, False),
    Variable("br_selic", "br_selic", False, False),
    Variable("br_dolar", "br_dolar", True, False),
    Variable("br_bolsa", "at_bolsa_br", True, False),
)
PROXIES = {"us_atividade": "us_emprego"}  # usada se a principal não existir


@dataclass
class Fit:
    names: list[str]
    data: np.ndarray  # parte sem buracos
    last: pd.Timestamp  # último mês sem buracos
    edge: np.ndarray  # meses seguintes, com NaN no que falta
    b: np.ndarray
    sigma: np.ndarray

    def imposed(self, horizon: int) -> np.ndarray:
        full = np.full((horizon, len(self.names)), np.nan)
        rows = min(len(self.edge), horizon)
        full[:rows] = self.edge[:rows]
        return full


@dataclass
class JointModel:
    history: History
    used: list[Variable] = field(default_factory=list)
    _tight: dict[int, float] = field(default_factory=dict)
    _fits: dict[pd.Timestamp, Fit | None] = field(default_factory=dict)
    _paths: dict[pd.Timestamp, tuple[pd.Timestamp, np.ndarray, list[str]] | None] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:
        for v in VARIABLES:
            options = [v.indicator, *([PROXIES[v.name]] if v.name in PROXIES else [])]
            for name in options:
                data = self.history.monthly(name)
                if data is not None and len(data.values) >= MIN_MONTHS + 24:
                    self.used.append(Variable(v.name, name, v.log, v.outside))
                    break

    @property
    def ready(self) -> bool:
        names = {v.name for v in self.used}
        return len(self.used) >= 6 and {"br_inflacao", "br_selic", "br_dolar"} <= names

    def column(self, indicator: str) -> Variable | None:
        return next((v for v in self.used if v.indicator == indicator), None)

    def table(self, day: pd.Timestamp) -> pd.DataFrame:
        columns = {}
        for v in self.used:
            known = self.history.monthly(v.indicator).at(day).astype("float64")
            columns[v.name] = 100 * np.log(known) if v.log else known
        return pd.DataFrame(columns).sort_index().asfreq("ME")

    def fit(self, day: pd.Timestamp) -> Fit | None:
        """Estimado só com o que se conhecia em `day`. O aperto da prior muda uma vez por ano."""
        if day not in self._fits:
            self._fits[day] = self._fit(day)
        return self._fits[day]

    def _fit(self, day: pd.Timestamp) -> Fit | None:
        table = self.table(day)
        complete = table.dropna()
        if len(complete) < MIN_MONTHS:
            return None
        last = complete.index[-1]
        block = table[complete.index[0] : last]
        block = block.interpolate(limit=2, limit_area="inside")  # um mês sem dado no meio
        holes = block.index[block.isna().any(axis=1)]
        if len(holes):  # buraco maior no passado: vale só o trecho depois dele
            block = block[block.index > holes[-1]]
        if len(block) < MIN_MONTHS or len(table[last:]) - 1 > MAX_EDGE:
            return None
        inside = (block.index >= PANDEMIC[0]) & (block.index <= PANDEMIC[1])
        weights = np.where(inside, PANDEMIC_WEIGHT, 1.0)
        data = block.to_numpy()
        if day.year not in self._tight:
            self._tight[day.year] = choose_tightness(data, LAGS, weights=weights)
        outside = sum(v.outside for v in self.used)
        b, sigma = block_posterior(data, LAGS, self._tight[day.year], outside, weights)
        edge = table[table.index > last].to_numpy()
        return Fit([v.name for v in self.used], data, last, edge, b, sigma)

    def path(self, day: pd.Timestamp, months: int = 30) -> tuple | None:
        """(último mês completo, trajetória média, nomes)."""
        if day not in self._paths:
            fit = self.fit(day)
            if fit is None:
                self._paths[day] = None
            else:
                mean = conditional_mean(
                    fit.data, fit.b, fit.sigma, LAGS, months, fit.imposed(months)
                )
                self._paths[day] = fit.last, mean, fit.names
        return self._paths[day]

    def predict(
        self, history: History, target: Target, day: pd.Timestamp, goal: pd.Timestamp
    ) -> float:
        """Candidato para a previsão de um alvo que está no modelo."""
        variable = self.column(target.indicador)
        if variable is None or target.medida == "variacao_anual":
            return np.nan
        found = self.path(day)
        if found is None:
            return np.nan
        last, mean, names = found
        step = (goal.year - last.year) * 12 + goal.month - last.month - 1
        if not 0 <= step < len(mean):
            return np.nan
        value = float(mean[step, names.index(variable.name)])
        if not variable.log:
            return value
        level = float(np.exp(value / 100))
        if target.medida == "variacao":
            now = float(history.monthly(target.indicador).at(day).iloc[-1])
            return 100 * (level / now - 1)
        return level

    def draws(self, day: pd.Timestamp, months: int, count: int = 5000, seed: int = 0):
        """Trajetórias simuladas a partir do mês seguinte ao último completo."""
        fit = self.fit(day)
        if fit is None:
            return None
        paths = simulate(
            fit.data, fit.b, fit.sigma, LAGS, months, fit.imposed(months), draws=count, seed=seed
        )
        return fit, paths

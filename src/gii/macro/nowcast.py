"""PIB em tempo real: um fator comum tirado de séries mensais com buracos no fim (M01).

Modelo de fator dinâmico em duas etapas (Doz, Giannone e Reichlin): pesos por componentes
principais, filtro de Kalman para os buracos e uma ponte do fator para o PIB do trimestre.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gii.core.config import Target
from gii.forecast.history import History

MIN_MONTHS, MIN_QUARTERS = 72, 24
YEARS = 20
CLIP = 6.0  # desvios: um mês de 2020 não pode mandar no modelo
GDP = {"br_pib": "br", "us_pib_nivel": "us"}
SERIES = {  # indicador: transformação. p: variação % no mês; d: diferença; n: nível
    "br": {
        "br_ibcbr": "p",
        "br_industria": "p",
        "br_varejo": "p",
        "br_servicos": "p",
        "br_empregos_formais": "p",
        "br_energia": "p",
        "br_credito_real": "p",
        "br_desemprego": "d",
        "br_commodities": "p",
        "gl_cli_brasil": "d",
        "us_industria": "p",
        "us_premio_credito": "n",
    },
    "us": {
        "us_emprego": "p",
        "us_desemprego": "d",
        "us_industria": "p",
        "us_consumo": "p",
        "us_renda": "p",
        "us_casas_novas": "p",
        "us_vagas": "p",
        "us_participacao": "d",
        "us_premio_credito": "n",
        "us_inclinacao_3m": "n",
        "gl_cli_eua": "d",
    },
}


@dataclass(frozen=True)
class FactorModel:
    names: list[str]
    mean: np.ndarray
    size: np.ndarray
    loading: np.ndarray
    noise: np.ndarray
    a: np.ndarray  # VAR(2) do fator
    q: float
    bridge: np.ndarray  # constante, fator do trimestre, fator do trimestre anterior


@dataclass(frozen=True)
class News:
    """O que cada dado novo mudou na previsão do trimestre."""

    before: float
    after: float
    parts: dict[str, float]


def standardize(table: pd.DataFrame, mean, size) -> np.ndarray:
    return np.clip((table.to_numpy("float64") - mean) / size, -CLIP, CLIP)


def fit(table: pd.DataFrame, gdp: pd.Series) -> FactorModel | None:
    """table: meses x séries já em variação. gdp: % sobre o trimestre anterior."""
    enough = table.columns[table.notna().sum() >= MIN_MONTHS]
    table = table[enough]
    if table.shape[1] < 4:
        return None
    center = table.median()
    size = (table - center).abs().median() * 1.4826
    size = size.where(size > 1e-9, table.std()).clip(lower=1e-9)
    z = standardize(table, center.to_numpy(), size.to_numpy())
    rows = np.isfinite(z).sum(1) >= 3
    z = z[np.argmax(rows) :]
    hole = ~np.isfinite(z)
    filled = np.where(hole, 0.0, z)
    for _ in range(25):  # componentes principais com buracos: preenche pelo próprio fator
        _, _, v = np.linalg.svd(filled - filled.mean(0), full_matrices=False)
        weight = v[0] / np.sqrt((v[0] ** 2).mean())
        factor = filled @ weight / (weight @ weight)
        filled = np.where(hole, factor[:, None] * weight, z)
    scale = factor.std() or 1.0
    factor, weight = factor / scale, weight * scale
    if np.sum(weight) < 0:
        factor, weight = -factor, -weight
    x = np.column_stack([factor[1:-1], factor[:-2]])
    a = np.linalg.solve(x.T @ x + 1e-3 * np.eye(2), x.T @ factor[2:])
    if np.abs(np.roots([1, -a[0], -a[1]])).max() > 0.98:
        a = np.array([0.6, 0.0])
        x = np.column_stack([factor[1:-1], factor[:-2]])
    q = float(np.var(factor[2:] - x @ a))
    noise = np.nanvar(np.where(hole, np.nan, z - factor[:, None] * weight), axis=0)
    draft = FactorModel(
        list(enough), center.to_numpy(), size.to_numpy(), weight, np.maximum(noise, 0.05), a,
        max(q, 1e-3), np.zeros(3),
    )  # fmt: skip
    path = smooth(draft, table)
    x, y = _quarters(path, gdp)
    if len(y) < MIN_QUARTERS:
        return None
    gap = np.abs(y - np.median(y))
    w = 1 / np.maximum(gap / (4 * 1.4826 * np.median(gap) + 1e-9), 1.0)  # trimestre atípico
    xw, penalty = x * w[:, None], np.diag([0.0, 0.5, 0.5])
    bridge = np.linalg.solve(xw.T @ xw + penalty, xw.T @ (y * w))
    return FactorModel(**{**draft.__dict__, "bridge": bridge})


def _quarters(path: pd.Series, gdp: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    quarter = path.resample("QE").mean()
    both = pd.DataFrame({"now": quarter, "before": quarter.shift(1), "y": gdp}).dropna()
    x = np.column_stack([np.ones(len(both)), both["now"], both["before"]])
    return x, both["y"].to_numpy()


def smooth(model: FactorModel, table: pd.DataFrame, ahead: int = 0) -> pd.Series:
    """Filtro e suavizador de Kalman. Mês sem dado usa os vizinhos; no futuro, o próprio modelo."""
    z = standardize(table[model.names], model.mean, model.size)
    index = table.index
    if ahead:
        z = np.vstack([z, np.full((ahead, z.shape[1]), np.nan)])
        index = index.append(pd.date_range(index[-1], periods=ahead + 1, freq="ME")[1:])
    seen = np.isfinite(z)
    weight = np.where(seen, model.loading / model.noise, 0.0)
    information = (weight * model.loading).sum(1).tolist()
    signal = (weight * np.where(seen, z, 0.0)).sum(1).tolist()
    out = _smooth_factor(float(model.a[0]), float(model.a[1]), model.q, information, signal)
    return pd.Series(out, index=index)


def _smooth_factor(a: float, b: float, q: float, information, signal) -> list[float]:
    """Kalman de dois estados (fator deste mês e do anterior), escrito em números simples."""
    x, y, p, c, r = 0.0, 0.0, 4.0, 0.0, 4.0  # médias e covariância [[p, c], [c, r]]
    forward = []
    for n, (info, total) in enumerate(zip(information, signal, strict=True)):
        if n:
            x, y = a * x + b * y, x
            p, c, r = a * a * p + 2 * a * b * c + b * b * r + q, a * p + b * c, p
        before = (x, y, p, c, r)
        scale = 1 / (1 + p * info)
        surprise = (total - info * x) * scale
        x, y = x + p * surprise, y + c * surprise
        p, c, r = p * scale, c * scale, r - c * c * info * scale
        forward.append((before, (x, y, p, c, r)))
    out = [0.0] * len(forward)
    x, y = forward[-1][1][:2]
    out[-1] = x
    for n in range(len(forward) - 2, -1, -1):
        (fx, fy, fp, fc, fr), (kx, ky, kp, kc, kr) = forward[n + 1][0], forward[n][1]
        # ganho = P T' (P previsto)^-1, com T = [[a, b], [1, 0]]
        m00, m01, m10, m11 = kp * a + kc * b, kp, kc * a + kr * b, kc
        det = fp * fr - fc * fc
        dx, dy = x - fx, y - fy
        if det > 1e-12:
            u, v = (fr * dx - fc * dy) / det, (fp * dy - fc * dx) / det
        else:
            u, v = dx / fp, 0.0
        x, y = kx + m00 * u + m01 * v, ky + m10 * u + m11 * v
        out[n] = x
    return out


def growth_path(model: FactorModel, table: pd.DataFrame, until: pd.Timestamp) -> pd.Series:
    """Crescimento previsto de cada trimestre, em % sobre o anterior."""
    last = table.index[-1]
    ahead = max((until.year - last.year) * 12 + until.month - last.month, 0)
    quarter = smooth(model, table, ahead).resample("QE").mean()
    return model.bridge[0] + model.bridge[1] * quarter + model.bridge[2] * quarter.shift(1)


def news(model: FactorModel, old: pd.DataFrame, new: pd.DataFrame, quarter: pd.Timestamp) -> News:
    """Troca uma série de cada vez, na ordem do modelo: a soma das partes é a mudança inteira."""
    index = old.index.union(new.index)
    current, target = old.reindex(index), new.reindex(index)

    def value() -> float:
        return float(growth_path(model, current, quarter)[quarter])

    before = last = value()
    parts = {}
    for name in model.names:
        same = current[name].equals(target[name])
        if same:
            continue
        current = current.copy()
        current[name] = target[name]
        now = value()
        parts[name] = now - last
        last = now
    return News(before, last, parts)


@dataclass
class Nowcast:
    """O modelo ligado aos dados do GII. Parâmetros reestimados uma vez por ano (seção 7.1)."""

    history: History
    _models: dict = field(default_factory=dict)
    _tables: dict = field(default_factory=dict)

    def table(self, country: str, day: pd.Timestamp) -> pd.DataFrame:
        if (country, day) not in self._tables:
            columns = {}
            for name, kind in SERIES[country].items():
                data = self.history.monthly(name)
                if data is None:
                    continue
                known = data.at(day).astype("float64")
                if data.daily is not None and len(known) and known.index[-1] > day:
                    known = known.iloc[:-1]  # mês em curso
                if kind == "p":
                    known = 100 * np.log(known.where(known > 0)).diff()
                elif kind == "d":
                    known = known.diff()
                columns[name] = known
            table = pd.DataFrame(columns).sort_index()
            if len(table):
                table = table.asfreq("ME")
                table = table[table.index > day - pd.DateOffset(years=YEARS)]
            self._tables[country, day] = table
        return self._tables[country, day]

    def gdp(self, target: str, day: pd.Timestamp) -> pd.Series:
        level = self.history.monthly(target).at(day).astype("float64")
        return 100 * np.log(level).diff().dropna()

    def model(self, target: str, day: pd.Timestamp) -> FactorModel | None:
        """Estimado com o que se conhecia no começo do ano."""
        start = max(pd.Timestamp(day.year, 1, 1), pd.Timestamp(1900, 1, 1))
        if (target, start) not in self._models:
            table = self.table(GDP[target], start)
            usable = len(table) >= MIN_MONTHS and self.history.monthly(target) is not None
            self._models[target, start] = fit(table, self.gdp(target, start)) if usable else None
        return self._models[target, start]

    def quarters(self, target: str, day: pd.Timestamp, until: pd.Timestamp) -> pd.Series | None:
        model = self.model(target, day)
        table = self.table(GDP[target], day)
        if model is None or not set(model.names) <= set(table.columns):
            return None
        return growth_path(model, table, until)

    def predict(
        self, history: History, target: Target, day: pd.Timestamp, goal: pd.Timestamp
    ) -> float:
        """Candidato para o PIB: variação em 4 trimestres."""
        if target.indicador not in GDP:
            return np.nan
        path = self.quarters(target.indicador, day, goal)
        if path is None:
            return np.nan
        known = 100 * np.log(history.monthly(target.indicador).at(day).astype("float64"))
        if len(known) < 5:
            return np.nan
        level = known.copy()
        for quarter, growth in path[path.index > known.index[-1]].items():
            level[quarter] = level.iloc[-1] + growth
        before = goal - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0)
        if goal not in level.index or before not in level.index:
            return np.nan
        return float(100 * (np.exp((level[goal] - level[before]) / 100) - 1))

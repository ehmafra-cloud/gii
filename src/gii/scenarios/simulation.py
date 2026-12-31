"""As 5.000 trajetórias conjuntas, e como ler nelas o crescimento, a inflação e os eventos."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gii.forecast.baselines import months_between
from gii.forecast.history import History
from gii.forecast.targets import target_month
from gii.macro.joint import JointModel

MONTHS = 30
DRAWS = 5000
GDP_OF = {"br": ("br_pib", "br_atividade"), "us": ("us_pib_nivel", "us_atividade")}
PRICES_OF = {"br": "br_inflacao", "us": "us_inflacao"}


@dataclass
class Simulation:
    """paths: trajetória x mês x variável, a partir do mês seguinte a `last`."""

    today: pd.Timestamp
    last: pd.Timestamp
    names: list[str]
    logs: set[str]  # variáveis em 100 x logaritmo
    past: np.ndarray
    paths: np.ndarray
    links: dict[str, tuple[float, float]] = field(default_factory=dict)

    def step(self, goal: pd.Timestamp) -> int:
        """Posição do mês `goal`. Negativa: já está no passado."""
        return months_between(self.last, goal) - 1

    def has(self, name: str) -> bool:
        return name in self.names

    def whole(self, name: str) -> tuple[np.ndarray, int]:
        """Passado e futuro da variável em cada trajetória, e a posição do primeiro mês futuro."""
        n = self.names.index(name)
        past = np.broadcast_to(self.past[:, n], (len(self.paths), len(self.past)))
        return np.hstack([past, self.paths[:, :, n]]), len(self.past)

    def level(self, name: str, goal: pd.Timestamp) -> np.ndarray:
        whole, first = self.whole(name)
        value = whole[:, first + self.step(goal)]
        return np.exp(value / 100) if name in self.logs else value

    def change(self, name: str, months: int = 12) -> np.ndarray:
        """Variação de hoje até `months` meses à frente: em % para preço, em pontos para taxa."""
        now = target_month(self.today, 0)
        whole, first = self.whole(name)
        end, start = first + self.step(now) + months, first + self.step(now)
        gap = whole[:, end] - whole[:, start]
        return 100 * (np.exp(gap / 100) - 1) if name in self.logs else gap

    def growth(self, country: str) -> np.ndarray | None:
        """Crescimento do PIB nos próximos 4 trimestres sobre os 4 anteriores."""
        activity = GDP_OF[country][1]
        if activity not in self.names or country not in self.links:
            return None
        whole, first = self.whole(activity)
        now = first + self.step(target_month(self.today, 0))
        if now - 11 < 0:
            return None
        level = np.exp(whole / 100)
        ahead = level[:, now + 1 : now + 13].mean(1)
        rise = 100 * (ahead / level[:, now - 11 : now + 1].mean(1) - 1)
        constant, slope = self.links[country]
        return constant + slope * rise

    def window(self, name: str, months: int, before: int = 0) -> np.ndarray:
        """Meses 1 a `months` à frente, com `before` meses de história antes."""
        whole, first = self.whole(name)
        now = first + self.step(target_month(self.today, 0))
        part = whole[:, max(now + 1 - before, 0) : now + 1 + months]
        return np.exp(part / 100) if name in self.logs else part


def simulate_world(
    joint: JointModel, today: pd.Timestamp, centers: dict[str, dict[pd.Timestamp, float]]
) -> Simulation | None:
    """centers: previsão central do GII por variável e mês. As trajetórias são centradas nela."""
    drawn = joint.draws(today, MONTHS, DRAWS, seed=int(f"{today:%Y%m}"))
    if drawn is None:
        return None
    fit, paths = drawn
    logs = {v.name for v in joint.used if v.log}
    past = fit.data[-24:]
    simulation = Simulation(today, fit.last, fit.names, logs, past, paths)
    for name, goals in centers.items():
        if name in fit.names:
            _center(simulation, name, goals)
    for country, (gdp, activity) in GDP_OF.items():
        link = growth_link(joint.history, joint, gdp, activity, today)
        if link:
            simulation.links[country] = link
    return simulation


def _center(simulation: Simulation, name: str, goals: dict[pd.Timestamp, float]) -> None:
    """Desloca todas as trajetórias por igual: o centro muda, a forma e as correlações não."""
    n = simulation.names.index(name)
    middle = np.median(simulation.paths[:, :, n], axis=0)
    points = []
    for goal, value in sorted(goals.items()):
        step = simulation.step(goal)
        if 0 <= step < len(middle) and np.isfinite(value):
            wanted = 100 * np.log(value) if name in simulation.logs else value
            points.append((step, wanted - middle[step]))
    if points:
        x, y = zip(*points, strict=True)
        steps = np.arange(len(middle))
        first = max(simulation.step(target_month(simulation.today, 0)), 0)
        x, y = (first, *x), (0.0, *y)
        if x[1] <= first:
            x, y = x[1:], y[1:]
        shift = np.where(steps <= first, 0.0, np.interp(steps, x, y))
        simulation.paths[:, :, n] += shift


def growth_link(
    history: History, joint: JointModel, gdp: str, activity: str, day: pd.Timestamp
) -> tuple[float, float] | None:
    """Do índice mensal de atividade para o PIB: os dois em variação de 4 trimestres."""
    used = next((v for v in joint.used if v.name == activity), None)
    data = history.monthly(gdp)
    if used is None or data is None:
        return None
    monthly = history.monthly(used.indicator).at(day).astype("float64")
    quarterly = monthly.resample("QE").mean()[monthly.resample("QE").count() == 3]
    output = data.at(day).astype("float64")
    x = 100 * quarterly.rolling(4).mean().pct_change(4, fill_method=None)
    y = 100 * output.rolling(4).mean().pct_change(4, fill_method=None)
    both = pd.DataFrame({"x": x, "y": y}).dropna().tail(80)
    if len(both) < 20 or both["x"].std() < 1e-9:
        return None
    slope = float(both["x"].cov(both["y"]) / both["x"].var())
    return float(both["y"].mean() - slope * both["x"].mean()), slope


def realized(history: History, country: str, day: pd.Timestamp) -> pd.DataFrame | None:
    """Passado: crescimento e inflação dos 12 meses seguintes a cada trimestre."""
    gdp = history.monthly(GDP_OF[country][0])
    prices = history.monthly("br_ipca_12m" if country == "br" else "us_cpi_12m")
    if gdp is None or prices is None:
        return None
    output, inflation = gdp.at(day).astype("float64"), prices.at(day)
    year = output.rolling(4).mean()
    growth = 100 * (year.shift(-4) / year - 1)
    later = growth.index + pd.offsets.MonthEnd(12)
    table = pd.DataFrame({"g": growth, "p": inflation.reindex(later).to_numpy()})
    return table.dropna()

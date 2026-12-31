"""Retorno em 12 meses de cada classe de ativo, no passado e nas trajetórias (seção 9.8)."""

import json
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from gii.forecast.history import History
from gii.scenarios.partition import NAMES, classify
from gii.scenarios.simulation import Simulation

PRE_5A, REAL_10A = "br_juro_pre_5a", "br_juro_real_10a"
RIDGE = 12.0
MIN_CASES = 6
MIN_ROWS = 60
DURATION = {"prefixado_5a": 3.4, "ipca_10a": 7.2}  # anos, de um título com cupom desse prazo


@dataclass(frozen=True)
class Asset:
    id: str
    name: str
    returns: Callable[[History, pd.Timestamp, int], pd.Series | None]  # índice: mês do começo


def _known(history: History, name: str, day: pd.Timestamp) -> pd.Series | None:
    data = history.monthly(name)
    if data is None:
        return None
    values = data.at(day).astype("float64")
    return values if len(values) > 24 else None


def _price(*names: str):
    """Variação do preço. Dois nomes: preço em dólar vezes o dólar."""

    def returns(history: History, day: pd.Timestamp, months: int) -> pd.Series | None:
        parts = [_known(history, n, day) for n in names]
        if any(p is None for p in parts):
            return None
        level = parts[0]
        for other in parts[1:]:
            level = level.mul(other).dropna()
        return (100 * (level.shift(-months) / level - 1)).dropna()

    return returns


def _cash(history: History, day: pd.Timestamp, months: int) -> pd.Series | None:
    rate = _known(history, "br_selic", day)
    if rate is None:
        return None
    monthly = np.log1p(rate / 100) / 12
    total = monthly[::-1].rolling(months).sum()[::-1].shift(-1)
    return (100 * np.expm1(total)).dropna()


def _bond(name: str, rate: str, inflation: bool):
    """Carrega a taxa e perde (ou ganha) a duração vezes a mudança dela."""

    def returns(history: History, day: pd.Timestamp, months: int) -> pd.Series | None:
        level = _known(history, rate, day)
        if level is None:
            return None
        gain = level * months / 12 - DURATION[name] * (level.shift(-months) - level)
        if inflation:
            prices = _known(history, "br_ipca", day)
            if prices is None:
                return None
            index = np.log1p(prices / 100).cumsum()
            gain = gain + 100 * np.expm1(index.shift(-months) - index)
        return gain.dropna()

    return returns


ASSETS = (
    Asset("tesouro_selic", "Tesouro Selic", _cash),
    Asset("prefixado_5a", "Tesouro prefixado de 5 anos", _bond("prefixado_5a", PRE_5A, False)),
    Asset("ipca_10a", "Tesouro IPCA+ de 10 anos", _bond("ipca_10a", REAL_10A, True)),
    Asset("dolar", "Dólar", _price("br_dolar")),
    Asset("ouro", "Ouro em reais", _price("gl_ouro", "br_dolar")),
    Asset("bolsa_br", "Bolsa do Brasil", _price("at_bolsa_br")),
    Asset("fiis", "Fundos imobiliários", _price("at_fiis")),
    Asset("bolsa_eua", "Bolsa dos EUA em reais", _price("at_bolsa_eua")),
)  # fmt: skip


@dataclass(frozen=True)
class Impact:
    asset: Asset
    sensitivity: list[float | None]  # mediana por situação, pela sensibilidade
    past: list[float | None]  # mediana por situação, pelo passado
    draws: np.ndarray | None  # retorno em cada trajetória
    cases: list[int]

    def cell(self, n: int) -> float | str | None:
        a, b = self.sensitivity[n], self.past[n]
        if a is None or b is None:
            return a if b is None else b
        return (a + b) / 2 if a * b > 0 else "inconclusivo"


def _drivers(history: History, joint, day: pd.Timestamp, months: int) -> pd.DataFrame:
    """Mudança de cada variável do modelo nos mesmos meses do retorno."""
    columns = {}
    for v in joint.used:
        level = history.monthly(v.indicator).at(day).astype("float64")
        level = 100 * np.log(level) if v.log else level
        columns[v.name] = level.shift(-months) - level
        if v.name in ("br_selic", "br_inflacao"):
            columns[f"{v.name}_nivel"] = level
    return pd.DataFrame(columns)


def _drivers_now(simulation: Simulation, columns: list[str], months: int) -> np.ndarray:
    found = []
    for name in columns:
        base = name.removesuffix("_nivel")
        window = simulation.window(base, months, before=1)
        if base in simulation.logs:
            window = 100 * np.log(window)
        found.append(window[:, 0] if name.endswith("_nivel") else window[:, -1] - window[:, 0])
    return np.column_stack(found)


def impacts(
    history: History,
    joint,
    simulation: Simulation | None,
    cells: np.ndarray | None,
    past_table: pd.DataFrame | None,
    limits: tuple[float, float],
    day: pd.Timestamp,
    seed: int,
) -> list[Impact]:
    """As duas contas lado a lado, para cada classe de ativo."""
    found = []
    drivers = _drivers(history, joint, day, 12) if simulation is not None else None
    for asset in ASSETS:
        returns = asset.returns(history, day, 12)
        if returns is None or len(returns) < 36:
            continue
        draws, sensitivity = None, [None] * 5
        if drivers is not None and cells is not None:
            draws = _sensitivity(returns, drivers, simulation, seed)
        if draws is not None:
            sensitivity = [
                float(np.median(draws[cells == n])) if (cells == n).sum() >= 50 else None
                for n in range(5)
            ]
        past, cases = [None] * 5, [0] * 5
        if past_table is not None and len(past_table):
            both = past_table.join(returns.rename("r"), how="inner").dropna()
            place = classify(both["g"], both["p"], *limits)
            cases = [int((place == n).sum()) for n in range(5)]
            past = [
                float(both["r"][place == n].median()) if cases[n] >= MIN_CASES else None
                for n in range(5)
            ]
        found.append(Impact(asset, sensitivity, past, draws, cases))
    return found


def _sensitivity(
    returns: pd.Series, drivers: pd.DataFrame, simulation: Simulation, seed: int
) -> np.ndarray | None:
    both = drivers.join(returns.rename("r"), how="inner").dropna()
    if len(both) < MIN_ROWS:
        return None
    names = list(drivers.columns)
    x, y = both[names].to_numpy(), both["r"].to_numpy()
    mean, size = x.mean(0), np.maximum(x.std(0), 1e-9)
    z = (x - mean) / size
    beta = np.linalg.solve(z.T @ z + RIDGE * np.eye(len(names)), z.T @ (y - y.mean()))
    rest = y - y.mean() - z @ beta
    now = np.clip((_drivers_now(simulation, names, 12) - mean) / size, -4, 4)
    noise = np.random.default_rng(seed).choice(rest, len(now))
    return np.maximum(y.mean() + now @ beta + noise, -95.0)


def scenario_means(found: list[Impact]) -> pd.DataFrame:
    rows = []
    for impact in found:
        for n, name in enumerate(NAMES):
            row = (impact.asset.id, name, impact.sensitivity[n], impact.past[n], impact.cases[n])
            rows.append(row)
    columns = ["ativo", "cenario", "sensibilidade", "passado", "casos"]
    return pd.DataFrame(rows, columns=columns)


def impact_file(found: list, cells: np.ndarray, names: tuple[str, ...]) -> bytes:
    """interno/impactos.json: 49 quantis do retorno de cada classe em cada cenário."""
    levels = np.linspace(0.01, 0.99, 49)
    data = {}
    for impact in found:
        if impact.draws is None:
            continue
        data[impact.asset.id] = {
            name: np.quantile(impact.draws[cells == n], levels).round(2).tolist()
            for n, name in enumerate(names)
            if (cells == n).sum() >= 20
        }
    return json.dumps({"cenarios": list(names), "quantis": data}, sort_keys=True).encode()

"""Crescimento e inflação em risco (M06 e M14): a chance dos casos ruins, por país."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from gii.core.config import ScenarioConfig
from gii.features.derived import MissingData
from gii.forecast.history import History
from gii.macro.risk import TAUS, cdf, predictive_quantiles

GROWTH = {  # país: (PIB, condições de hoje)
    "br": ("br_pib", (("br_ibcbr", "d3"), ("br_juro_real_curto", "n"), ("us_premio_credito", "n"))),
    "us": ("us_pib_nivel", (("us_industria", "d3"), ("us_premio_credito", "n"),
                            ("us_inclinacao_3m", "n"))),
}  # fmt: skip
PRICES = {
    "br": ("br_ipca_12m", (("br_focus_ipca_12m", "n"), ("br_dolar", "d12"),
                           ("gl_indice_commodities", "d12"))),
    "us": ("us_cpi_12m", (("us_cpi_nucleo_12m", "n"), ("gl_indice_commodities", "d12"),
                          ("us_desemprego", "n"))),
}  # fmt: skip
LEAST = 40


@dataclass(frozen=True)
class Tail:
    id: str
    name: str
    quantiles: dict[int, float]  # 5, 10, 25, 50, 75, 90, 95
    chances: dict[str, float]  # nome curto: %
    cases: int
    inputs: str


def _change(history: History, name: str, kind: str, day: pd.Timestamp) -> pd.Series | None:
    data = history.monthly(name)
    if data is None:
        return None
    known = data.at(day).astype("float64")
    if kind == "n":
        return known
    months = int(kind[1:])
    return 100 * np.log(known.where(known > 0)).diff(months)


def _tail(history: History, day: pd.Timestamp, target: pd.Series, own: pd.Series, extra) -> tuple:
    """target: resultado indexado pela data em que se previa. own: a própria série, hoje."""
    columns, used = {"own": own}, []
    for name, kind in extra:
        values = _change(history, name, kind, day)
        if values is None:
            continue
        shifted = values.reindex(own.index.union(values.index)).ffill(limit=4).reindex(own.index)
        # Só entra o que tem história: uma série curta não pode encurtar todo o teste.
        if shifted.dropna().index.intersection(target.index).size >= LEAST:
            columns[name] = shifted
            used.append(name)
    x = pd.DataFrame(columns)
    now = x.ffill(limit=2).iloc[-1]
    both = x.join(target.rename("y"), how="inner").dropna()
    if len(both) < LEAST or now.isna().any():
        raise MissingData("poucos casos no passado")
    mean, size = both[x.columns].mean(), both[x.columns].std().clip(lower=1e-9)
    z = np.column_stack([np.ones(len(both)), (both[x.columns] - mean) / size])
    new = np.r_[1.0, ((now - mean) / size).clip(-3, 3)]
    return predictive_quantiles(z, both["y"].to_numpy(), new), len(both), used


def growth_at_risk(history: History, day: pd.Timestamp, code: str) -> Tail:
    name, extra = GROWTH[code]
    data = history.monthly(name)
    if data is None:
        raise MissingData(f"sem {name}")
    level = data.at(day).astype("float64")
    own = 100 * np.log(level).diff(2)
    target = (100 * (level.shift(-4) / level - 1)).dropna()
    q, cases, used = _tail(history, day, target, own.dropna(), extra)
    where = "Brasil" if code == "br" else "EUA"
    return Tail(
        f"m06_{code}",
        f"PIB daqui a 4 trimestres contra o de hoje, {where}",
        {round(100 * t): float(v) for t, v in zip(TAUS, q, strict=True)},
        {"queda": 100 * cdf(q, 0.0), "abaixo_1": 100 * cdf(q, 1.0)},
        cases,
        " ".join([name, *used]),
    )


def inflation_at_risk(
    history: History, day: pd.Timestamp, code: str, scenarios: ScenarioConfig
) -> Tail:
    name, extra = PRICES[code]
    data = history.monthly(name)
    if data is None:
        raise MissingData(f"sem {name}")
    values = data.at(day).astype("float64")
    target = values.shift(-12).dropna()
    # Linhas de três em três meses: vizinhas quase iguais só repetem o mesmo caso.
    target = target[::-1][::3][::-1]
    q, cases, used = _tail(history, day, target, values, extra)
    country = scenarios.brasil if code == "br" else scenarios.eua
    where = "Brasil" if code == "br" else "EUA"
    return Tail(
        f"m14_{code}",
        f"Inflação em 12 meses, daqui a 12 meses, {where}",
        {round(100 * t): float(v) for t, v in zip(TAUS, q, strict=True)},
        {
            "acima_teto": 100 * (1 - cdf(q, country.teto_inflacao)),
            "abaixo_meta": 100 * cdf(q, country.meta_inflacao),
        },
        cases,
        " ".join([name, *used]),
    )

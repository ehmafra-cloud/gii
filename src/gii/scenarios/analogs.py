"""Épocas parecidas com hoje, e o que veio depois delas (seção 9.7)."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from gii.forecast.history import History
from gii.scenarios.assets import ASSETS
from gii.scenarios.pooling import analogs

LOOK = {  # indicador: transformação. n: nível; d12: mudança em 12 meses
    "br_ipca_12m": "n",
    "br_nucleo_12m": "n",
    "br_focus_ipca_12m": "n",
    "br_selic": "n",
    "br_juro_real_10a": "n",
    "br_inclinacao": "n",
    "br_ibcbr": "d12",
    "br_desemprego": "d12",
    "br_dolar": "d12",
    "br_credito_real": "d12",
    "br_divida_bruta": "d12",
    "us_cpi_12m": "n",
    "us_juro_3m": "n",
    "us_juro_10a": "n",
    "us_inclinacao_3m": "n",
    "us_desemprego": "d12",
    "us_industria": "d12",
    "us_premio_credito": "n",
    "gl_indice_commodities": "d12",
    "gl_cli_g20": "n",
}
LEAST_COLUMNS, LEAST_MONTHS = 8, 72
COUNT, EMBARGO, GAP = 12, 12, 6


@dataclass(frozen=True)
class Alike:
    months: list[pd.Timestamp]
    distances: np.ndarray
    used: list[str]
    after: pd.DataFrame  # ativo, meses, p10, p50, p90, casos


def alike(history: History, day: pd.Timestamp) -> Alike | None:
    columns = {}
    for name, kind in LOOK.items():
        data = history.monthly(name)
        if data is None:
            continue
        known = data.at(day).astype("float64")
        if kind == "d12":
            known = 100 * np.log(known).diff(12) if (known > 0).all() else known.diff(12)
        columns[name] = known
    table = pd.DataFrame(columns).sort_index()
    if table.empty:
        return None
    table = table.asfreq("ME").ffill(limit=5)  # o dado mais recente de cada um
    long = table.notna().sum()
    names = [n for n in table.columns if long[n] >= LEAST_MONTHS and np.isfinite(table[n].iloc[-1])]
    table = table[names].dropna()
    if len(names) < LEAST_COLUMNS or len(table) < LEAST_MONTHS:
        return None
    z = ((table - table.mean()) / table.std()).to_numpy()
    chosen, distance = analogs(z, COUNT, EMBARGO, GAP)
    months = [table.index[n] for n in chosen]
    return Alike(months, distance, names, _after(history, day, months))


def _after(history: History, day: pd.Timestamp, months: list[pd.Timestamp]) -> pd.DataFrame:
    rows = []
    for asset in ASSETS:
        for ahead in (3, 6, 12):
            returns = asset.returns(history, day, ahead)
            if returns is None:
                continue
            found = returns.reindex(months).dropna().to_numpy()
            if len(found) >= 5:
                low, middle, high = np.percentile(found, [10, 50, 90])
                rows.append((asset.id, ahead, low, middle, high, len(found)))
    return pd.DataFrame(rows, columns=["ativo", "meses", "p10", "p50", "p90", "casos"])

"""O que cada alvo mede, e como um evento é conferido."""

import numpy as np
import pandas as pd

from gii.core.config import Event, Measure, Target


def target_month(today: pd.Timestamp, months: int) -> pd.Timestamp:
    """Fim do mês, `months` meses depois do mês de hoje."""
    return (today + pd.offsets.MonthEnd(0) + pd.offsets.MonthEnd(months)).normalize()


def shift_back(day: pd.Timestamp, months: int, anchor: int) -> pd.Timestamp:
    """O mesmo dia do mês, `months` meses antes. `anchor`: o dia do mês do pacote."""
    number = day.year * 12 + day.month - 1 - months
    first = pd.Timestamp(number // 12, number % 12 + 1, 1)
    return first + pd.Timedelta(days=min(anchor, first.days_in_month) - 1)


def quarter_target(today: pd.Timestamp, months: int) -> pd.Timestamp:
    return (target_month(today, months) + pd.offsets.QuarterEnd(0)).normalize()


def goal_date(item: Target | Event, frequency: str, today: pd.Timestamp, months: int):
    if frequency == "trimestral":
        return quarter_target(today, months)
    return target_month(today, months)


def label(day: pd.Timestamp) -> str:
    return f"{day:%Y-%m}"


def measured(values: pd.Series, measure: Measure) -> pd.Series:
    """Série na medida do alvo. `variacao` parte da origem e é calculada na conferência."""
    if measure == "variacao_anual":
        year = values.copy()
        before = values.reindex(values.index - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0))
        year[:] = 100 * (values.to_numpy() / before.to_numpy() - 1)
        return year.dropna()
    return values


def by_month(values: pd.Series, frequency: str) -> pd.Series:
    """Último valor de cada mês. Trimestre fica no último mês dele."""
    if frequency in ("mensal", "trimestral"):
        return values
    return values.resample("ME").last().dropna()


def happened(event: Event, path: np.ndarray, start: float) -> bool | np.ndarray:
    """path: (..., meses), do mês seguinte à origem até a data-alvo."""
    limit = event.limite
    rules = {
        "acima": lambda: path > limit,
        "abaixo": lambda: path <= limit,
        "sobe": lambda: path - start > limit if limit == 0 else path - start >= limit,
        "cai": lambda: start - path >= limit,
        "sobe_pct": lambda: path >= start * (1 + limit / 100),
        "cai_pct": lambda: path <= start * (1 - limit / 100),
    }
    if event.regra == "sahm":
        return sahm_gap(path).max(-1) >= limit
    hit = rules[event.regra]()
    return hit.any(-1) if event.quando == "algum" else hit[..., -1]


def sahm_gap(path: np.ndarray) -> np.ndarray:
    """Média de 3 meses do desemprego menos a menor média de 3 meses dos 12 anteriores.

    path: (..., 14 meses de história + futuro). Devolve só os meses do futuro.
    """
    mean = (path[..., 2:] + path[..., 1:-1] + path[..., :-2]) / 3
    size = mean.shape[-1]
    gaps = [mean[..., t] - mean[..., t - 12 : t].min(-1) for t in range(12, size)]
    return np.stack(gaps, axis=-1)

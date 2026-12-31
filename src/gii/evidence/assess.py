"""Junta literatura, teste local e acompanhamento ao vivo numa chance e numa nota."""

from dataclasses import dataclass

import numpy as np

from gii.evidence.grade import local_score, strategy_grade
from gii.evidence.stats import deflated_sharpe, newey_west_t, sharpe, worst_fall

MIN_YEARS = 10


@dataclass(frozen=True)
class Verdict:
    chance: float  # de a estratégia ser real, de 0 a 1
    grade: str
    local: int | None  # 2, 1, 0 ou -1. None: sem teste local que conte
    years: float
    t: float
    excess: float  # % ao ano acima da referência, depois do custo
    vol: float  # % ao ano do excesso
    worst: float  # maior queda da carteira, em %
    under: int  # meses abaixo do pico
    positive: float  # % dos meses em que venceu a referência
    double_cost: float | None  # excesso com o custo dobrado
    beat: float | None  # % dos escolhidos que venceram a mediana em 12 meses


def literature_only(level: int, live_t: float = 0.0, live_years: float = 0.0) -> Verdict:
    chance, grade = strategy_grade(level, None, 0, live_t, live_years)
    nan = float("nan")
    return Verdict(chance, grade, None, 0.0, nan, nan, nan, nan, 0, nan, None, None)


def assess(
    level: int,
    result: np.ndarray,
    excess: np.ndarray,
    variants: list[np.ndarray],
    cost: np.ndarray | None = None,
    beat: float | None = None,
    live_t: float = 0.0,
    live_years: float = 0.0,
) -> Verdict:
    """excess: mês a mês, em %. variants: o excesso das outras formas da mesma ideia."""
    t, years = newey_west_t(excess), len(excess) / 12
    trials = [excess, *variants]
    robust = float(np.mean([newey_west_t(v) > 1 for v in trials]))
    quarters = sum(part.mean() > 0 for part in np.array_split(excess, 4))
    local = local_score(t, deflated_sharpe(excess), robust, quarters)
    if not variants:
        local = min(local, 1)  # sem outra forma da mesma ideia, não há como ver se é robusta
    counted = local if years >= MIN_YEARS else None
    chance, grade = strategy_grade(level, counted, years, live_t, live_years)
    worst, under = worst_fall(result)
    return Verdict(
        chance=chance,
        grade=grade,
        local=counted,
        years=years,
        t=t,
        excess=12 * float(excess.mean()),
        vol=float(np.std(excess, ddof=1)) * np.sqrt(12),
        worst=worst,
        under=under,
        positive=100 * float((excess > 0).mean()),
        double_cost=None if cost is None else 12 * float((excess - cost).mean()),
        beat=beat,
    )


__all__ = ["MIN_YEARS", "Verdict", "assess", "literature_only", "sharpe"]

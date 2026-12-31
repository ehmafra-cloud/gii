"""Notas das previsões e o placar dos quatro autores (seção 8.6)."""

import math
from dataclasses import dataclass, replace

import numpy as np

from gii.forecast.ledger import Prediction

LEVELS = (0.1, 0.5, 0.9)
START_WEIGHT, MIN_WEIGHT, MAX_WEIGHT = 0.30, 0.10, 0.70
ENOUGH = 50  # previsões vencidas antes de o peso da IA começar a andar
SLOW = 200


def quantile_loss(p10: float, p50: float, p90: float, value: float) -> float:
    """Média da perda de quantil nos três níveis. Menor é melhor."""
    losses = [
        max(level * (value - q), (level - 1) * (value - q))
        for level, q in zip(LEVELS, (p10, p50, p90), strict=True)
    ]
    return sum(losses) / len(losses)


def brier(prob: float, value: float) -> float:
    return (prob - value) ** 2


def loss(prediction: Prediction, value: float) -> float:
    if prediction.prob is not None:
        return brier(prediction.prob, value)
    return quantile_loss(prediction.p10, prediction.p50, prediction.p90, value)


def ai_weight(ai: list[float], machine: list[float]) -> float:
    """Peso da IA na combinada: 30% no começo, depois segue o desempenho, devagar."""
    n = len(ai)
    if n < ENOUGH:
        return START_WEIGHT
    a, m = max(float(np.mean(ai)), 1e-12), max(float(np.mean(machine)), 1e-12)
    earned = (1 / a) / (1 / a + 1 / m)
    weight = START_WEIGHT + (earned - START_WEIGHT) * min((n - ENOUGH) / SLOW, 1.0)
    return min(max(weight, MIN_WEIGHT), MAX_WEIGHT)


def combine(ai: Prediction, machine: Prediction, weight: float) -> Prediction:
    def mix(name: str) -> float | None:
        a, m = getattr(ai, name), getattr(machine, name)
        return None if a is None or m is None else weight * a + (1 - weight) * m

    parts = {name: mix(name) for name in ("p10", "p50", "p90", "prob")}
    return replace(machine, autor="combinada", motivo="", **parts)


@dataclass(frozen=True)
class Score:
    author: str
    due: int  # previsões vencidas
    covered: float | None  # parcela das faixas de 80% que conteve o valor
    brier: float | None
    gap: float | None  # perda média menos a da régua, em relação à da régua. Negativo é melhor
    low: float | None
    high: float | None

    @property
    def verdict(self) -> str:
        if self.gap is None or self.low is None:
            return "cedo para concluir"
        if self.high < 0:
            return "melhor que a régua"
        return "pior que a régua" if self.low > 0 else "cedo para concluir"


def scoreboard(
    predictions: list[Prediction], outcomes: dict[tuple[str, str, str], float]
) -> tuple[list[Score], float]:
    """Placar e o peso atual da IA. Só entram previsões vencidas."""
    groups: dict[tuple[str, str, str], dict[str, Prediction]] = {}
    for p in predictions:
        if (key := (p.alvo, p.data_alvo, p.pacote)) in outcomes:
            groups.setdefault(key, {})[p.autor] = p
    both = [
        (g["ia"], g["maquina"], outcomes[k])
        for k, g in groups.items()
        if {"ia", "maquina"} <= set(g)
    ]
    weight = ai_weight([loss(a, v) for a, _, v in both], [loss(m, v) for _, m, v in both])
    for key, group in groups.items():
        if {"ia", "maquina"} <= set(group):
            groups[key]["combinada"] = combine(group["ia"], group["maquina"], weight)
    base: dict[str, list[float]] = {}  # tamanho típico do erro da régua, por alvo
    for key, group in groups.items():
        if "regua" in group:
            base.setdefault(key[0], []).append(loss(group["regua"], outcomes[key]))
    scores = []
    for author in ("regua", "maquina", "ia", "combinada"):
        mine = [(k, g[author]) for k, g in groups.items() if author in g]
        if not mine:
            continue
        ranges = [
            p.p10 <= outcomes[k] <= p.p90 for k, p in mine if p.prob is None and p.p10 is not None
        ]
        events = [brier(p.prob, outcomes[k]) for k, p in mine if p.prob is not None]
        gaps = [
            (loss(p, outcomes[k]) - loss(groups[k]["regua"], outcomes[k]))
            / max(float(np.mean(base[k[0]])), 1e-12)
            for k, p in mine
            if "regua" in groups[k] and author != "regua"
        ]
        gap = low = high = None
        if gaps:
            gap = float(np.mean(gaps))
            if len(gaps) >= 10:
                half = 1.645 * float(np.std(gaps, ddof=1)) / math.sqrt(len(gaps))
                low, high = gap - half, gap + half
        scores.append(
            Score(
                author,
                len(mine),
                float(np.mean(ranges)) if ranges else None,
                float(np.mean(events)) if events else None,
                gap,
                low,
                high,
            )
        )
    return scores, weight

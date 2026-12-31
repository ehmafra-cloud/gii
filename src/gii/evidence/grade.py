"""Notas e sobreajuste (A.10). As chances de partida são uma escolha do projeto."""

import math
from itertools import combinations

import numpy as np

PRIOR = {3: 0.80, 2: 0.60, 1: 0.30, 0: 0.10}  # chance de a ideia ser real, só pela literatura
LIKELIHOOD = {  # anos: chance de cada teste local (2, 1, 0, -1) se a ideia é real e se é ruído
    10: ((0.091, 0.513, 0.384, 0.012), (0.005, 0.152, 0.683, 0.160)),
    15: ((0.152, 0.561, 0.281, 0.006), (0.005, 0.159, 0.676, 0.160)),
    20: ((0.212, 0.574, 0.212, 0.002), (0.004, 0.157, 0.679, 0.160)),
    25: ((0.280, 0.561, 0.158, 0.001), (0.005, 0.155, 0.684, 0.156)),
}
SHARPE_IF_REAL = 0.4


def local_score(t_net, deflated_sharpe, robust_share, positive_quarters):
    """2 confirma, 1 mesma direção, 0 nada, -1 contra.

    deflated_sharpe: descontado pelo número de variantes da própria estratégia (até 6).
    robust_share: parcela das variantes com t acima de 1. positive_quarters: de 0 a 4.
    """
    if t_net <= -1:
        return -1
    solid = deflated_sharpe >= 0.90 and robust_share >= 2 / 3 and positive_quarters >= 3
    return 2 if t_net >= 2 and solid else 1 if t_net >= 1 else 0


def strategy_grade(literature, local=None, years=0, live_t=0.0, live_years=0.0):
    """Chance de a estratégia ser real e a nota. local=None ou menos de 10 anos: só literatura."""
    odds = PRIOR[literature] / (1 - PRIOR[literature])
    if local is not None and years >= 10:
        real, noise = LIKELIHOOD[max(y for y in LIKELIHOOD if y <= years)]
        odds *= real[2 - local] / noise[2 - local]
    expected = SHARPE_IF_REAL * math.sqrt(live_years)
    odds *= math.exp(expected * live_t - expected**2 / 2)
    chance = odds / (1 + odds)
    limits = (("A", 0.95), ("B", 0.75), ("C", 0.35), ("D", 0.10), ("X", 0.0))
    grade = next(letter for letter, floor in limits if chance >= floor)
    return chance, "C" if literature == 0 and grade in "AB" else grade


def overfit_probability(returns, blocks=10):
    """PBO por validação cruzada combinatória. returns: T x N opções entre as quais se escolheu."""
    t, n = returns.shape
    size = t // blocks
    parts = returns[: size * blocks].reshape(blocks, size, n)
    total, squares, below = parts.sum(1), (parts**2).sum(1), []
    for chosen in combinations(range(blocks), blocks // 2):
        inside = np.isin(np.arange(blocks), chosen)

        def sharpe(rows):
            mean = total[rows].sum(0) / (size * rows.sum())
            var = squares[rows].sum(0) / (size * rows.sum()) - mean**2
            return mean / np.sqrt(np.maximum(var, 1e-18))

        winner = int(sharpe(inside).argmax())
        rank = np.argsort(np.argsort(sharpe(~inside)))[winner] + 1
        below.append(rank / (n + 1) <= 0.5)
    return float(np.mean(below))

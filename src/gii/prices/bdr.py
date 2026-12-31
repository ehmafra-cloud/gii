"""Quantas ações dos EUA vale um BDR (A.3)."""

from fractions import Fraction

import numpy as np

_BELOW = (1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 15, 16, 18, 20, 24, 25, 28, 30, 32, 35, 36, 40, 42, 45,
          48, 50, 54, 56, 60, 64, 70, 72, 75, 80, 84, 90, 96, 100, 110, 120, 125, 128, 130, 140,
          150, 160, 170, 180, 190, 200, 240, 250, 300, 320, 400, 500, 1000)  # fmt: skip
RATIOS = sorted({Fraction(1, k) for k in _BELOW} | {Fraction(k) for k in (2, 3, 4, 5, 10, 20)})


def bdr_ratio(bdr_brl, stock_usd, usd_brl, min_days=40):
    """Quantas ações dos EUA vale um BDR. None quando nenhuma fração é claramente a melhor."""
    gap = np.log(bdr_brl) - np.log(stock_usd) - np.log(usd_brl)
    gap = gap[np.isfinite(gap)]
    if len(gap) < min_days:
        return None
    center = np.median(gap)
    error = 2.5 * 1.4826 * np.median(np.abs(gap - center)) / np.sqrt(len(gap)) + 0.004
    (d1, best), (d2, _) = sorted((abs(center - np.log(float(r))), r) for r in RATIOS)[:2]
    return best if d1 < max(0.01, error) and d2 > 2 * d1 + 0.005 else None

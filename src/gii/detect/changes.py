"""Variação e volatilidade fora do padrão. Cada item é um convite a investigar, nunca um sinal."""

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from gii.core.text import fixed, signed

WINDOW = 250
SHORT = 20
OUTLIER = 3.0
HIGHER, LOWER = 2.0, 0.5


@dataclass(frozen=True)
class Detection:
    name: str
    kind: str  # variacao | volatilidade | residuo
    day: date
    text: str


def moves(values: pd.Series, is_rate: bool) -> pd.Series:
    """Preço: retorno logarítmico. Taxa: diferença em pontos percentuais."""
    changed = values.diff() if is_rate else np.log(values / values.shift())
    return changed.dropna()


def detect_changes(name: str, values: pd.Series, is_rate: bool = False) -> list[Detection]:
    """Olha o último pregão. Exige 250 variações anteriores: com menos, não há padrão."""
    changed = moves(values, is_rate)
    if len(changed) <= WINDOW:
        return []
    day = changed.index[-1].date()
    last, before = float(changed.iloc[-1]), changed.iloc[-WINDOW - 1 : -1]
    spread = float(before.std(ddof=1))
    if spread <= 0:
        return []
    found = []
    if abs(last) > OUTLIER * spread:
        amount = f"{signed(last, 2)} p.p." if is_rate else f"{signed((np.exp(last) - 1) * 100)}%"
        found.append(
            Detection(
                name,
                "variacao",
                day,
                f"variou {amount} em {day:%d/%m/%Y}, {fixed(abs(last) / spread, 1)} vezes o "
                "desvio-padrão dos 250 pregões anteriores",
            )
        )
    ratio = float(changed.tail(SHORT).std(ddof=1)) / float(changed.tail(WINDOW).std(ddof=1))
    # Um choque hoje já aumenta sozinho a oscilação: não contar o mesmo movimento duas vezes.
    if not found and (ratio > HIGHER or ratio < LOWER):
        word = "maior" if ratio > HIGHER else "menor"
        found.append(
            Detection(
                name,
                "volatilidade",
                day,
                f"oscilação {word} que o normal: a de 20 pregões é {fixed(ratio, 2)} vez(es) a "
                "de 250",
            )
        )
    return found

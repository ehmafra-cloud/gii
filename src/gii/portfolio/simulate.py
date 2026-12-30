"""Simulação de aporte. Não grava nada e não sugere o que comprar."""

from dataclasses import dataclass

from gii.calc.exposure import effective_number, hhi, weights
from gii.core.errors import GiiError


@dataclass(frozen=True)
class Simulation:
    before: dict[str, float]
    after: dict[str, float]
    hhi_before: float
    hhi_after: float
    number_before: float
    number_after: float


def simulate(values: dict[str, float], amount: float, split: dict[str, float]) -> Simulation:
    """`split`: percentual do aporte em cada ativo, escolhido pelo usuário, somando 100."""
    if amount <= 0:
        raise GiiError("o valor do aporte precisa ser maior que zero")
    if any(share < 0 for share in split.values()):
        raise GiiError("nenhum percentual pode ser negativo")
    if abs(sum(split.values()) - 100) > 0.01:
        raise GiiError(f"a distribuição soma {sum(split.values()):g}%, e precisa somar 100%")
    after = dict(values)
    for name, share in split.items():
        if share:
            after[name] = after.get(name, 0.0) + amount * share / 100
    old, new = weights(values), weights(after)
    return Simulation(old, new, hhi(old), hhi(new), effective_number(old), effective_number(new))

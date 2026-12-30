"""Exposição e concentração, sempre sobre a parte da carteira que tem preço."""

from collections.abc import Callable

from gii.portfolio.loader import Position
from gii.portfolio.valuation import Valuation

NOT_INFORMED = "não informado"
GROUPS: dict[str, Callable[[Position], str]] = {
    "ativo": lambda p: p.ticker,
    "classe": lambda p: p.asset_class,
    "moeda": lambda p: p.currency,
    "setor": lambda p: p.sector or NOT_INFORMED,
}


def weights(values: dict[str, float]) -> dict[str, float]:
    """Pesos do maior para o menor. Vazio se não há valor."""
    total = sum(values.values())
    if total <= 0:
        return {}
    ordered = sorted(values.items(), key=lambda item: (-item[1], item[0]))
    return {name: value / total for name, value in ordered}


def values_by(valuation: Valuation, group: str) -> dict[str, float]:
    found: dict[str, float] = {}
    for item in valuation.priced:
        name = GROUPS[group](item.position)
        found[name] = found.get(name, 0.0) + item.value
    return found


def hhi(shares: dict[str, float]) -> float:
    """Soma dos quadrados dos pesos: 1 é tudo num ativo só."""
    return sum(share**2 for share in shares.values())


def effective_number(shares: dict[str, float]) -> float:
    """A quantos ativos de mesmo peso a carteira equivale."""
    return 1 / hhi(shares) if shares else 0.0

"""Cinco situações que se excluem e somam 100% (seção 9.2)."""

from dataclasses import dataclass

import numpy as np

SCENARIOS = {
    "recessao": "Recessão",
    "estagnacao_inflacao": "Estagnação com inflação",
    "desaceleracao_alivio": "Desaceleração com alívio",
    "expansao_pressao": "Expansão com pressão",
    "expansao_alivio": "Expansão com alívio",
}
NAMES = tuple(SCENARIOS)
MIN_HISTORY = 24


@dataclass(frozen=True)
class Partition:
    reference: float  # crescimento normal
    limit: float  # inflação que incomoda
    history: np.ndarray | None
    model: np.ndarray | None
    used: np.ndarray
    cases: int
    cells: np.ndarray | None = None  # situação de cada trajetória


def classify(growth, inflation, reference: float, limit: float) -> np.ndarray:
    """0 a 4, na ordem de NAMES. Todo par de números cai em exatamente uma situação."""
    growth, inflation = np.asarray(growth, float), np.asarray(inflation, float)
    hot = inflation > limit
    slow = np.where(hot, 1, 2)
    fast = np.where(hot, 3, 4)
    return np.where(growth < 0, 0, np.where(growth < reference, slow, fast)).astype(int)


def shares(cells: np.ndarray) -> np.ndarray:
    return np.bincount(cells, minlength=5) / len(cells)


def partition(
    past: tuple[np.ndarray, np.ndarray] | None,
    future: tuple[np.ndarray, np.ndarray] | None,
    reference: float,
    limit: float,
) -> Partition | None:
    """Metade história, metade modelo. Sem um dos dois, vale o outro."""
    reference = max(reference, 0.1)
    history = model = cells = None
    count = 0
    if past is not None and len(past[0]) >= MIN_HISTORY:
        counts = np.bincount(classify(*past, reference, limit), minlength=5)
        count = int(counts.sum())
        # Trimestres vizinhos se sobrepõem: meio caso a mais em cada situação evita o zero.
        history = (counts / 4 + 0.5) / (counts.sum() / 4 + 2.5)
    if future is not None:
        cells = classify(*future, reference, limit)
        model = shares(cells)
    found = [p for p in (history, model) if p is not None]
    if not found:
        return None
    return Partition(reference, limit, history, model, np.mean(found, axis=0), count, cells)


def whole_percent(chances: np.ndarray) -> list[int]:
    """Inteiros que somam 100: quem perdeu mais no arredondamento recebe o que falta."""
    exact = 100 * np.asarray(chances, float) / np.sum(chances)
    floor = np.floor(exact).astype(int)
    order = np.argsort(-(exact - floor), kind="stable")
    floor[order[: 100 - int(floor.sum())]] += 1
    return floor.tolist()

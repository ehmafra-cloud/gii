"""Cenários que os dados sugerem: as trajetórias agrupadas em cinco famílias (seção 9.4)."""

from dataclasses import dataclass

import numpy as np

from gii.scenarios.pooling import cluster_paths
from gii.scenarios.simulation import Simulation

WORDS = {  # variável: (alta, baixa)
    "br_inflacao": ("inflação maior", "inflação menor"),
    "br_selic": ("Selic maior", "Selic menor"),
    "br_dolar": ("dólar mais caro", "dólar mais barato"),
    "br_atividade": ("Brasil mais forte", "Brasil mais fraco"),
    "br_bolsa": ("bolsa em alta", "bolsa em queda"),
    "us_juro_10a": ("juro longo dos EUA maior", "juro longo dos EUA menor"),
    "us_atividade": ("EUA mais fortes", "EUA mais fracos"),
    "us_credito": ("crédito mais apertado nos EUA", "crédito mais fácil nos EUA"),
    "commodities": ("commodities mais caras", "commodities mais baratas"),
}
SAMPLE = 2500
STRONG = 0.45  # desvios em relação à média das trajetórias


@dataclass(frozen=True)
class Family:
    chance: float
    name: str
    center: dict[str, float]  # variável: mudança em 12 meses na trajetória mais central


def families(simulation: Simulation, count: int = 5) -> list[Family]:
    names = [n for n in simulation.names if n in WORDS]
    changes = np.column_stack([simulation.change(n) for n in names])
    steps = []
    for name in names:
        window = simulation.window(name, 24)[:SAMPLE, 5::6]
        steps.append((window - window.mean(0)) / np.maximum(window.std(0), 1e-9))
    label, chance, center = cluster_paths(np.stack(steps, axis=2), count)
    z = (changes - changes.mean(0)) / np.maximum(changes.std(0), 1e-9)
    found = []
    for n in range(count):
        mean = z[:SAMPLE][label == n].mean(0)
        order = np.argsort(-np.abs(mean), kind="stable")[:3]
        words = [WORDS[names[i]][0 if mean[i] > 0 else 1] for i in order if abs(mean[i]) >= STRONG]
        name = ", ".join(words) or "perto do centro"
        middle = {v: float(changes[center[n], i]) for i, v in enumerate(names)}
        found.append(Family(float(chance[n]), name[0].upper() + name[1:], middle))
    return found

"""Acompanhamento com dados novos (seção 11.5). É um teste de operação, não prova de retorno."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from gii.core.clock import to_local
from gii.core.config import ExperimentConfig
from gii.validation.stats import net_series, weekly

LIMIT_TEXT = (
    "É um teste de operação, não uma prova de retorno. Com 26 semanas, um sinal sem valor só é "
    "acusado em cerca de 8% dos casos."
)
TEXTS = {
    "poucos_dados": "Poucos dados novos",
    "coerente": "Coerente com o histórico",
    "contrariado": "Contrariado pelos dados novos",
}


def lower_bound(
    history: np.ndarray, weeks: int, block: int = 8, draws: int = 5000, seed: int = 2027
) -> float:
    """5º percentil da média semanal de 'weeks' semanas, por blocos do histórico avaliado."""
    rng = np.random.default_rng(seed)
    n_blocks = -(-weeks // block)
    starts = rng.integers(0, len(history), size=(draws, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)) % len(history)  # bloco circular
    return float(np.quantile(history[idx.reshape(draws, -1)[:, :weeks]].mean(axis=1), 0.05))


@dataclass(frozen=True)
class Tracking:
    state: str  # poucos_dados | coerente | contrariado
    weeks: int
    mean: float | None  # média semanal das semanas novas
    bound: float | None


def judge(history: np.ndarray, new: np.ndarray, config: ExperimentConfig) -> Tracking:
    rules = config.acompanhamento
    if len(new) < rules.semanas_minimas:
        return Tracking("poucos_dados", len(new), None, None)
    bound = lower_bound(history, len(new), rules.bloco_bootstrap, rules.sorteios, rules.semente)
    mean = float(np.mean(new))
    return Tracking("contrariado" if mean < bound else "coerente", len(new), mean, bound)


def new_weeks(
    factors: pd.DataFrame,
    first_seen: pd.Series,
    betas: dict[str, float],
    registered_at: datetime,
    config: ExperimentConfig,
) -> pd.Series:
    """Série avaliada das semanas inteiras depois do registro, com captura também posterior.

    Usa os coeficientes da regressão histórica, sem recalcular.
    """
    day = to_local(registered_at).date()
    monday = pd.Timestamp(day + timedelta(days=7 - day.weekday()))
    net = weekly(net_series(factors, config))
    controls = weekly(factors[list(betas)])
    evaluated = net - sum(controls[name] * beta for name, beta in betas.items()).loc[net.index]
    limit = pd.Timestamp(registered_at).tz_convert(None)
    seen = first_seen.groupby(
        first_seen.index - pd.to_timedelta(first_seen.index.day_of_week, unit="D")
    ).min()
    done = evaluated.index + pd.Timedelta(days=4) <= factors.index[-1]  # sexta já conhecida
    fresh = (evaluated.index >= monday) & (seen.loc[evaluated.index] > limit).to_numpy() & done
    return evaluated[fresh]

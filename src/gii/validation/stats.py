"""Estatística do experimento (seção 11.3): regressão, DSR, robustez e medidas mostradas."""

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import kurtosis, norm, skew

from gii.calc.a0 import managed_weights, net_returns
from gii.core.config import ExperimentConfig
from gii.core.errors import GiiError

EULER = 0.5772156649015329
WEEKS = 52
BEST_BLOCK = 52
MIN_WEEKS = 104
SUBPERIODS = 6


def deflated_sharpe(returns: np.ndarray, trial_sharpes: list[float]) -> float:
    """returns: por período, sem sobreposição. trial_sharpes: um por configuração já testada."""
    n, t = len(trial_sharpes), len(returns)
    sr = returns.mean() / returns.std(ddof=1)
    if n <= 1:
        sr0 = 0.0  # caso à parte: a fórmula daria menos infinito
    else:
        spread = float(np.std(trial_sharpes, ddof=1))
        sr0 = spread * ((1 - EULER) * norm.ppf(1 - 1 / n) + EULER * norm.ppf(1 - 1 / (n * math.e)))
    g3, g4 = skew(returns), kurtosis(returns, fisher=False)
    return float(
        norm.cdf((sr - sr0) * math.sqrt(t - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr**2))
    )


def weekly(daily: pd.Series | pd.DataFrame):
    """Retornos compostos dentro de cada semana ISO. O índice é a segunda-feira."""
    monday = daily.index - pd.to_timedelta(daily.index.day_of_week, unit="D")
    return (1 + daily).groupby(monday).prod() - 1


@dataclass(frozen=True)
class Fit:
    alpha: float  # ganho por semana
    t: float
    betas: dict[str, float]
    evaluated: pd.Series  # ganho mais o resíduo de cada semana


def regress(net: pd.Series, controls: pd.DataFrame, lags: int) -> Fit:
    """Retorno semanal líquido contra os fatores, com erro-padrão Newey-West."""
    if len(net) < MIN_WEEKS:
        raise GiiError(f"só há {len(net)} semanas para o teste; são precisas {MIN_WEEKS}")
    design = sm.add_constant(controls.loc[net.index], has_constant="add")
    fitted = sm.OLS(net, design).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    alpha = float(fitted.params["const"])
    return Fit(
        alpha=alpha,
        t=float(fitted.tvalues["const"]),
        betas={name: float(fitted.params[name]) for name in controls},
        evaluated=alpha + fitted.resid,
    )


def mean_t(values: pd.Series, lags: int) -> float:
    fitted = sm.OLS(values.to_numpy(), np.ones(len(values))).fit(
        cov_type="HAC", cov_kwds={"maxlags": lags}
    )
    return float(fitted.tvalues[0])


def without_best_block(values: pd.Series, block: int = BEST_BLOCK) -> pd.Series:
    """Tira as `block` semanas seguidas de maior soma."""
    sums = values.rolling(block).sum().to_numpy()
    end = int(np.nanargmax(sums))
    keep = np.ones(len(values), dtype=bool)
    keep[end - block + 1 : end + 1] = False
    return values[keep]


def sharpe(values: pd.Series) -> float:
    return float(values.mean() / values.std(ddof=1))


@dataclass(frozen=True)
class Study:
    """Tudo o que o portão precisa e a tela mostra, num período."""

    fit: Fit
    measures: dict


def net_series(factors: pd.DataFrame, config: ExperimentConfig, stress: float = 1.0) -> pd.Series:
    a0, costs = config.a0, config.custos
    weight = managed_weights(factors["WML"], a0.vol_alvo, a0.janela_pregoes, a0.peso_maximo)
    return net_returns(
        factors["WML"],
        weight,
        costs.por_lado,
        costs.giro_mensal_por_ponta,
        costs.aluguel_ao_ano,
        stress,
    )


def study(factors: pd.DataFrame, config: ExperimentConfig, trials: list[float]) -> Study:
    """`trials`: Sharpe semanal, no desenvolvimento, de cada configuração já rodada na família.

    Lista vazia: esta é a primeira, e vale o Sharpe dela mesma.
    """
    lags, costs = config.newey_west_defasagens, config.custos
    controls = weekly(factors[config.controles])
    net = net_series(factors, config)
    fit = regress(weekly(net), controls, lags)
    stressed = regress(weekly(net_series(factors, config, 2.0)), controls, lags)
    evaluated = fit.evaluated
    trials = trials or [sharpe(evaluated)]

    weight = managed_weights(
        factors["WML"], config.a0.vol_alvo, config.a0.janela_pregoes, config.a0.peso_maximo
    ).reindex(net.index)
    ones = pd.Series(1.0, index=net.index)
    simple = net_returns(
        factors["WML"].reindex(net.index),
        ones,
        costs.por_lado,
        costs.giro_mensal_por_ponta,
        costs.aluguel_ao_ano,
    )
    simple_fit = regress(weekly(simple), controls, lags)
    wealth = (1 + net).cumprod()
    years = (1 + net).groupby(net.index.year).prod() - 1
    size = len(evaluated) // SUBPERIODS
    parts = []
    for n in range(SUBPERIODS):
        stop = len(evaluated) if n == SUBPERIODS - 1 else (n + 1) * size
        part = evaluated.iloc[n * size : stop]
        parts.append(
            {
                "de": f"{part.index[0]:%Y-%m-%d}",
                "ate": f"{part.index[-1]:%Y-%m-%d}",
                "ganho_anual": float(part.mean() * WEEKS),
            }
        )
    gross = weight * factors["WML"].reindex(net.index)
    measures = {
        "de": f"{net.index[0]:%Y-%m-%d}",
        "ate": f"{net.index[-1]:%Y-%m-%d}",
        "semanas": len(evaluated),
        "ganho_anual": fit.alpha * WEEKS,
        "volatilidade_anual": float(evaluated.std(ddof=1) * WEEKS**0.5),
        "sharpe_semanal": sharpe(evaluated),
        "sharpe_anual": sharpe(evaluated) * WEEKS**0.5,
        "t": fit.t,
        "dsr": deflated_sharpe(evaluated.to_numpy(), trials),
        "configuracoes_na_familia": len(trials),
        "maior_queda": float((wealth / wealth.cummax().clip(lower=1.0) - 1).min()),
        "pior_ano": {"ano": int(years.idxmin()), "retorno": float(years.min())},
        "giro_anual": float(
            (2 * weight.diff().abs().fillna(weight)).sum() / len(net) * 252
            + 48 * costs.giro_mensal_por_ponta * weight.mean()
        ),
        "custo_anual": float((gross - net).mean() * 252),
        "peso_medio": float(weight.mean()),
        "subperiodos": parts,
        "exposicoes": fit.betas,
        "ganho_custos_dobrados": stressed.alpha * WEEKS,
        "t_sem_melhores_52_semanas": mean_t(without_best_block(evaluated), lags),
        "momentum_simples": {
            "ganho_anual": simple_fit.alpha * WEEKS,
            "t": simple_fit.t,
            "sharpe_anual": sharpe(simple_fit.evaluated) * WEEKS**0.5,
        },
    }
    return Study(fit, measures)

"""Estratégias entre classes de ativo, no tempo. Decidem no fim do mês e valem no mês seguinte."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

COST = 0.10  # % do que troca de lugar
RISKY = ("at_bolsa_br", "at_bolsa_eua", "at_ouro", "at_dolar", "at_ipca_10a", "at_prefixado_5a",
         "at_fiis")  # fmt: skip


@dataclass
class Classes:
    """Retornos mensais em % das classes, mais o que as regras olham."""

    daily: pd.DataFrame  # nível diário de cada classe
    cash: pd.Series  # nível diário do Tesouro Selic
    rates: dict[str, pd.Series]  # indicadores de juros, mensais
    stress: pd.Series | None = None  # votos de estresse da bolsa, por dia

    def __post_init__(self) -> None:
        month = self.daily.resample("ME").last()
        self.returns = 100 * month.pct_change(fill_method=None)
        self.cash_returns = 100 * self.cash.resample("ME").last().pct_change(fill_method=None)
        self.vol = self.daily.apply(np.log).diff().rolling(63, min_periods=40).std()
        self.vol = self.vol.resample("ME").last() * np.sqrt(252)
        self.level = month


@dataclass(frozen=True)
class ClassWalk:
    months: pd.PeriodIndex
    result: np.ndarray  # % no mês, depois do custo
    reference: np.ndarray
    cash: np.ndarray
    now: str  # o que a regra diz hoje, em palavras

    @property
    def excess(self) -> np.ndarray:
        """O que sobra depois de descontar a mesma dose de risco da referência.

        Sem isso, uma regra que passa metade do tempo fora da bolsa pareceria boa ou ruim só porque a
        bolsa caiu ou subiu no período.
        """
        mine, base = self.result - self.cash, self.reference - self.cash
        size = float(np.var(base))
        beta = float(np.cov(mine, base, ddof=0)[0, 1] / size) if size > 1e-12 else 0.0
        return mine - np.clip(beta, 0.0, 1.5) * base


def _run(
    c: Classes, weights: pd.DataFrame, reference: pd.Series, now: str, cost: float = COST
) -> ClassWalk | None:
    """weights: peso no fim do mês; o resto fica no Tesouro Selic. Vale para o mês seguinte."""
    known = weights.dropna(how="all")
    if len(known) < 13:
        return None
    held = known.shift(1).iloc[1:]
    returns = c.returns.reindex(held.index)[held.columns]
    cash = c.cash_returns.reindex(held.index)
    rest = 1 - held.sum(axis=1, min_count=1)
    result = (held * returns.where(held.abs() > 0, 0.0)).sum(axis=1, min_count=1) + rest * cash
    traded = held.diff().abs().sum(axis=1).fillna(held.abs().sum(axis=1))
    result = result - cost * traded
    both = pd.DataFrame({"r": result, "b": reference.reindex(held.index), "c": cash}).dropna()
    if len(both) < 12:
        return None
    months = pd.PeriodIndex(both.index, freq="M")
    return ClassWalk(months, both["r"].to_numpy(), both["b"].to_numpy(), both["c"].to_numpy(), now)


def _pick(c: Classes, names: tuple[str, ...]) -> list[str]:
    return [n for n in names if n in c.returns and c.returns[n].notna().sum() >= 36]


def trend(c: Classes) -> ClassWalk | None:
    """Sinal de 1, 3 e 12 meses, sem aposta na queda, com risco igual por classe."""
    names = _pick(c, RISKY)
    if len(names) < 3:
        return None
    log = np.log(c.level[names])
    sign = sum(np.sign(log - log.shift(n)) for n in (1, 3, 12)) / 3
    size = (0.10 / c.vol[names]).clip(upper=1.0)
    weights = (sign.clip(lower=0) * size).where(sign.notna() & size.notna())
    weights = weights.div(weights.notna().sum(axis=1), axis=0).fillna(0.0)
    weights = weights[sign.notna().sum(axis=1) >= 3]
    base = c.returns[names].mean(axis=1)
    on = [n for n in names if len(sign) and sign[n].iloc[-1] > 0]
    return _run(c, weights, base, f"exposto a {', '.join(on) or 'nada: só Tesouro Selic'}")


def target_vol(c: Classes) -> ClassWalk | None:
    if "at_bolsa_br" not in c.vol:
        return None
    vol = c.vol["at_bolsa_br"].dropna()
    normal = vol.expanding(24).median()
    weights = (normal / vol).clip(upper=1.0).to_frame("at_bolsa_br")
    now = (
        f"{100 * weights.iloc[-1, 0]:.0f}% na bolsa" if weights.notna().iloc[-1, 0] else "sem dado"
    )
    return _run(c, weights, c.returns["at_bolsa_br"], now)


def equal_risk(c: Classes) -> ClassWalk | None:
    names = _pick(c, RISKY)
    if len(names) < 3:
        return None
    inverse = 1 / c.vol[names]
    weights = inverse.div(inverse.sum(axis=1), axis=0).where(inverse.notna().sum(axis=1) >= 3)
    last = weights.iloc[-1].dropna().sort_values(ascending=False)
    now = "maiores pesos: " + ", ".join(f"{n} {100 * v:.0f}%" for n, v in last.head(3).items())
    return _run(
        c,
        weights.fillna(0.0).where(weights.notna().any(axis=1)),
        c.returns[names].mean(axis=1),
        now,
    )


def regime(c: Classes) -> ClassWalk | None:
    if c.stress is None or "at_bolsa_br" not in c.returns:
        return None
    votes = c.stress.resample("ME").last()
    weights = (1 - votes / 3).to_frame("at_bolsa_br")
    now = f"{100 * weights.iloc[-1, 0]:.0f}% na bolsa, com {votes.iloc[-1]:.0f} de 3 votos de estresse"
    return _run(c, weights, c.returns["at_bolsa_br"], now)


def best_classes(c: Classes) -> ClassWalk | None:
    names = _pick(c, RISKY)
    if len(names) < 4:
        return None
    log = np.log(c.level[names])
    past = log.shift(1) - log.shift(12)
    place = past.rank(axis=1, ascending=False)
    weights = (place <= 3).astype(float) / 3
    weights = weights.where(past.notna().sum(axis=1) >= 4)
    on = [n for n in names if weights[n].iloc[-1] > 0]
    return _run(
        c, weights, c.returns[names].mean(axis=1), f"as três que mais subiram: {', '.join(on)}"
    )


def high_real_rate(c: Classes) -> ClassWalk | None:
    rate, name = c.rates.get("br_juro_real_10a"), "at_ipca_10a"
    if rate is None or name not in c.returns:
        return None
    rank = rate.expanding(36).apply(lambda x: (x <= x[-1]).mean(), raw=True)
    weights = (rank >= 0.6).astype(float).where(rank.notna()).to_frame(name)
    last = 100 * float(rank.iloc[-1])
    now = f"taxa real maior que em {last:.0f}% da história: " + ("dentro" if last >= 60 else "fora")
    return _run(c, weights, c.returns[name], now)


def carry_curve(c: Classes) -> ClassWalk | None:
    long, short, name = c.rates.get("br_juro_pre_5a"), c.rates.get("br_selic"), "at_prefixado_5a"
    if long is None or short is None or name not in c.returns:
        return None
    slope = (long - short.reindex(long.index, method="ffill")).dropna()
    weights = (slope > 0).astype(float).to_frame(name)
    now = (
        f"curva {'inclinada' if slope.iloc[-1] > 0 else 'invertida'} em {slope.iloc[-1]:+.1f} ponto"
    )
    return _run(c, weights, c.returns[name], now)


def nominal_or_real(c: Classes) -> ClassWalk | None:
    implied, expected = c.rates.get("br_inflacao_embutida_5a"), c.rates.get("br_focus_ipca_longo")
    names = ["at_prefixado_5a", "at_ipca_5a"]
    if implied is None or expected is None or any(n not in c.returns for n in names):
        return None
    gap = (implied - expected.reindex(implied.index, method="ffill")).dropna()
    cheap = gap > gap.expanding(24).median()  # inflação embutida cara: o prefixado leva vantagem
    weights = pd.DataFrame({names[0]: cheap.astype(float), names[1]: (~cheap).astype(float)})
    now = "prefixado" if cheap.iloc[-1] else "IPCA+"
    return _run(
        c,
        weights,
        c.returns[names].mean(axis=1),
        f"prefere {now}: prêmio de {gap.iloc[-1]:+.1f} ponto",
    )


def turn_of_month(c: Classes) -> ClassWalk | None:
    """Bolsa do último dia do mês ao terceiro do seguinte. Entra e sai todo mês."""
    if "at_bolsa_br" not in c.daily:
        return None
    level = c.daily["at_bolsa_br"].dropna()
    move, cash = np.log(level).diff(), np.log(c.cash.reindex(level.index, method="ffill")).diff()
    month = level.index.to_period("M")
    order = pd.Series(range(len(level)), index=level.index)
    first = order.groupby(month).transform("min")
    last = order.groupby(month).transform("max")
    inside = ((order - first) < 3) | (order == last)
    result = 100 * np.expm1(move.where(inside, cash).groupby(month).sum()) - 2 * COST
    base = 100 * np.expm1(move.groupby(month).sum())
    flat = 100 * np.expm1(cash.groupby(month).sum())
    both = pd.DataFrame({"r": result, "b": base, "c": flat}).iloc[1:].dropna()
    if len(both) < 12:
        return None
    columns = (both[n].to_numpy() for n in "rbc")
    return ClassWalk(both.index, *columns, "vale nos 4 dias em torno da virada")


RULES: dict[str, Callable[[Classes], ClassWalk | None]] = {
    "tendencia": trend,
    "volatilidade_alvo": target_vol,
    "risco_igual": equal_risk,
    "regime": regime,
    "melhores_classes": best_classes,
    "juro_real_alto": high_real_rate,
    "carregar_curva": carry_curve,
    "pre_ou_ipca": nominal_or_real,
    "virada_mes": turn_of_month,
}

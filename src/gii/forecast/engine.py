"""Previsões com faixa, régua e histórico de acerto. Nada aparece sem os três (R16)."""

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.stats import t as student

from gii.core.config import Target
from gii.forecast import baselines
from gii.forecast.bands import adaptive_half_width
from gii.forecast.history import History, Monthly
from gii.forecast.targets import goal_date, label, measured, shift_back

BACK_MONTHS = 180
WARM = 24
MIN_MODEL = {False: 36, True: 60}  # previsões testadas antes de um modelo aparecer; True: mercado
NORMAL_80 = 1.2816

Model = Callable[[History, Target, pd.Timestamp, pd.Timestamp], float]


@dataclass
class Trial:
    """Um candidato testado em tempo simulado."""

    name: str
    now: float
    errors: pd.Series  # mês-alvo -> valor menos previsão

    @property
    def rmse(self) -> float:
        return float(np.sqrt(np.mean(self.errors**2)))


@dataclass(frozen=True)
class Forecast:
    target: Target
    months: int
    goal: pd.Timestamp
    start: float
    p10: float
    p50: float
    p90: float
    baseline: float
    baseline_p10: float
    baseline_p90: float
    gain: float | None  # 1 - erro do modelo / erro da régua
    tests: int
    p_value: float | None
    model: str
    history: str
    grade: str
    covered: float | None  # acerto passado da faixa de 80%
    parts: dict[str, float] = field(default_factory=dict)  # previsão de cada candidato

    @property
    def id(self) -> str:
        return f"prev_{self.target.id}_{self.goal:%Y%m}"

    @property
    def date(self) -> str:
        return label(self.goal)

    @property
    def wins(self) -> bool:
        return self.model != "regua"


def diebold_mariano(worse: np.ndarray, better: np.ndarray, horizon: int) -> float:
    """p-valor de o segundo errar menos que o primeiro. Correção de Harvey, Leybourne e Newbold."""
    d = worse**2 - better**2
    n = len(d)
    if n < 8 or np.allclose(d, 0):
        return 1.0
    centered = d - d.mean()
    lags = min(max(horizon - 1, 0), n // 3)
    variance = centered @ centered / n
    for k in range(1, lags + 1):
        variance += 2 * (1 - k / (lags + 1)) * (centered[k:] @ centered[:-k]) / n
    if variance <= 0:
        return 1.0
    correction = max((n + 1 - 2 * horizon + horizon * (horizon - 1) / n) / n, 0.05)
    statistic = d.mean() / np.sqrt(variance / n) * np.sqrt(correction)
    return float(1 - student.cdf(statistic, n - 1))


class Forecaster:
    def __init__(self, history: History, today: pd.Timestamp, models: dict[str, Model]) -> None:
        self.history, self.today, self.models = history, today, models

    def run(self, target: Target) -> list[Forecast]:
        data = self.history.monthly(target.indicador)
        if data is None or data.at(self.today).empty:
            return []
        item = self.history.panel.items.get(target.indicador)
        frequency = item.spec.freq if item else "diaria"
        kind = item.spec.historico if item else "mercado"
        found = []
        for months in target.horizontes:
            goal = goal_date(target, frequency, self.today, months)
            forecast = self._one(target, data, months, goal, frequency, kind)
            if forecast and forecast.date not in {f.date for f in found}:
                found.append(forecast)
        return found

    def _one(
        self,
        target: Target,
        data: Monthly,
        months: int,
        goal: pd.Timestamp,
        frequency: str,
        kind: str,
    ) -> Forecast | None:
        known = data.at(self.today)
        if target.medida != "variacao" and goal <= known.index[-1]:
            return None  # já foi publicado
        base = self._trial("regua", baselines.predict, target, data, months, frequency)
        if base is None:
            return None
        trials = [base]
        for name, model in self.models.items():
            trial = self._trial(name, model, target, data, months, frequency)
            if trial is not None:
                trials.append(trial)
        chosen, gain, p_value, tests, model = self._choose(target, trials, months)
        scale = self._scale(target, data, chosen.errors.index)
        half, covered = self._band(chosen, scale)
        base_half, _ = self._band(base, scale)
        grade = "B" if model != "regua" and gain and gain >= 0.03 else "C"
        if len(base.errors) < WARM:
            grade = "D"
        return Forecast(
            target=target,
            months=months,
            goal=goal,
            start=float(known.iloc[-1]),
            p10=chosen.now - half,
            p50=chosen.now,
            p90=chosen.now + half,
            baseline=base.now,
            baseline_p10=base.now - base_half,
            baseline_p90=base.now + base_half,
            gain=gain,
            tests=tests,
            p_value=p_value,
            model=model,
            history=kind,
            grade=grade,
            covered=covered,
            parts={t.name: t.now for t in trials},
        )

    def _trial(
        self, name: str, model: Model, target: Target, data: Monthly, months: int, frequency: str
    ) -> Trial | None:
        """Refaz a previsão em cada mês do passado, só com o que se conhecia no mesmo dia do mês."""
        now = model(
            self.history, target, self.today, goal_date(target, frequency, self.today, months)
        )
        if not np.isfinite(now):
            return None
        actual = measured(data.values, target.medida)
        errors: dict[pd.Timestamp, float] = {}
        step = 3 if frequency == "trimestral" else 1
        for back in range(BACK_MONTHS, 0, -step):
            day = shift_back(self.today, back, self.today.day)
            goal = goal_date(target, frequency, day, months)
            if goal not in actual.index or goal >= self.today or goal in errors:
                continue
            value = float(actual[goal])
            if target.medida == "variacao":
                before = data.at(day)
                if before.empty:
                    continue
                value = 100 * (value / float(before.iloc[-1]) - 1)
            guess = model(self.history, target, day, goal)
            if np.isfinite(guess):
                errors[goal] = value - guess
        if len(errors) < 8:
            return None
        return Trial(name, float(now), pd.Series(errors).sort_index())

    def _choose(self, target: Target, trials: list[Trial], months: int):
        """Combinação dos candidatos que não erram demais, se ela vencer a régua (seção 8.4)."""
        base, others = trials[0], trials[1:]
        none = base, None, None, len(base.errors), "regua"
        if not others:
            return none
        frame = pd.DataFrame({t.name: t.errors for t in trials}).dropna()
        tests = len(frame)
        if tests < MIN_MODEL[target.mercado]:
            return none
        errors = walk_combination(frame)
        weights = combination_weights(frame.to_numpy())
        warm = errors.notna()
        mine, reference = errors[warm].to_numpy(), frame.loc[warm, "regua"].to_numpy()
        if len(mine) < MIN_MODEL[target.mercado] - WARM:
            return none
        gain = 1 - float(np.sqrt(np.mean(mine**2)) / np.sqrt(np.mean(reference**2)))
        p_value = diebold_mariano(reference, mine, max(months, 1))
        limit = 0.05 / len(others) if target.mercado else 0.10
        accepted = gain > 0 and (not target.mercado or (gain >= 0.03 and p_value <= limit))
        if not accepted:
            return base, gain, p_value, len(mine), "regua"
        now = sum(w * t.now for w, t in zip(weights, trials, strict=True))
        used = "+".join(t.name for w, t in zip(weights, trials, strict=True) if w > 0.05)
        return Trial("combinada", now, errors[warm]), gain, p_value, len(mine), used

    def _scale(self, target: Target, data: Monthly, goals: pd.Index) -> np.ndarray | None:
        """Volatilidade de 12 meses conhecida antes de cada alvo. Só para mercado."""
        if not target.mercado:
            return None
        values = data.values
        change = np.log(values).diff() if (values > 0).all() else values.diff()
        vol = change.rolling(12).std().shift(1)
        found = vol.reindex(goals, method="ffill").to_numpy("float64")
        now = float(change.rolling(12).std().iloc[-1])
        if not np.isfinite(now) or now <= 0:
            return None
        typical = np.nanmedian(found) if np.isfinite(found).any() else now
        clean = np.where(np.isfinite(found) & (found > 0), found, typical)
        return np.append(clean, now)

    def _band(self, trial: Trial, scale: np.ndarray | None) -> tuple[float, float | None]:
        errors = trial.errors.to_numpy()
        if len(errors) < WARM:
            size = float(np.sqrt(np.mean(errors**2)))
            return NORMAL_80 * size * 1.25, None
        if scale is None or len(scale) != len(errors) + 1:
            half = adaptive_half_width(errors, warm=WARM)
            inside = np.abs(errors[WARM:]) <= half[WARM:-1]
            return float(half[-1]), float(inside.mean()) if len(inside) else None
        unit = adaptive_half_width(errors / scale[:-1], warm=WARM)
        inside = np.abs(errors[WARM:] / scale[:-1][WARM:]) <= unit[WARM:-1]
        return float(unit[-1] * scale[-1]), float(inside.mean()) if len(inside) else None


def combination_weights(errors: np.ndarray, window: int = 60) -> np.ndarray:
    """Inverso do erro quadrático recente, metade do caminho até pesos iguais (seção 8.2)."""
    size = np.maximum(np.mean(errors[-window:] ** 2, axis=0), 1e-12)
    root = np.sqrt(size)
    kept = root <= 1.5 * root.min()
    inverse = np.where(kept, 1 / size, 0.0)
    return 0.5 * inverse / inverse.sum() + 0.5 * kept / kept.sum()


def walk_combination(frame: pd.DataFrame) -> pd.Series:
    """Erro da combinação em cada data, com pesos escolhidos só pelos erros anteriores."""
    errors = frame.to_numpy()
    out = np.full(len(errors), np.nan)
    for n in range(WARM, len(errors)):
        out[n] = errors[n] @ combination_weights(errors[:n])
    return pd.Series(out, index=frame.index)

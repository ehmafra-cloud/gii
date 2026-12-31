"""Confere previsões vencidas pelo PRIMEIRO valor publicado, e não pelo revisado."""

from collections.abc import Callable
from datetime import datetime, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from gii.core.clock import SAO_PAULO
from gii.core.config import Config, Event, Target
from gii.data.asof import first_known_after
from gii.features.derived import Evaluator, MissingData
from gii.features.indicators import _expand
from gii.forecast.ledger import Prediction, read_outcomes, read_predictions, record_outcomes
from gii.forecast.targets import by_month, happened, measured

DAY = timedelta(days=1)
Assets = Callable[[str], pd.Series | None]  # preços do cache local: 'at_bolsa_br' -> série


class Resolver:
    def __init__(self, con, config: Config, known_at: datetime, assets: Assets) -> None:
        self.con, self.config, self.known_at, self.assets = con, config, known_at, assets
        self.goals: dict[str, Target | Event] = {
            g.id: g for g in (*config.targets.alvos, *config.targets.eventos)
        }
        self.specs = {i.id: i for i in config.indicators.indicadores}
        self._views: dict[datetime, Evaluator] = {}

    def outcome(self, prediction: Prediction) -> tuple[float, str] | None:
        """(valor, quando foi conhecido), ou None se ainda não venceu."""
        goal = self.goals.get(prediction.alvo)
        if goal is None:
            return None
        end = pd.Timestamp(f"{prediction.data_alvo}-01") + pd.offsets.MonthEnd(0)
        found = self._first_view(goal.indicador, end)
        if found is None:
            return None
        values, frequency, known = found
        series = measured(by_month(values, frequency), goal.medida)
        if end not in series.index:
            return None
        if isinstance(goal, Target):
            value = float(series[end])
            if goal.medida == "variacao":
                value = 100 * (value / prediction.inicio - 1)
            return value, known
        origin = pd.Timestamp(prediction.origem[:10]) + pd.offsets.MonthEnd(0)
        path = series[(series.index > origin) & (series.index <= end)].to_numpy("float64")
        if goal.regra == "sahm":
            history = series[series.index <= origin].tail(14).to_numpy("float64")
            path = np.concatenate([history, path])
            if len(history) < 14:
                return None
        if not len(path):
            return None
        return float(bool(happened(goal, path, prediction.inicio))), known

    def _first_view(self, name: str, end: pd.Timestamp) -> tuple[pd.Series, str, str] | None:
        """Série do indicador como era conhecida quando o período terminou de ser publicado."""
        if name.startswith("at_"):
            values = self.assets(name)
            if values is None or values.index[-1] <= end:
                return None
            return values, "diaria", self.known_at.isoformat(timespec="seconds")
        base = name if name in self.specs else name.rpartition("_")[0]
        spec = self.specs.get(base)
        if spec is None:
            return None
        try:
            now = self._view(self.known_at)
            now.indicator(base)
            closed = spec.freq in ("mensal", "trimestral")
            instant = first_known_after(
                self.con, sorted(now.names(base)), end.date(), self.known_at, inclusive=closed
            )
            if instant is None:
                return None
            # A meta Selic já vem com datas futuras: conta a partir do fim do período.
            instant = max(instant, datetime.combine(end.date() + DAY, time.min, SAO_PAULO))
            if instant > self.known_at:
                return None
            values = self._view(instant).indicator(base)
        except MissingData:
            return None
        if base != name:
            derived = {i.spec.id: i.values for i in _expand(spec, values, ())}
            values = derived.get(name)
            if values is None:
                return None
        return values, spec.freq, instant.isoformat(timespec="seconds")

    def _view(self, instant: datetime) -> Evaluator:
        if instant not in self._views:
            self._views[instant] = Evaluator(self.con, self.config.indicators, instant)
        return self._views[instant]


def resolve_due(con, root: Path, config: Config, known_at: datetime, assets: Assets) -> int:
    """Registra o resultado das previsões vencidas. Devolve quantas venceram agora."""
    done = read_outcomes(root)
    resolver = Resolver(con, config, known_at, assets)
    found: dict[tuple[str, str, str], dict] = {}
    for prediction in read_predictions(root):
        key = prediction.alvo, prediction.data_alvo, prediction.pacote
        if key in done or key in found or prediction.data_alvo > f"{known_at:%Y-%m}":
            continue
        result = resolver.outcome(prediction)
        if result is not None:
            value, known = result
            found[key] = {
                "alvo": key[0],
                "data_alvo": key[1],
                "pacote": key[2],
                "valor": value,
                "conhecido_em": known,
            }
    return record_outcomes(root, [found[k] for k in sorted(found)])

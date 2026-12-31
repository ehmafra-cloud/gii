"""Do catálogo às medidas: carrega, transforma, mede e dá a nota de confiabilidade."""

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from gii.core.clock import to_local
from gii.core.config import Config, Indicator, Source
from gii.features.cycles import deseasonalize, hamilton_cycle, last_turn
from gii.features.derived import Evaluator, MissingData
from gii.features.scales import MIN_OBS, SCALES, scale_code, scale_measures

TRENDING = ("indice", "preco")  # medidos em %, e a posição histórica é a da variação em 12 meses
PERIOD_DAYS = {"diaria": 1, "semanal": 7, "mensal": 31, "trimestral": 92}
PANDEMIC = (pd.Timestamp(2020, 3, 1), pd.Timestamp(2020, 8, 31))
GRADES = "ABCD"
ORIGIN_NAMES = {"3m": "curta", "12m": "média", "5a": "longa"}


@dataclass
class Item:
    """Um indicador com a sua história e as suas medidas."""

    spec: Indicator
    values: pd.Series
    sources: tuple[str, ...]
    measures: dict[str, float] = field(default_factory=dict)
    code: str = ""  # escalas curta, média e longa
    grade: str = "C"
    late_days: int = 0
    turn: tuple[str, pd.Timestamp] | None = None
    twin: str | None = None
    adjusted: bool = False  # o ajuste sazonal é do GII
    conflict: str = ""  # a outra fonte e o tamanho da diferença

    @property
    def ref(self) -> pd.Timestamp:
        return self.values.index[-1]

    @property
    def ref_text(self) -> str:
        return ref_text(self.ref, self.spec.freq)

    @property
    def last(self) -> float:
        return float(self.values.iloc[-1])


@dataclass
class Panel:
    items: dict[str, Item]
    missing: dict[str, str]  # indicador -> por que não há dado
    known_at: datetime

    def get(self, name: str) -> pd.Series | None:
        item = self.items.get(name)
        return None if item is None else item.values

    def monthly(self, name: str, how: str = "last") -> pd.Series | None:
        """Série por mês, com o fim do mês como índice. Mês ainda aberto entra."""
        values = self.get(name)
        if values is None:
            return None
        grouped = values.resample("ME")
        return (grouped.mean() if how == "mean" else grouped.last()).dropna()


def grade_worst(*grades: str) -> str:
    return max(grades, key=GRADES.index)


def build_panel(
    con, config: Config, known_at: datetime, seen: dict[str, str] | None = None
) -> Panel:
    """`seen`: última referência de cada indicador no pacote anterior, para medir a novidade."""
    evaluator = Evaluator(con, config.indicators, known_at)
    output = {s.id: s for s in config.sources.fontes}
    items: dict[str, Item] = {}
    missing: dict[str, str] = {}
    for spec in config.indicators.indicadores:
        try:
            values = evaluator.indicator(spec.id)
        except MissingData as exc:
            missing[spec.id] = str(exc)
            continue
        sources = tuple(sorted(evaluator.sources(spec.id)))
        spec = spec.model_copy(update={"saida": _strictest(spec, sources, output)})
        conflict = _conflict(evaluator, spec, values)
        for item in _expand(spec, values, sources):
            item.conflict = conflict
            items[item.spec.id] = item
    today = pd.Timestamp(to_local(known_at).date())
    for item in items.values():
        measure(item, today, (seen or {}).get(item.spec.id))
    _find_twins(items)
    return Panel(items, missing, known_at)


def _conflict(evaluator: Evaluator, spec: Indicator, values: pd.Series) -> str:
    """Compara com a segunda fonte nos últimos 12 períodos em comum."""
    if not spec.confere:
        return ""
    try:
        other = evaluator.raw(spec.confere)
    except MissingData:
        return ""
    if spec.freq == "mensal":  # a outra fonte pode ser diária
        other = other.resample("ME").mean()
    mine, other = values.align(other, join="inner")
    gap = (mine - other).abs().tail(12)
    if gap.empty or gap.max() <= spec.folga:
        return ""
    when = ref_text(gap.idxmax(), spec.freq)
    return f"difere de {spec.confere} em até {gap.max():.3g} ({when})"


def _strictest(spec: Indicator, sources: tuple[str, ...], catalog: dict[str, Source]) -> str:
    order = ("livre", "derivado", "nao")
    found = [spec.saida, *(getattr(catalog.get(s), "saida", "livre") for s in sources)]
    if spec.conta.startswith(("emenda(", "variacao(")) and spec.saida == "livre":
        return "livre"  # o valor de hoje vem da fonte livre; a outra só estica a história
    return max(found, key=order.index)


def _expand(spec: Indicator, values: pd.Series, sources: tuple[str, ...]) -> list[Item]:
    """Uma taxa mensal gera o acumulado em 12 meses e o ritmo de 3 meses."""
    period = {"mensal": 12, "trimestral": 4}.get(spec.freq, 0)
    if spec.tipo == "taxa_mensal":
        base = spec.model_copy(update={"nucleo": False, "imp": max(spec.imp - 2, 1)})
        growth = 1 + values / 100
        year = 100 * (growth.rolling(12).apply(np.prod, raw=True) - 1)
        clean = deseasonalize(values, 12, log=False) if spec.saz == "fazer" else values
        adjusted = spec.saz == "fazer" and clean is not values
        quarter = 100 * ((1 + clean / 100).rolling(3).apply(np.prod, raw=True) ** 4 - 1)
        more = {"tipo": "taxa", "saz": "nao_precisa"}
        long = {**more, "id": f"{spec.id}_12m", "nome": f"{spec.nome}, em 12 meses", "un": "%"}
        fast = {
            **more,
            "id": f"{spec.id}_r3m",
            "nome": f"{spec.nome}, ritmo de 3 meses ao ano",
            "un": "% ao ano",
            "nucleo": spec.nucleo and spec.imp == 5,
        }
        found = [
            Item(base, values, sources),
            Item(spec.model_copy(update=long), year.dropna(), sources),
            Item(spec.model_copy(update=fast), quarter.dropna(), sources, adjusted=adjusted),
        ]
        return [item for item in found if not item.values.empty]
    if spec.saz == "fazer" and period:
        clean = deseasonalize(values, period, log=spec.tipo in TRENDING)
        return [Item(spec, clean, sources, adjusted=clean is not values)]
    return [Item(spec, values, sources)]


def transformed(item: Item) -> pd.Series:
    """Índice e preço em 100 x logaritmo; o resto como está."""
    if item.spec.tipo in TRENDING and (item.values > 0).all():
        return 100 * np.log(item.values)
    return item.values


def measure(item: Item, today: pd.Timestamp, seen: str | None = None) -> None:
    spec, series = item.spec, transformed(item)
    trending = spec.tipo in TRENDING and (item.values > 0).all()
    x = series.to_numpy("float64")[:, None]
    skip = None
    if spec.atividade:
        skip = ((series.index >= PANDEMIC[0]) & (series.index <= PANDEMIC[1]))[:, None]
    scales, least = SCALES[spec.freq], MIN_OBS[spec.freq]
    raw = scale_measures(x, scales, least, skip)
    found: dict[str, float] = {}
    for name in scales:
        if f"d_{name}" in raw:
            change = float(raw[f"d_{name}"][0])
            found[f"d{name}"] = 100 * (np.exp(change / 100) - 1) if trending else change
            found[f"m{name}"] = float(raw[f"m_{name}"][0])
    if trending:
        year = scales["12m"]
        if len(x) > year:
            level = scale_measures(x[year:] - x[:-year], {}, least)
            found["z"], found["pct"] = float(level["z"][0]), float(level["pct"][0])
    else:
        found["z"], found["pct"] = float(raw["z"][0]), float(raw["pct"][0])
    if np.isfinite(found.get("m3m", np.nan)) and np.isfinite(found.get("m12m", np.nan)):
        found["acel"] = found["m3m"] - found["m12m"]
    fresh = _fresh_count(item, seen, scales)
    if fresh:
        news = scale_measures(x, {"novo": fresh}, least, skip)
        found["bits"] = float(news.get("bits_novo", [np.nan])[0])
    if spec.freq == "diaria" and spec.tipo == "preco" and len(x) > 260:
        daily = np.diff(x[:, 0])
        vol = pd.Series(daily).rolling(63).std().to_numpy() * np.sqrt(252)
        found["vol"] = float(vol[-1])
        clean = vol[np.isfinite(vol)]
        found["volpct"] = float(100 * (clean <= clean[-1]).mean())
    if spec.ciclico and spec.freq in ("mensal", "trimestral"):
        item.turn = last_turn(series, *((5, 6) if spec.freq == "mensal" else (2, 2)))
        if spec.freq == "mensal":
            found["ciclo"] = hamilton_cycle(x[:, 0])
    item.measures = {k: v for k, v in found.items() if np.isfinite(v)}
    marks = [scale_code(found.get(f"m{s}", np.nan)) for s in ("3m", "12m", "5a")]
    item.code = "".join(marks)
    item.late_days = _late(item, today)
    item.grade = _grade(item)


def ref_text(day: pd.Timestamp, frequency: str) -> str:
    """Período como aparece no pacote. Em ordem de texto, também está em ordem de tempo."""
    if frequency == "mensal":
        return f"{day:%Y-%m}"
    if frequency == "trimestral":
        return f"{day.year}-T{day.quarter}"
    return f"{day:%Y-%m-%d}"


def _fresh_count(item: Item, seen: str | None, scales: dict) -> int:
    """Observações novas desde o último pacote. Indicador que não estava lá conta um mês."""
    if seen is None:
        return scales.get("1m", 1)
    count, index = 0, item.values.index
    while count < len(index) - 1 and ref_text(index[-1 - count], item.spec.freq) > seen:
        count += 1
    return count


def _late(item: Item, today: pd.Timestamp) -> int:
    """Dias além do esperado para a próxima divulgação."""
    spec = item.spec
    expected = item.ref + pd.Timedelta(days=PERIOD_DAYS[spec.freq] + spec.atraso + 7)
    return max(0, (today - expected).days)


def _grade(item: Item) -> str:
    grade = _own_grade(item)
    return GRADES[min(GRADES.index(grade) + 1, 3)] if item.conflict else grade


def _own_grade(item: Item) -> str:
    spec = item.spec
    days = PERIOD_DAYS[spec.freq]
    if item.late_days > max(2 * days, 10):
        return "D"
    years = (item.values.index[-1] - item.values.index[0]).days / 365.25
    if not spec.conferido or item.adjusted or years < 5:
        return "C"
    return "A" if spec.historico in ("mercado", "pesquisa") else "B"


def _find_twins(items: dict[str, Item]) -> None:
    """Indicador do mesmo bloco que anda quase igual a outro mais importante."""
    blocks: dict[str, list[Item]] = {}
    for item in items.values():
        blocks.setdefault(item.spec.bloco, []).append(item)
    for group in blocks.values():
        changes = {
            i.spec.id: transformed(i).resample("ME").last().diff().tail(120).dropna() for i in group
        }
        ranked = sorted(group, key=lambda i: (not i.spec.nucleo, -i.spec.imp, i.spec.id))
        for n, item in enumerate(ranked):
            for better in ranked[:n]:
                if better.twin:
                    continue
                a, b = changes[item.spec.id].align(changes[better.spec.id], join="inner")
                if len(a) >= 36 and a.std() > 0 and b.std() > 0 and a.corr(b) > 0.9:
                    item.twin = better.spec.id
                    break

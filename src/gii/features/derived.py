"""Contas do catálogo de indicadores: 'curva("ipca", 5)', 'br_juro_pre_5a - br_selic'."""

import ast
import operator
import re
from collections.abc import Callable
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from gii.calc.curve_br import BONDS, implied_inflation
from gii.calc.funds import split_flows
from gii.core.clock import to_local
from gii.core.config import IndicatorCatalog
from gii.data.asof import asof_fund_flows, asof_many, ids_like

SERIES_NAME = re.compile(r"[a-z0-9_]+:[A-Za-z0-9_:.+-]+")
_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
MARKET_GAP = 7  # dias: um feriado num país não derruba a conta entre dois
FLOW_DAYS = 21
GDP = "bcb_sgs:4382"


class MissingData(ValueError):
    """Falta a série de origem. Vira lacuna, e não erro do programa."""


class Evaluator:
    """Calcula os indicadores do catálogo com o que se sabia em `known_at`."""

    def __init__(self, con, catalog: IndicatorCatalog, known_at: datetime) -> None:
        self.con, self.known_at = con, known_at
        self._catalog = {i.id: i for i in catalog.indicadores}
        self._done: dict[str, pd.Series] = {}
        self._used: dict[str, set[str]] = {}
        self._curves: dict[str, pd.DataFrame] = {}
        self._points: dict[str, list] = {}
        self._flows: pd.DataFrame | None = None
        names = {i.serie for i in catalog.indicadores if i.serie} | {
            GDP,
            "bcb_sgs:433",
            "bcb_sgs:1",
        }
        for item in catalog.indicadores:
            names.update(SERIES_NAME.findall(item.conta))
        self._raw = asof_many(con, sorted(names), known_at)
        self._stack: list[set[str]] = [set()]
        self._names: dict[str, set[str]] = {}
        self._asked: list[set[str]] = [set()]

    def indicator(self, name: str) -> pd.Series:
        """Série do indicador, com o fim do período como índice."""
        if name not in self._done:
            spec = self._catalog[name]
            self._stack.append(set())
            self._asked.append(set())
            try:
                found = self.raw(spec.serie) if spec.serie else self._account(spec.conta)
            finally:
                used, asked = self._stack.pop(), self._asked.pop()
            found = found[np.isfinite(found.astype("float64"))]
            if spec.freq == "diaria":  # a meta Selic também vem para sábado e domingo
                found = found[found.index.day_of_week < 5]
            if found.empty:
                raise MissingData(f"{name}: sem dados")
            self._done[name], self._used[name], self._names[name] = found, used, asked
        self._stack[-1].update(self._used[name])
        self._asked[-1].update(self._names[name])
        return self._done[name]

    def sources(self, name: str) -> set[str]:
        return self._used[name]

    def names(self, name: str) -> set[str]:
        """Séries atuais que o indicador usa, para saber quando um período ficou conhecido."""
        return self._names[name]

    def raw(self, series_id: str) -> pd.Series:
        self._stack[-1].add(series_id.partition(":")[0])
        if series_id not in self._raw:
            self._raw |= asof_many(self.con, [series_id], self.known_at)
        frame = self._raw.get(series_id)
        if frame is None or frame.empty:
            raise MissingData(f"sem dados de {series_id}")
        self._asked[-1].add(series_id)
        return pd.Series(frame["value"].to_numpy(), index=pd.DatetimeIndex(frame["valid_end"]))

    def load(self, names: list[str]) -> None:
        """Várias séries numa consulta só."""
        wanted = [n for n in names if n not in self._raw]
        if wanted:
            self._raw |= asof_many(self.con, wanted, self.known_at)

    # ------------------------------------------------------------------- expressão

    def _account(self, text: str) -> pd.Series:
        result = self._value(ast.parse(text, mode="eval").body)
        if not isinstance(result, pd.Series):
            raise ValueError(f"a conta não dá uma série: {text}")
        return result

    def _value(self, node: ast.AST):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return self.indicator(node.id)
        if isinstance(node, ast.BinOp):
            left, right = self._value(node.left), self._value(node.right)
            if isinstance(left, pd.Series) and isinstance(right, pd.Series):
                left, right = together(left, right)
            if isinstance(node.op, ast.Div):
                return left / right
            return _OPERATORS[type(node.op)](left, right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            function = FUNCTIONS.get(node.func.id)
            if function is not None:
                return function(self, *[self._value(a) for a in node.args])
        raise ValueError("conta não reconhecida no catálogo de indicadores")

    def series(self, item) -> pd.Series:
        return self.raw(item) if isinstance(item, str) else item

    # --------------------------------------------------------------- mercados do Brasil

    def curve(self, kind: str) -> pd.DataFrame:
        """Uma linha por dia, uma coluna por vencimento: taxa de compra."""
        if kind not in self._curves:
            self._stack[-1].add("tesouro_direto")
            ids = ids_like(
                self.con, f"tesouro_direto:{BONDS[kind]}:", ":taxa_compra", self.known_at
            )
            frames = asof_many(self.con, ids, self.known_at)
            columns = {
                pd.Timestamp(name.split(":")[2]): pd.Series(
                    f["value"].to_numpy(), index=pd.DatetimeIndex(f["valid_end"])
                )
                for name, f in frames.items()
            }
            if not columns:
                raise MissingData("sem dados do Tesouro Direto")
            self._curves[kind] = pd.DataFrame(columns).sort_index().sort_index(axis=1)
        self._stack[-1].add("tesouro_direto")
        return self._curves[kind]

    def curve_points(self, kind: str) -> tuple[pd.DatetimeIndex, list]:
        """(prazos em anos, taxas) de cada dia, em ordem de prazo. Título quase vencido não entra."""
        table = self.curve(kind)
        if kind not in self._points:
            maturities = table.columns.to_numpy("datetime64[D]").astype("int64")
            days = table.index.to_numpy("datetime64[D]").astype("int64")
            values, found = table.to_numpy(), []
            for day, row in zip(days, values, strict=True):
                ok = np.flatnonzero(np.isfinite(row))
                terms = (maturities[ok] - day) / 365.25
                first = int(np.searchsorted(terms, 0.1))
                found.append((terms[first:], row[ok[first:]]))
            self._points[kind] = found
        return table.index, self._points[kind]

    def flows(self) -> pd.DataFrame:
        self._stack[-1].update(("cvm_informe_diario", "cvm_cadastro"))
        if self._flows is None:
            since = to_local(self.known_at).date() - timedelta(days=800)
            self._flows = split_flows(asof_fund_flows(self.con, since, self.known_at))[0]
        if self._flows.empty:
            raise MissingData("sem captação de fundos classificada")
        return self._flows


def together(left: pd.Series, right: pd.Series) -> tuple[pd.Series, pd.Series]:
    """As duas séries nas mesmas datas. Repete o último valor por poucos dias, e só isso."""
    left, right = left[~left.index.duplicated()], right[~right.index.duplicated()]
    dates = left.index.union(right.index)
    both = pd.DataFrame({"a": left.reindex(dates), "b": right.reindex(dates)})
    filled = both.ffill(limit=MARKET_GAP).dropna()
    return filled["a"], filled["b"]


# ------------------------------------------------------------------------- funções


def _curve(ev: Evaluator, kind: str, years: float) -> pd.Series:
    """Taxa no prazo fixo, por reta entre os vencimentos vizinhos. Fora deles, sem valor."""
    index, points = ev.curve_points(kind)
    out = np.full(len(points), np.nan)
    for n, (terms, rates) in enumerate(points):
        if not len(terms):
            continue
        if len(terms) >= 2 and terms[0] <= years <= terms[-1]:
            out[n] = np.interp(years, terms, rates)
        else:
            near = np.abs(terms - years)
            if near.min() <= 0.25 * years:
                out[n] = rates[near.argmin()]  # vencimento vizinho
    return pd.Series(out, index=index).dropna()


def _implied(ev: Evaluator, years: float) -> pd.Series:
    nominal, real = together(_curve(ev, "prefixado", years), _curve(ev, "ipca", years))
    return implied_inflation(nominal, real)


def _focus_year(ev: Evaluator, indicator: str, ahead: int) -> pd.Series:
    """Mediana para o ano da pesquisa mais `ahead`."""
    parts, names = [], []
    for name in ids_like(ev.con, f"bcb_focus:{indicator}:", ":mediana", ev.known_at):
        if re.fullmatch(r"\d{4}", name.split(":")[2]) and name.count(":") == 3:
            names.append(name)
    ev.load(names)
    for name in names:
        year = name.split(":")[2]
        values = ev.raw(name)
        parts.append(values[values.index.year == int(year) - ahead])
    if not parts:
        raise MissingData(f"sem expectativas de {indicator}")
    return pd.concat(parts).sort_index()


def _focus_12m(ev: Evaluator, indicator: str) -> pd.Series:
    """Doze meses à frente: média do ano corrente e do seguinte, pelo tempo que falta de cada um."""
    now, following = together(_focus_year(ev, indicator, 0), _focus_year(ev, indicator, 1))
    left = 1 - now.index.day_of_year / 366
    return now * left + following * (1 - left)


def _mean(ev: Evaluator, *items) -> pd.Series:
    table = pd.concat([ev.series(i) for i in items], axis=1)
    if len(table) and table.index.to_series().diff().median() < pd.Timedelta(days=20):
        table = table.ffill(limit=MARKET_GAP)
    enough = table.notna().sum(axis=1) >= (len(items) + 1) // 2
    return table.mean(axis=1)[enough]


def _price_index(ev: Evaluator, *items) -> pd.Series:
    """Média geométrica das variações de vários preços, com pesos iguais. Começa em 100."""
    table = pd.concat([ev.series(i) for i in items], axis=1)
    change = np.log(table).diff().mean(axis=1, skipna=True)
    enough = table.notna().sum(axis=1) >= (len(items) + 1) // 2
    return 100 * np.exp(change[enough].fillna(0.0).cumsum())


def _sum12(ev: Evaluator, item) -> pd.Series:
    return ev.series(item).rolling(12).sum().dropna()


def _real(ev: Evaluator, item) -> pd.Series:
    """Corrigido pela inflação até o último mês conhecido. Índice com o primeiro mês igual a 100."""
    values = ev.series(item)
    prices = (1 + ev.raw("bcb_sgs:433") / 100).cumprod()
    level, deflator = values.align(prices, join="inner")
    real = level / deflator
    return 100 * real / real.iloc[0]


def _share_of_gdp(ev: Evaluator, item) -> pd.Series:
    total, gdp = _sum12(ev, item).align(ev.raw(GDP), join="inner")
    return 100 * total / gdp


def _share_of_gdp_usd(ev: Evaluator, item) -> pd.Series:
    dollar = ev.raw("bcb_sgs:1").resample("ME").mean()
    reais, rate = ev.series(item).align(dollar, join="inner")
    total, gdp = (reais * rate).rolling(12).sum().dropna().align(ev.raw(GDP), join="inner")
    return 100 * total / gdp


def _splice(ev: Evaluator, new, old) -> pd.Series:
    """A primeira vale. A segunda só entra antes do começo dela."""
    recent = _or_empty(ev, new)
    earlier = _or_empty(ev, old)
    if recent.empty and earlier.empty:
        raise MissingData(f"sem dados de {new}")
    return (
        earlier if recent.empty else pd.concat([earlier[earlier.index < recent.index[0]], recent])
    )


def _change(ev: Evaluator, *items) -> pd.Series:
    """Variação percentual de um mês para o outro. Emenda as variações, e não os índices."""
    parts = [100 * _or_empty(ev, item).pct_change(fill_method=None).dropna() for item in items]
    if all(p.empty for p in parts):
        raise MissingData(f"sem dados de {items[0]}")
    result = parts[0]
    for older in parts[1:]:
        result = pd.concat(
            [older if result.empty else older[older.index < result.index[0]], result]
        )
    return result


def _or_empty(ev: Evaluator, item) -> pd.Series:
    try:
        return ev.series(item)
    except MissingData:
        return pd.Series(dtype="float64", index=pd.DatetimeIndex([]))


def _positions(ev: Evaluator, code: str) -> pd.Series:
    net, total = ev.raw(f"cftc_cot:{code}:alavancados").align(
        ev.raw(f"cftc_cot:{code}:total"), join="inner"
    )
    return 100 * net / total


def _inflows(ev: Evaluator, fund_class: str) -> pd.Series:
    """Captação menos resgate em 21 dias úteis, sobre o patrimônio no começo deles."""
    data = ev.flows()
    mine = data[data["fund_class"] == fund_class]
    daily = mine.groupby("ref_date")[["net", "previous"]].sum(min_count=1).dropna()
    # Feriado e dia ainda incompleto trazem meia dúzia de fundos: a conta sobre eles não vale.
    daily = daily[daily["previous"] >= daily["previous"].median() / 2]
    if len(daily) <= FLOW_DAYS:
        raise MissingData(f"poucos dias de captação de {fund_class}")
    total = daily["net"].rolling(FLOW_DAYS).sum()
    share = 100 * total / daily["previous"].shift(FLOW_DAYS - 1)
    share.index = pd.DatetimeIndex(share.index)
    return share.dropna()


FUNCTIONS: dict[str, Callable] = {
    "curva": _curve,
    "implicita": _implied,
    "focus_ano": _focus_year,
    "focus_12m": _focus_12m,
    "media": _mean,
    "indice": _price_index,
    "soma12": _sum12,
    "real": _real,
    "pct_pib": _share_of_gdp,
    "pct_pib_usd": _share_of_gdp_usd,
    "mil": lambda ev, item: ev.series(item) / 1000,
    "emenda": _splice,
    "variacao": _change,
    "cot": _positions,
    "captacao": _inflows,
}

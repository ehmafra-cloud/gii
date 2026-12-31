"""Do balanço entregue aos últimos 12 meses (seção 5.6). Nada vale antes do dia seguinte à entrega."""

import numpy as np
import pandas as pd

FLOWS = ("receita", "lucro_bruto", "lucro_operacional", "despesa_financeira", "lucro",
         "lucro_controladores", "caixa_operacional", "caixa_investimento", "jcp",
         "dividendos")  # fmt: skip
STOCKS = ("ativo", "ativo_circulante", "caixa", "aplicacoes", "passivo_circulante",
          "divida_curta", "divida_longa", "patrimonio", "minoritarios")  # fmt: skip
DOCUMENT = ["cnpj", "kind", "ref_date", "version", "known"]
ANNUAL = (330, 400)
QUARTER = (80, 100)


def prepare(statements: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por conta e período, com a data em que ficou conhecida."""
    data = statements.copy()
    for name in ("ref_date", "start_date", "end_date", "received"):
        data[name] = pd.to_datetime(data[name])
    data["known"] = data["received"] + pd.Timedelta(days=1)
    data["days"] = (data["end_date"] - data["start_date"]).dt.days
    return data


def _longest(data: pd.DataFrame) -> pd.DataFrame:
    """Entre o trimestre e o acumulado do ano, fica o acumulado."""
    return data.sort_values("days").drop_duplicates([*DOCUMENT, "field"], keep="last")


def twelve_months(statements: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por documento: fluxos de 12 meses, saldos e lucro do trimestre.

    12 meses = ano fechado + acumulado do ano corrente - acumulado do mesmo período do ano anterior.
    """
    data = prepare(statements)
    flows = data[data["field"].isin(FLOWS)]
    current = _longest(flows[flows["end_date"] == flows["ref_date"]])
    year_before = flows["ref_date"] - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0)
    prior = _longest(flows[flows["end_date"] == year_before])
    whole = current[current["days"].between(*ANNUAL)]
    annual = whole[whole["kind"] == "dfp"]
    part = current[(current["kind"] == "itr") & (current["days"] < ANNUAL[0])]
    joined = part.merge(
        prior[[*DOCUMENT, "field", "value", "days"]].rename(
            columns={"value": "before", "days": "before_days"}
        ),
        on=[*DOCUMENT, "field"],
        how="inner",
    )
    joined = joined[(joined["days"] - joined["before_days"]).abs() <= 5]
    # O ano fechado que termina na véspera do começo do acumulado, na versão conhecida no dia.
    joined["year_end"] = joined["start_date"] - pd.Timedelta(days=1)
    closed = annual[["cnpj", "field", "ref_date", "known", "value"]].rename(
        columns={"ref_date": "year_end", "known": "closed_known", "value": "closed"}
    )
    joined = joined.merge(closed, on=["cnpj", "field", "year_end"], how="inner")
    joined = joined[joined["closed_known"] <= joined["known"]]
    joined = joined.sort_values("closed_known").drop_duplicates([*DOCUMENT, "field"], keep="last")
    joined["value"] = joined["closed"] + joined["value"] - joined["before"]
    parts = [annual[[*DOCUMENT, "field", "value"]], joined[[*DOCUMENT, "field", "value"]]]
    balance = data[
        data["field"].isin(STOCKS)
        & (data["end_date"] == data["ref_date"])
        & data["kind"].isin(("dfp", "itr"))
    ]
    parts.append(balance[[*DOCUMENT, "field", "value"]])
    long = pd.concat(parts, ignore_index=True).drop_duplicates([*DOCUMENT, "field"], keep="last")
    wide = long.pivot(index=DOCUMENT, columns="field", values="value").reset_index()
    for name in (*FLOWS, *STOCKS):
        if name not in wide:
            wide[name] = np.nan
    wide = wide.merge(_quarter_profit(current, flows), on=DOCUMENT, how="left")
    wide.columns.name = None
    return wide.sort_values(["cnpj", "known", "ref_date", "version"]).reset_index(drop=True)


def _quarter_profit(current: pd.DataFrame, flows: pd.DataFrame) -> pd.DataFrame:
    """Lucro só do trimestre. No quarto, é o ano menos o acumulado até o terceiro."""
    mine = flows[(flows["field"] == "lucro") & (flows["end_date"] == flows["ref_date"])]
    three = mine[mine["days"].between(*QUARTER)].drop_duplicates(DOCUMENT, keep="last")
    three = three[[*DOCUMENT, "value"]].rename(columns={"value": "lucro_tri"})
    year = current[(current["field"] == "lucro") & (current["kind"] == "dfp")]
    nine = current[
        (current["field"] == "lucro")
        & (current["kind"] == "itr")
        & current["days"].between(260, 285)
    ]
    nine = nine[["cnpj", "ref_date", "known", "value"]].rename(
        columns={"known": "nine_known", "value": "nine", "ref_date": "third"}
    )
    year = year.assign(third=year["ref_date"] - pd.offsets.QuarterEnd(1))
    fourth = year.merge(nine, on=["cnpj", "third"], how="inner")
    fourth = fourth[fourth["nine_known"] <= fourth["known"]]
    fourth = fourth.sort_values("nine_known").drop_duplicates(DOCUMENT, keep="last")
    fourth["lucro_tri"] = fourth["value"] - fourth["nine"]
    return pd.concat([three, fourth[[*DOCUMENT, "lucro_tri"]]], ignore_index=True).drop_duplicates(
        DOCUMENT, keep="last"
    )


def add_history(table: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta a cada documento o que valia um ano antes e a surpresa do lucro do trimestre."""
    table = table.copy()
    compare = ("receita", "lucro", "ativo", "lucro_bruto", "caixa_operacional", "divida_longa",
               "ativo_circulante", "passivo_circulante", "patrimonio")  # fmt: skip
    newest = table.sort_values(["known", "version"])
    by_key: dict[tuple, list[int]] = {}
    for n, (cnpj, ref) in enumerate(zip(newest["cnpj"], newest["ref_date"], strict=True)):
        by_key.setdefault((cnpj, ref), []).append(n)
    known = newest["known"].to_numpy()
    values = {name: newest[name].to_numpy("float64") for name in (*compare, "lucro_tri")}

    def at(cnpj: str, ref: pd.Timestamp, when) -> int | None:
        rows = by_key.get((cnpj, ref), [])
        usable = [n for n in rows if known[n] <= when]
        return usable[-1] if usable else None

    out = {f"{name}_antes": np.full(len(table), np.nan) for name in compare}
    surprise = np.full(len(table), np.nan)
    rows = zip(table["cnpj"], table["ref_date"], table["known"].to_numpy(), strict=True)
    for n, (cnpj, ref, when) in enumerate(rows):
        before = at(cnpj, ref - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0), when)
        if before is not None:
            for name in compare:
                out[f"{name}_antes"][n] = values[name][before]
        surprise[n] = _surprise(cnpj, ref, when, at, values["lucro_tri"])
    return table.assign(**out, surpresa=surprise)


def _surprise(cnpj, ref, when, at, profit) -> float:
    """Mudança do lucro contra o mesmo trimestre do ano anterior, em desvios dos 8 últimos."""
    quarter = [ref + pd.offsets.QuarterEnd(0) - pd.offsets.QuarterEnd(n) for n in range(12)]
    quarter[0] = ref
    seen = [at(cnpj, q, when) for q in quarter]
    values = np.array([np.nan if n is None else profit[n] for n in seen])
    changes = values[:8] - values[4:12]
    if not np.isfinite(changes[0]) or np.isfinite(changes[1:]).sum() < 4:
        return np.nan
    size = np.nanstd(changes[1:])
    return float(np.clip(changes[0] / size, -6, 6)) if size > 0 else np.nan


class Balances:
    """O último documento conhecido de cada empresa numa data."""

    def __init__(self, table: pd.DataFrame) -> None:
        self.table = table.sort_values(["known", "ref_date", "version"]).reset_index(drop=True)
        self._known = self.table["known"].to_numpy()

    def at(self, day: pd.Timestamp, max_age: int = 400) -> pd.DataFrame:
        """Índice: CNPJ. Balanço com mais de `max_age` dias não vale."""
        seen = self.table[: int(np.searchsorted(self._known, np.datetime64(day), side="right"))]
        seen = seen[seen["ref_date"] >= day - pd.Timedelta(days=max_age)]
        # O período mais novo vale; dentro dele, a versão mais nova.
        order = seen.sort_values(["ref_date", "version", "known"])
        return order.drop_duplicates("cnpj", keep="last").set_index("cnpj")

"""Balanços da SEC no mesmo formato dos da CVM. Sem a data de entrega, supõe-se o prazo legal."""

import numpy as np
import pandas as pd

from gii.companies.ttm import FLOWS, STOCKS

WAIT, WAIT_YEAR = 45, 90  # dias entre o fim do período e o balanço conhecido
PREFER = {"revenues": 0}  # duas contas para a receita: a primeira vale quando as duas existem


def sec_balances(facts: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(documentos com 12 meses e saldos, quantidade de ações). `cnpj` guarda o número da SEC."""
    data = facts.copy()
    data["cnpj"] = data["cik"].astype(str)
    for name in ("start_date", "end_date"):
        data[name] = pd.to_datetime(data[name])
    data["days"] = (data["end_date"] - data["start_date"]).dt.days
    data["end"] = data["end_date"] + pd.offsets.QuarterEnd(0)  # exercícios fora do mês cheio
    off = (data["end"] - data["end_date"]).dt.days > 45
    data.loc[off, "end"] = data.loc[off, "end"] - pd.offsets.QuarterEnd(1)
    data["rank"] = data["concept"].map(PREFER).fillna(1)
    data = data.sort_values("rank")
    shares = _shares(data[data["field"] == "acoes"])
    flows = data[data["field"].isin((*FLOWS, "investimento"))]
    wide = _twelve(flows)
    balance = data[data["field"].isin(STOCKS)].drop_duplicates(["cnpj", "end", "field"])
    wide = wide.join(
        balance.pivot(index=["cnpj", "end"], columns="field", values="value"), how="outer"
    )
    wide = wide.reset_index().rename(columns={"end": "ref_date"})
    for name in (*FLOWS, *STOCKS, "lucro_tri"):
        if name not in wide:
            wide[name] = np.nan
    fourth = wide["ref_date"].dt.month == 12
    wait = np.where(fourth, WAIT_YEAR, WAIT)
    wide["known"] = wide["ref_date"] + pd.to_timedelta(wait, unit="D")
    wide["kind"], wide["version"] = "sec", 1
    return wide.dropna(subset=["ativo"]), shares


def _twelve(flows: pd.DataFrame) -> pd.DataFrame:
    """Soma de quatro trimestres. O quarto é o ano menos os três primeiros."""
    quarter = flows[flows["days"].between(75, 105)].drop_duplicates(["cnpj", "end", "field"])
    year = flows[flows["days"].between(340, 380)].drop_duplicates(["cnpj", "end", "field"])
    table = quarter.pivot(index=["cnpj", "field"], columns="end", values="value")
    annual = year.pivot(index=["cnpj", "field"], columns="end", values="value")
    ends = pd.date_range(
        min(flows["end"].min(), pd.Timestamp.max), flows["end"].max(), freq="QE"
    ) if len(flows) else pd.DatetimeIndex([])  # fmt: skip
    table = table.reindex(columns=ends).reindex(table.index.union(annual.index))
    for end in annual.columns:
        parts = [end - pd.offsets.QuarterEnd(n) for n in (1, 2, 3)]
        if end not in table or any(p not in table for p in parts):
            continue
        missing = table[end].isna()
        fourth = annual[end].reindex(table.index) - table[parts].sum(axis=1, min_count=3)
        table.loc[missing, end] = fourth[missing]
    total = table.T.rolling(4).sum().T
    # Empresa que só informa o ano: vale o ano.
    for end in annual.columns:
        if end in total:
            total[end] = total[end].fillna(annual[end].reindex(total.index))
    long = total.stack().rename("value").reset_index()
    long.columns = ["cnpj", "field", "end", "value"]
    wide = long.pivot(index=["cnpj", "end"], columns="field", values="value")
    if "lucro" in table.index.get_level_values("field"):
        profit = table.xs("lucro", level="field").stack().rename("lucro_tri")
        profit.index.names = ["cnpj", "end"]
        wide = wide.join(profit)
    return wide


def _shares(data: pd.DataFrame) -> pd.DataFrame:
    table = data.drop_duplicates(["cnpj", "end"])[["cnpj", "end", "value"]]
    table = table.rename(columns={"end": "ref_date", "value": "common"})
    received = table["ref_date"] + pd.Timedelta(days=WAIT)
    return table.assign(version=1, preferred=0, treasury=0, received=received)

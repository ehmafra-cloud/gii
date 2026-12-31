"""Captação líquida dos fundos por classe (E10)."""

import pandas as pd


def split_flows(flows: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, float]]:
    """Tira os fundos de cotas, para não contar o mesmo dinheiro duas vezes.

    Devolve as classes somáveis e a cobertura: quanto do patrimônio do último dia foi classificado.
    """
    if flows.empty:
        return flows, {"classificado": 0.0, "cotas": 0.0, "sem_classe": 0.0}
    last = flows[flows["ref_date"] == flows["ref_date"].max()]
    total = last["net_worth"].sum()
    known = last[last["classified"]]
    funds = known.loc[~known["is_fund_of_funds"], "net_worth"].sum()
    shares = known.loc[known["is_fund_of_funds"], "net_worth"].sum()
    coverage = {
        "classificado": float(funds / total) if total else 0.0,
        "cotas": float(shares / total) if total else 0.0,
        "sem_classe": float((total - funds - shares) / total) if total else 0.0,
    }
    return flows[flows["classified"] & ~flows["is_fund_of_funds"]], coverage


def net_flow(flows: pd.DataFrame) -> pd.DataFrame:
    """Por dia e classe: (captação - resgate) / patrimônio do dia anterior."""
    data = flows.dropna(subset=["net", "previous"])
    data = data[data["previous"] > 0]
    table = data.groupby(["ref_date", "fund_class"], as_index=False)[["net", "previous"]].sum()
    table["share"] = table["net"] / table["previous"]
    return table


def last_days(table: pd.DataFrame, days: int) -> pd.DataFrame:
    """Soma dos últimos `days` dias com dado: dinheiro e percentual do patrimônio inicial."""
    dates = sorted(table["ref_date"].unique())[-days:]
    recent = table[table["ref_date"].isin(dates)].sort_values("ref_date")
    grouped = recent.groupby("fund_class")
    result = pd.DataFrame({"net": grouped["net"].sum(), "start": grouped["previous"].first()})
    result["share"] = result["net"] / result["start"]
    return result.sort_values("net", ascending=False).reset_index()

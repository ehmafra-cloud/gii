"""Bolsa inventada: papéis, fundos, ETFs, balanços e cadastro. Nenhum número é real."""

from datetime import date

import numpy as np
import pandas as pd

from gii.data.db import database_path, open_db, to_db
from gii.prices.cache import COLUMNS, cache_folder

ETFS = {"BOVA11": 1.0, "SMAL11": 1.2, "IVVB11": 0.4, "NASD11": 0.5, "GOLD11": 0.0, "HASH11": 0.6,
        "WRLD11": 0.4}  # fmt: skip


def raw_prices(
    last: date = date(2026, 12, 30),
    years: int = 4,
    stocks: int = 60,
    funds: int = 18,
    seed: int = 5,
) -> pd.DataFrame:
    """No formato do cache: uma linha por papel e dia."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(end=last, periods=252 * years)
    market = rng.normal(0.0003, 0.011, len(days))
    parts = []

    def add(ticker, kind, bdi, isin, beta, noise, volume, drift=0.0):
        move = beta * market + rng.normal(drift, noise, len(days))
        close = np.maximum(20 * np.exp(np.cumsum(move)), 1.5).round(2)
        opened = (close * np.exp(rng.normal(0, 0.004, len(days)))).round(2)
        table = pd.DataFrame({
            "date": days, "ticker": ticker, "isin": isin, "spec": kind, "bdi": bdi, "open": opened,
            "high": np.maximum(close, opened) * 1.01, "low": np.minimum(close, opened) * 0.99,
            "close": close, "bid": (close * 0.999).round(2), "ask": (close * 1.001).round(2),
            "trades": 900, "value": volume * np.exp(rng.normal(0, 0.2, len(days))), "rights": 100,
        })  # fmt: skip
        parts.append(table)

    for n in range(stocks):
        root = f"AB{chr(65 + n // 26)}{chr(65 + n % 26)}"
        add(f"{root}3", "ON  NM", "02", f"BR{root}ACNOR0", rng.uniform(0.5, 1.5),
            rng.uniform(0.01, 0.03), 5e6 * (1 + n % 7), rng.normal(0, 0.0004))  # fmt: skip
    for n in range(funds):
        add(f"FI{chr(65 + n)}X11", "CI", "12", f"BRFI{chr(65 + n)}XCTF00{n % 10}", 0.2, 0.006, 2e6)
    for ticker, beta in ETFS.items():
        add(ticker, "CI", "14", f"BR{ticker[:4]}CTF000", beta, 0.004, 3e7)
    return pd.concat(parts, ignore_index=True)[COLUMNS]


def save_cache(root, data: pd.DataFrame) -> None:
    folder = cache_folder(root)
    folder.mkdir(parents=True, exist_ok=True)
    for year, table in data.groupby(data["date"].dt.year):
        table.reset_index(drop=True).to_parquet(folder / f"b3_{year}.parquet", index=False)


def cnpj_of(ticker: str) -> str:
    return "".join(str(ord(c)) for c in ticker[:4]).ljust(14, "0")


def statements(
    tickers: list[str], first: int = 2021, last: date = date(2026, 9, 30), seed: int = 7
):
    """Balanços trimestrais e anuais coerentes entre si: o ano é a soma dos trimestres."""
    rng = np.random.default_rng(seed)
    rows, shares = [], []
    for ticker in tickers:
        cnpj, size, margin = cnpj_of(ticker), rng.uniform(1e8, 1e9), rng.uniform(0.02, 0.2)
        year_sum, before = {}, {}
        for end in pd.date_range(f"{first}-03-31", last, freq="QE"):
            size *= np.exp(rng.normal(0.01, 0.05))
            quarter = {
                "receita": size, "lucro_bruto": size * 0.4, "lucro_operacional": size * margin * 1.6,
                "lucro": size * (margin + rng.normal(0, 0.02)), "caixa_operacional": size * margin * 1.1,
                "dividendos": size * margin * 0.4, "despesa_financeira": -size * 0.03,
            }  # fmt: skip
            start = pd.Timestamp(end.year, 1, 1)
            year_sum = (
                quarter if end.month == 3 else {k: year_sum[k] + v for k, v in quarter.items()}
            )
            before[end] = year_sum
            annual = end.month == 12
            kind, wait = ("dfp", 80) if annual else ("itr", 42)
            document = (cnpj, kind, end, 1, end + pd.Timedelta(days=wait))
            for name, value in year_sum.items():
                rows.append((*document, name, start, end, value))
                old = before.get(end - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0))
                if old and not annual:
                    rows.append((*document, name, start - pd.DateOffset(years=1),
                                 end - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0), old[name]))  # fmt: skip
            if not annual and end.month > 3:
                rows.append((*document, "lucro", end - pd.offsets.QuarterEnd(1) + pd.Timedelta(days=1),
                             end, quarter["lucro"]))  # fmt: skip
            balance = {"ativo": size * 6, "ativo_circulante": size * 2, "caixa": size * 0.5,
                       "passivo_circulante": size, "divida_curta": size * 0.3, "divida_longa": size,
                       "patrimonio": size * 3}  # fmt: skip
            rows += [(*document, name, end, end, value) for name, value in balance.items()]
            shares.append((cnpj, end, 1, int(4e7), 0, 0, end + pd.Timedelta(days=wait)))
    columns = [
        "cnpj",
        "kind",
        "ref_date",
        "version",
        "received",
        "field",
        "start_date",
        "end_date",
        "value",
    ]
    share_columns = ["cnpj", "ref_date", "version", "common", "preferred", "treasury", "received"]
    return pd.DataFrame(rows, columns=columns), pd.DataFrame(shares, columns=share_columns)


def fill_companies(root, data: pd.DataFrame, when) -> None:
    """Balanços, cadastro e informe dos fundos, como se capturados em `when`."""
    tickers = sorted(t for t in data["ticker"].unique() if t.endswith("3"))
    funds = data[data["bdi"] == "12"].groupby("ticker")["isin"].first()
    accounts, shares = statements(tickers)
    sectors = ("Bancos", "Energia Elétrica", "Comércio", "Construção Civil")
    listed = pd.DataFrame({"cnpj": [cnpj_of(t) for t in tickers], "ticker": tickers,
                           "ref_date": pd.Timestamp(2026, 1, 1), "security": "Ações"})  # fmt: skip
    companies = pd.DataFrame({
        "cnpj": [cnpj_of(t) for t in tickers], "name": [f"EMPRESA {t}" for t in tickers],
        "trade_name": tickers,
        # O cadastro de verdade tem empresa sem setor: uma só já derrubou o bloco de preços.
        "sector": [sectors[n % 4] if n != 5 else None for n in range(len(tickers))],
        "status": "ATIVO", "issuer_status": "FASE OPERACIONAL",
    })  # fmt: skip
    months = pd.date_range("2023-01-01", "2026-11-01", freq="MS")
    informs = pd.DataFrame(
        [
            (f"{n:014d}", m, 1, f"FUNDO {t}", isin, "Logística", "Renda", m + pd.Timedelta(days=44),
             3e8, 3.2e8, 1.5e7, 20.0, 0.008, 9000)
            for n, (t, isin) in enumerate(funds.items(), start=1) for m in months
        ],
        columns=["cnpj", "ref_date", "version", "name", "isin", "segment", "mandate", "delivered",
                 "net_worth", "assets", "quotas", "book_quota", "dividend_yield", "holders"],
    )  # fmt: skip
    tables = {"statements": accounts.assign(scope="con"), "share_counts": shares, "listings": listed,
              "companies": companies, "fii_monthly": informs}  # fmt: skip
    with open_db(database_path(root)) as con:
        for name, table in tables.items():
            frame = table.assign(available_at=to_db(when), capture_id="x")
            con.register("rows_in", frame)
            names = ", ".join(frame.columns)
            con.execute(f"INSERT INTO {name} ({names}) SELECT {names} FROM rows_in")
            con.unregister("rows_in")

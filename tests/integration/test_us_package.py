"""O bloco dos EUA inteiro, do arquivo do Stooq ao pacote."""

import numpy as np
import pandas as pd
import pytest
from world import build

from gii.data.db import database_path, open_db, to_db
from gii.prices.cache import cache_folder

pytestmark = pytest.mark.integration


def test_us_stocks_reach_the_package(ready):
    rng = np.random.default_rng(0)
    days = pd.bdate_range("2025-06-02", "2026-12-29")
    names = [f"U{chr(65 + n // 26)}{chr(65 + n % 26)}" for n in range(50)]
    parts = []
    for name in names:
        close = 100 * np.exp(rng.normal(0.0003, 0.015, len(days)).cumsum())
        parts.append(pd.DataFrame({"date": days, "ticker": name, "open": close, "high": close * 1.01,
                                   "low": close * 0.99, "close": close, "value": 5e7}))  # fmt: skip
    pd.concat(parts).to_parquet(cache_folder(ready) / "eua.parquet", index=False)
    rows, tickers = [], []
    for cik, name in enumerate(names, start=1):
        tickers.append((cik, name, f"Company {name}"))
        for end in pd.date_range("2024-03-31", "2026-09-30", freq="QE"):
            start = end - pd.offsets.QuarterEnd(1) + pd.Timedelta(days=1)
            for field, value in (("lucro", 1e8), ("receita", 1e9), ("lucro_bruto", 4e8)):
                rows.append((cik, field, field, start, end, value * rng.uniform(0.5, 1.5)))
            for field, value in (("ativo", 5e9), ("patrimonio", 2e9), ("acoes", 1e8)):
                rows.append((cik, field, field, end, end, value))
    columns = ["cik", "field", "concept", "start_date", "end_date", "value"]
    facts = pd.DataFrame(rows, columns=columns)
    listed = pd.DataFrame(tickers, columns=["cik", "ticker", "name"])
    when = to_db(pd.Timestamp("2026-12-31 12:00", tz="UTC").to_pydatetime())
    with open_db(database_path(ready)) as con:
        for table, frame in (("us_statements", facts), ("us_tickers", listed)):
            con.register("rows_in", frame.assign(available_at=when, capture_id="x"))
            fields = ", ".join([*frame.columns, "available_at", "capture_id"])
            con.execute(f"INSERT INTO {table} ({fields}) SELECT {fields} FROM rows_in")
            con.unregister("rows_in")
    folder = build(ready)
    text = (folder / "modulos/acoes_eua.md").read_text("utf-8")
    assert (
        "50 ações com preço recente" in text and "|us_uaa|" in text and "e05 Valor composto" in text
    )
    data = pd.read_csv(folder / "dados/acoes_eua.csv")
    assert (
        len(data) == 50
        and data["lucro_preco"].notna().all()
        and data["empresa"][0].startswith("Company")
    )
    assert "Ações dos EUA em várias listas" in (folder / "04_oportunidades.md").read_text("utf-8")

"""Ações dos EUA: Stooq, BDR e SEC (G10)."""

import zipfile
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest
from stocks import raw_prices

from gii.companies.sec import sec_balances
from gii.prices.market import build_market
from gii.prices.stooq import bdr_candidates, load_us, read_stooq, refresh_us
from gii.sources.price_files import find_files

HEAD = "<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>"
LAST = pd.Timestamp("2026-12-15")


def us_file(folder, prices: dict[str, pd.Series], volume=1e6):
    path = folder / "d_us_txt.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data/daily/us/nasdaq etfs/spy.us.txt", HEAD)
        for ticker, series in prices.items():
            rows = [f"{ticker}.US,D,{d:%Y%m%d},000000,{v},{v * 1.01},{v * 0.99},{v},{volume},0"
                    for d, v in series.items()]  # fmt: skip
            name = f"data/daily/us/nyse stocks/1/{ticker.lower()}.us.txt"
            archive.writestr(name, "\r\n".join([HEAD, *rows]) + "\r\n")
    return path


@pytest.fixture
def world(root, tmp_path_factory):
    """Uma ação dos EUA com BDR (paridade 1/20) e outra sem."""
    rng = np.random.default_rng(0)
    days = pd.bdate_range("2024-06-03", "2026-12-30")
    stock = pd.Series(200 * np.exp(rng.normal(0.0004, 0.015, len(days)).cumsum()), days).round(4)
    other = pd.Series(50 * np.exp(rng.normal(0, 0.02, len(days)).cumsum()), days).round(4)
    dollar = pd.Series(5.5 * np.exp(rng.normal(0, 0.006, len(days)).cumsum()), days)
    folder = tmp_path_factory.mktemp("baixados")
    us_file(folder, {"AAPL": stock[:LAST], "ZZZZ": other[:LAST]})
    data = raw_prices(years=2, stocks=5, funds=0)
    bdr = data[data["ticker"] == "ABAA3"].copy()
    bdr["ticker"], bdr["isin"], bdr["spec"], bdr["bdi"] = "AAPL34", "BRAAPLBDR004", "DRN", "34"
    close = (stock * dollar / 20).reindex(pd.DatetimeIndex(bdr["date"])).to_numpy()
    for name in ("open", "high", "low", "close", "bid", "ask"):
        bdr[name] = close
    local = build_market(pd.concat([data, bdr]))
    assert refresh_us(root, find_files([folder]).us)
    return root, local, dollar, stock


def test_stooq_file_keeps_only_liquid_stocks(tmp_path):
    days = pd.bdate_range("2026-01-01", "2026-06-30")
    series = pd.Series(np.linspace(10, 20, len(days)).round(2), days)
    table = read_stooq(us_file(tmp_path, {"AAA": series}))
    assert table["ticker"].unique().tolist() == ["AAA"] and table["close"].iloc[-1] == 20
    assert table["value"].iloc[-1] == pytest.approx(2e7)
    with pytest.raises(ValueError, match="nenhuma"):
        read_stooq(us_file(tmp_path, {"AAA": series}, volume=100))


def test_bdr_codes_with_digits():
    tickers = {"META", "AMD", "AAPL", "MSFT", "MSFTX", "NVO"}
    assert bdr_candidates("M1TA", tickers) == ["META"] and "AMD" in bdr_candidates("A1MD", tickers)
    assert "NVO" in bdr_candidates("N1VO", tickers) and bdr_candidates("AAPL", tickers) == ["AAPL"]
    assert bdr_candidates("QQQQ", tickers) == []


def test_after_the_file_ends_the_bdr_gives_the_return(world):
    root, local, dollar, stock = world
    known = datetime(2026, 12, 31, 16, tzinfo=UTC)
    market, pairs = load_us(root, known, local, dollar)
    assert pairs == {"AAPL": "AAPL34"} and market.dates[-1] == pd.Timestamp("2026-12-30")
    found = market.adjusted[-1, market.column("AAPL")]
    assert found == pytest.approx(stock.iloc[-1], rel=0.01)
    assert np.isnan(market.adjusted[-1, market.column("ZZZZ")])  # sem BDR: sem preço recente
    early, _ = load_us(root, datetime(2026, 11, 1, tzinfo=UTC), local, dollar)
    assert early.dates[-1] <= pd.Timestamp("2026-10-31")
    assert load_us(root, datetime(2000, 1, 1, tzinfo=UTC), None, None) is None


def frames():
    """Trimestres 1 a 3 e o ano: o quarto só existe por diferença."""
    rows = []
    for year in (2024, 2025):
        for n, value in enumerate((10.0, 20.0, 30.0)):
            start = date(year, 3 * n + 1, 1)
            end = (pd.Timestamp(start) + pd.offsets.QuarterEnd(1)).date()
            rows.append((1, "lucro", "netincomeloss", start, end, value))
            rows.append((1, "ativo", "assets", end, end, 500.0))
        end = date(year, 12, 31)
        rows.append((1, "lucro", "netincomeloss", date(year, 1, 1), end, 100.0))
        rows.append((1, "ativo", "assets", end, end, 600.0))
        rows.append((1, "acoes", "acoes", end, end, 1e6))
    return pd.DataFrame(
        rows, columns=["cik", "field", "concept", "start_date", "end_date", "value"]
    )


def test_sec_twelve_months_and_the_missing_fourth_quarter():
    table, shares = sec_balances(frames())
    table = table.set_index("ref_date")
    assert table.loc["2024-12-31", "lucro"] == 100 and table.loc["2024-12-31", "lucro_tri"] == 40
    assert table.loc["2025-06-30", "lucro"] == 10 + 20 + 30 + 40
    assert table.loc["2025-03-31", "known"] == pd.Timestamp("2025-05-15")
    assert table.loc["2025-12-31", "known"] == pd.Timestamp("2026-03-31")
    assert shares["common"].tolist() == [1e6, 1e6] and (table["cnpj"] == "1").all()

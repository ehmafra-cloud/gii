"""Preços da B3: leitura, eventos, BDR, cache e ajuste (N33 a N36)."""

import math
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest
from market import b3_row as line
from market import save_b3
from stocks import raw_prices, save_cache

from gii.core.config import load_config
from gii.prices.assets import Assets, bond_index, property_index, splice
from gii.prices.b3 import read_b3_options, read_b3_year
from gii.prices.bdr import RATIOS, bdr_ratio
from gii.prices.cache import cache_folder, cached_years, clear, load_options, refresh
from gii.prices.events import split_factor
from gii.prices.market import build_market, ex_flags, kind_of, load_market
from gii.prices.stooq import same_company
from gii.sources.price_files import find_files

KNOWN = datetime(2026, 12, 31, 16, tzinfo=UTC)


# ------------------------------------------------------------------------------- N33


@pytest.mark.parametrize("block", [1, 2, 200_000])
def test_n33_widths_blocks_and_quote_factor(tmp_path, block):
    lines = [
        line(),
        line("ABCD3", factor=1000, close=500000),
        line("PETRA100", market="070"),
        line("AAPL34", spec="DRN", rights=110),
    ]
    data = read_b3_year(save_b3(tmp_path, 2026, lines), block)
    assert data["ticker"].tolist() == ["PETR4", "ABCD3", "AAPL34"]
    assert data["close"].tolist() == [30.5, 5.0, 30.5] and data["rights"].tolist() == [
        201,
        201,
        110,
    ]
    assert data["isin"][0] == "BRPETRACNPR6" and data["date"][0] == pd.Timestamp("2026-12-30")


@pytest.mark.parametrize("block", [1, 3, 200_000])
def test_n33_a_name_in_utf8_does_not_shift_the_next_lines(tmp_path, block):
    """O arquivo real de 2026 tem um nome com 'Â' em dois bytes no meio das opções."""
    odd = line("FR0T5L", market="012").replace("PETROBRAS   ", "FROTA OCEÂNI")
    path = save_b3(tmp_path, 2026, [line(), odd, line("VALE3"), line("ITUB4")])
    import zipfile

    with zipfile.ZipFile(path) as z:
        text = z.read("COTAHIST_A2026.TXT").decode("latin-1")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("COTAHIST_A2026.TXT", text.encode("utf-8"))
    assert read_b3_year(path, block)["ticker"].tolist() == ["PETR4", "VALE3", "ITUB4"]


def test_n33_cut_or_strange_file_is_refused(tmp_path):
    with pytest.raises(ValueError, match="incompleto"):
        read_b3_year(save_b3(tmp_path, 2026, [line()] * 5, trailer=False))
    path = tmp_path / "x.zip"
    import zipfile

    with zipfile.ZipFile(path, "w") as z:
        z.writestr("a.txt", "qualquer coisa\n" * 9)
    with pytest.raises(ValueError, match="cabeçalho"):
        read_b3_year(path)


def test_options_keep_strike_and_expiry(tmp_path):
    lines = [
        line("PETRA350", day="20261229", market="070", strike=3500, expiry="20270115"),
        line("PETRM300", market="080", strike=3000, expiry="20270115"),
        line("PETRA999", day="20260101", market="070", strike=9900, expiry="20260115"),
        line(),
    ]
    found = read_b3_options(save_b3(tmp_path, 2026, lines), "20261201")
    assert found["strike"].tolist() == [35.0, 30.0] and found["call"].tolist() == [True, False]
    assert found["expiry"][0] == pd.Timestamp("2027-01-15")


# ------------------------------------------------------------------------------- N34


def test_n34_splits_and_groupings_from_the_price_alone():
    rng = np.random.default_rng(0)
    for truth in (2, 3, 5, 10, 0.5, 0.1, 0.02):
        found = [
            split_factor(100, 100 * math.exp(rng.normal(0, 0.02) - math.log(truth)), 0, 0.02)[0]
            for _ in range(300)
        ]
        right = [f == pytest.approx(truth) for f in found]
        assert np.mean(right) > 0.98
        assert not any(math.isfinite(f) and not ok for f, ok in zip(found, right, strict=True))


def test_n34_other_events():
    nan, reason = split_factor(100, 91, 0, 0.02, None, "B")  # bonificação de 10%, sem confirmação
    assert math.isnan(nan) and reason == "ambiguo"
    assert split_factor(100, 91, 0, 0.02, 1.1003, "B") == (1.1, "confirmado")
    assert split_factor(100, 89, 0, 0.02, 1.125, "B") == (1.125, "confirmado")  # tamanho incomum
    assert split_factor(100, 96, 0, 0.02, 1.0, "D")[0] == 1.0
    assert split_factor(100, 96, 0, 0.02, None, "D") == (1.0, "provento_em_dinheiro")
    factor, reason = split_factor(100, 70, 0, 0.02, None, "DJ")  # dividendo extraordinário
    assert reason == "provento_grande" and factor == pytest.approx(100 / 70)
    assert split_factor(100, 99, 0, 0.02, None, "S") == (1.0, "subscricao")
    assert split_factor(100, 101, 0, 0.02, None, "JB") == (1.0, "sem_ajuste")  # marca antiga
    assert split_factor(1, 9.3, 0, 0.02, None, "G") == (0.1, "provavel")
    assert split_factor(100, 101, 0, 0.02) == (1.0, "sem_ajuste")
    assert split_factor(100, 80, 0, 0.02)[1] == "ambiguo"


def test_kinds_and_marks():
    assert kind_of("02", "PN  EJ  N2") == "acao" and kind_of("12", "CI") == "fii"
    assert kind_of("36", "DRE ED") == "bdr_etf" and kind_of("02", "DRN") == "bdr"
    assert (
        kind_of("10", "DIR") == "" and ex_flags("ON  EDJ NM") == "DJ" and ex_flags("ON  NM") == ""
    )


def test_troubled_companies_and_2019_etfs_stay_in_the_history():
    """Sem estes códigos, a queda da OGX e da Azul sumiria, e a bolsa teria um buraco em 2019."""
    assert all(kind_of(code, "ON  NM") == "acao" for code in ("05", "06", "07", "08", "58"))
    assert kind_of("02", "CI") == "etf" and kind_of("14", "TPR NM") == ""


def with_event(factor: float, spec: str, rights: int = 101):
    """Um papel que muda de base na metade da história."""
    data = raw_prices(years=2, stocks=12, funds=0)
    mine = (data["ticker"] == "ABAA3") & (data["date"] >= "2026-01-05")
    for name in ("open", "high", "low", "close", "bid", "ask"):
        data.loc[mine, name] = data.loc[mine, name] / factor
    data.loc[mine, "rights"] = rights
    data.loc[data["date"].eq("2026-01-05") & mine, "spec"] = spec
    return data


def test_n34_adjusted_series_has_no_jump():
    plain = build_market(raw_prices(years=2, stocks=12, funds=0))
    split = build_market(with_event(4.0, "ON  EB  NM"))
    n = split.column("ABAA3")
    assert split.events["fator"].tolist() == [4.0]
    change = np.diff(np.log(split.adjusted[:, n]))
    assert np.abs(change).max() < 0.2
    assert change == pytest.approx(np.diff(np.log(plain.adjusted[:, n])), abs=0.005)
    assert split.adjusted[-1, n] == pytest.approx(split.close[-1, n])


def test_n34_no_return_crosses_a_break():
    broken = build_market(with_event(1.1, "ON  EB  NM"))
    n = broken.column("ABAA3")
    assert broken.events["motivo"].tolist() == ["ambiguo"] and broken.broken[-1, n] == 1
    series = broken.series("ABAA3")
    assert series.index[0] == pd.Timestamp("2026-01-05")


def test_new_ticker_with_the_same_isin_continues_the_history():
    data = raw_prices(years=2, stocks=12, funds=0)
    late = (data["ticker"] == "ABAA3") & (data["date"] >= "2026-03-02")
    data.loc[late, "ticker"] = "ZZZZ3"
    market = build_market(data)
    assert "ABAA3" not in market and len(market.series("ZZZZ3")) == 504


# ------------------------------------------------------------------------------- N35


def test_n35_bdr_ratio_is_right_or_silent():
    rng = np.random.default_rng(0)
    right = 0
    for _ in range(400):
        ratio, days = RATIOS[rng.integers(len(RATIOS))], int(rng.integers(40, 250))
        stock = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, days)))
        dollar = 5.5 * np.exp(np.cumsum(rng.normal(0, 0.008, days)))
        bdr = stock * dollar * float(ratio) * np.exp(rng.normal(0, 0.012, days) + 0.003)
        found = bdr_ratio(bdr, stock, dollar)
        assert found in (None, ratio)
        right += found == ratio
    assert right > 385
    assert bdr_ratio(np.ones(10), np.ones(10), np.ones(10)) is None


def test_same_company_survives_a_dividend_and_refuses_a_stranger():
    rng = np.random.default_rng(1)
    rate = pd.Series(5.5 * np.exp(np.cumsum(rng.normal(0, 0.008, 250))))
    stock = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 250))))
    paid = np.linspace(1.03, 1.0, 250)  # o arquivo dos EUA desconta os proventos do passado
    bdr = stock * rate / 15.3 * paid * np.exp(rng.normal(0, 0.008, 250))
    assert same_company(pd.DataFrame({"b": bdr, "s": stock, "d": rate}))
    other = pd.Series(50 * np.exp(np.cumsum(rng.normal(0, 0.02, 250))))
    assert not same_company(pd.DataFrame({"b": bdr, "s": other, "d": rate}))


# ------------------------------------------------------------------------------- N36


def test_n36_cache_rebuilt_gives_the_same_prices(root, tmp_path_factory):
    folder = tmp_path_factory.mktemp("baixados")
    days = pd.bdate_range("2026-09-01", "2026-12-30")
    lines = [line(day=f"{d:%Y%m%d}", close=3000 + n) for n, d in enumerate(days)]
    path = save_b3(folder, 2026, lines)
    files = find_files([folder])
    assert refresh(root, files).read == [2026] and refresh(root, files).read == []
    first = load_market(root, KNOWN, always=frozenset({"PETR4"}))
    assert clear(root) >= 1 and cached_years(root) == [] and path.exists()
    refresh(root, files)
    again = load_market(root, KNOWN, always=frozenset({"PETR4"}))
    assert first.adjusted.tobytes() == again.adjusted.tobytes() and load_options(root) is not None
    save_b3(folder, 2026, lines[:-1])
    assert refresh(root, find_files([folder])).read == [2026]  # arquivo trocado é relido


def test_bad_file_does_not_stop_the_others(root, tmp_path_factory):
    folder = tmp_path_factory.mktemp("baixados")
    save_b3(folder, 2026, [line()])
    save_b3(folder, 2025, [line(day="20251230")], trailer=False)
    report = refresh(root, find_files([folder]))
    assert report.read == [2026] and "incompleto" in report.problems[2025]


def test_the_trading_day_counts_only_after_the_close(root):
    save_cache(root, raw_prices(years=1, stocks=10, funds=0, last=date(2026, 12, 30)))
    noon = datetime(2026, 12, 30, 15, tzinfo=UTC)
    assert load_market(root, noon).dates[-1] == pd.Timestamp("2026-12-29")
    night = datetime(2026, 12, 30, 23, tzinfo=UTC)
    assert load_market(root, night).dates[-1] == pd.Timestamp("2026-12-30")
    assert load_market(root, datetime(2020, 1, 1, tzinfo=UTC)) is None
    assert cache_folder(root).name == "precos"


# --------------------------------------------------------------------- classes de ativo


def test_assets_use_the_preferred_ticker_and_stretch_the_past(root):
    market = build_market(raw_prices(years=2, stocks=12))
    days = pd.bdate_range("2015-01-01", "2026-12-30")
    factor = pd.Series(0.0005, index=days)
    assets = Assets(market, load_config(root).assets, factor)
    stock = assets.series("at_bolsa_br")
    assert stock.index[0].year == 2015 and stock.index[-1] == pd.Timestamp("2026-12-30")
    assert stock.iloc[-1] == pytest.approx(market.series("BOVA11").iloc[-1])
    assert np.abs(np.log(stock).diff()).max() < 0.1
    assert assets.series("at_europa") is None and assets.series("nada") is None
    assert property_index(market).iloc[-1] > 0


def test_splice_keeps_the_scale():
    old = pd.Series([1.0, 2.0, 4.0], index=pd.bdate_range("2026-01-05", periods=3))
    new = pd.Series([40.0, 44.0], index=pd.bdate_range("2026-01-07", periods=2))
    assert splice(new, old).tolist() == [10.0, 20.0, 40.0, 44.0]


def test_bond_index_carries_and_falls_when_the_rate_rises():
    days = pd.bdate_range("2024-01-01", "2025-12-31")
    flat = pd.Series(10.0, index=days)
    year = bond_index({"br_juro_pre_5a": flat}, "pre_5a")
    assert year[: pd.Timestamp("2024-12-31")].iloc[-1] == pytest.approx(110, abs=0.2)
    jump = flat.where(days < "2025-06-02", 11.0)
    after = bond_index({"br_juro_pre_5a": jump}, "pre_5a")
    change = after.pct_change()[pd.Timestamp("2025-06-02")]
    assert change == pytest.approx((1.10 / 1.11) ** 5 - 1, abs=0.002)
    assert bond_index({}, "selic") is None

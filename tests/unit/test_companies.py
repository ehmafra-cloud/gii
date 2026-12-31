"""Balanços, ligação com o papel, características e estratégias (N37 a N41)."""

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest
from fixtures import at
from stocks import cnpj_of, raw_prices, statements

from gii.companies.features import YEAR, Companies, Cross, _own_reports
from gii.companies.link import Links, Shares, market_value
from gii.companies.ttm import Balances, add_history, twelve_months
from gii.core.config import load_config
from gii.evidence.assess import assess, literature_only
from gii.evidence.grade import (
    LIKELIHOOD,
    local_score,
    overfit_probability,
    strategy_grade,
)
from gii.evidence.live import live_result, read_rules, register_rules, rule_code
from gii.evidence.stats import deflated_sharpe, newey_west_t, worst_fall
from gii.forecast.ledger import first_broken_line
from gii.prices.market import build_market
from gii.strategies.classes import RULES, Classes
from gii.strategies.stocks import Backtest, score

TICKERS = ["ABAA3", "ABAB3"]


# ------------------------------------------------------------------------------- N37


@pytest.fixture(scope="module")
def reports():
    return statements(TICKERS)


def test_n37_twelve_months_close(reports):
    """12 meses = soma dos quatro últimos trimestres, em qualquer trimestre do ano."""
    accounts, _ = reports
    table = twelve_months(accounts)
    mine = accounts[
        (accounts["field"] == "receita") & (accounts["end_date"] == accounts["ref_date"])
    ]
    mine = mine[mine["cnpj"] == cnpj_of("ABAA3")].set_index("ref_date")["value"]
    quarter = mine.copy()
    for end in mine.index:
        if end.month > 3:
            quarter[end] = mine[end] - mine[end - pd.offsets.QuarterEnd(1)]
    expected = quarter.sort_index().rolling(4).sum().dropna()
    found = table[table["cnpj"] == cnpj_of("ABAA3")].set_index("ref_date")["receita"].dropna()
    assert len(found) >= 15 and found.to_numpy() == pytest.approx(expected[found.index].to_numpy())


def test_n37_balance_counts_only_after_delivery(reports):
    table = Balances(twelve_months(reports[0]))
    delivered = pd.Timestamp("2026-09-30") + pd.Timedelta(days=42)
    refs = table.at(delivered)["ref_date"]
    assert (refs == pd.Timestamp("2026-06-30")).all()  # no próprio dia da entrega, ainda não
    assert (
        table.at(delivered + pd.Timedelta(days=1))["ref_date"] == pd.Timestamp("2026-09-30")
    ).all()
    assert table.at(pd.Timestamp("2029-01-01")).empty  # velho demais


def test_n37_restated_report_does_not_erase_the_old_one(reports):
    accounts = reports[0]
    last = accounts["ref_date"] == pd.Timestamp("2026-06-30")
    fixed = accounts[last].copy()
    fixed["version"], fixed["received"] = 2, pd.Timestamp("2026-10-01")
    fixed["value"] = fixed["value"] * 1.5
    table = Balances(twelve_months(pd.concat([accounts, fixed])))
    before, after = table.at(pd.Timestamp("2026-09-15")), table.at(pd.Timestamp("2026-10-05"))
    assert (before["version"] == 1).all() and (after["version"] == 2).all()
    assert (after["ativo"] / before["ativo"]).to_numpy() == pytest.approx(1.5)


def test_profit_surprise_uses_the_same_quarter_of_the_year_before(reports):
    table = add_history(twelve_months(reports[0]))
    late = table[table["ref_date"] >= "2025-06-30"]
    assert late["surpresa"].notna().all() and late["surpresa"].abs().max() <= 6
    row = table[(table["cnpj"] == cnpj_of("ABAA3")) & (table["ref_date"] == "2026-09-30")].iloc[0]
    year_ago = table[
        (table["cnpj"] == cnpj_of("ABAA3")) & (table["ref_date"] == "2025-09-30")
    ].iloc[0]
    assert row["receita_antes"] == year_ago["receita"]


# --------------------------------------------------------------------- ligação e ações


def test_links_and_the_four_letter_fallback():
    listings = pd.DataFrame(
        [("ABCD3", "1", date(2025, 1, 1)), ("ABCD3", "2", date(2026, 1, 1)), ("XYZW3", "3", date(2026, 1, 1)),
         ("XYZW5", "4", date(2026, 1, 1))], columns=["ticker", "cnpj", "ref_date"])  # fmt: skip
    links = Links(listings)
    assert links.cnpj("ABCD3") == "2" and links.cnpj("ABCD11") == "2"  # duas empresas no mesmo nome
    assert (
        links.cnpj("XYZW3") == "3" and links.cnpj("XYZW11") is None and links.cnpj("NADA3") is None
    )


def test_share_count_change_explains_the_price_jump():
    rows = [("1", "2025-12-31", 1, 498_745_930, 0, 0, "2026-03-11"),
            ("1", "2025-09-30", 1, 443_329_716, 0, 0, "2025-11-24"),
            ("1", "2026-03-31", 1, 498_745_930, 0, 0, "2026-05-13")]  # fmt: skip
    names = ["cnpj", "ref_date", "version", "common", "preferred", "treasury", "received"]
    shares = Shares(pd.DataFrame(rows, columns=names))
    # A empresa já informou a quantidade nova antes do dia do evento na bolsa.
    assert shares.change("1", pd.Timestamp("2026-01-02"), -0.118) == pytest.approx(1.125, abs=1e-3)
    assert shares.change("1", pd.Timestamp("2020-01-02"), 0.0) is None
    assert shares.at("1", pd.Timestamp("2026-03-11")) == (443_329_716.0, pd.Timestamp("2025-09-30"))


def test_market_value_finds_the_scale():
    """Vale e Ambev informam as ações em milhares; as outras, em unidades."""
    value = market_value(np.array([62.0, 20.0, 10.0]), np.array([4.27e6, 5.7e9, 1.0]),
                         np.array([2e11, 1.9e11, 1e9]))  # fmt: skip
    assert value[0] == pytest.approx(2.65e11, rel=0.01) and value[1] == pytest.approx(1.14e11)
    assert np.isnan(value[2])


# --------------------------------------------------------------------- características


@pytest.fixture(scope="module")
def cross():
    data = raw_prices(years=4)
    tickers = sorted(t for t in data["ticker"].unique() if t.endswith("3"))
    accounts, counts = statements(tickers)
    links = Links(pd.DataFrame({"ticker": tickers, "cnpj": [cnpj_of(t) for t in tickers],
                                "ref_date": date(2026, 1, 1)}))  # fmt: skip
    companies = Companies(links, Balances(add_history(twelve_months(accounts))), Shares(counts))
    market = build_market(data)
    return Cross(market, companies, market.series("BOVA11"))


def test_features_match_a_plain_count(cross):
    row = cross.month_ends[-1]
    table = cross.at(row)
    price = cross.market.series("ABAA3").to_numpy()
    here = len(price) - (len(cross.market.dates) - 1 - row) - 1
    assert table.loc["ABAA3", "momento_12m"] == pytest.approx(
        100 * np.log(price[here - 21] / price[here - 252]), abs=1e-3
    )
    top = price[here - 251 : here + 1].max()
    assert table.loc["ABAA3", "perto_maxima"] == pytest.approx(
        100 * np.log(price[here] / top), abs=1e-3
    )
    assert (
        table["lucro_preco"].notna().mean() > 0.9 and table["nota_f"].dropna().between(0, 9).all()
    )
    assert len(table) == 60


def test_features_do_not_see_the_future():
    data = raw_prices(years=3)
    cut = pd.Timestamp("2025-12-31")
    changed = data.copy()
    late = changed["date"] > cut
    for name in ("open", "high", "low", "close"):
        changed.loc[late, name] = changed.loc[late, name] * 1.7
    one, two = (Cross(build_market(d), Companies(), None) for d in (data, changed))
    row = int(one.market.dates.searchsorted(cut, side="right")) - 1
    assert one.at(row).equals(two.at(row))


def test_fast_score_is_the_same_as_the_plain_one(root, cross):
    test = Backtest(cross, load_config(root).costs)
    for row in test.rows[::9]:
        month = test.month(row)
        for signal in ({"momento_12m": 1}, {"lucro_preco": 1, "volatilidade": -1, "nada": 1}):
            assert month.score(signal) == pytest.approx(
                score(month.table, signal).to_numpy(), nan_ok=True
            )


def test_score_needs_half_of_the_measures():
    table = pd.DataFrame(
        {"a": [1.0, 2, 3, np.nan], "b": [3.0, 2, np.nan, np.nan]}, index=list("wxyz")
    )
    found = score(table, {"a": 1, "b": -1})
    assert found["x"] > found["w"] and np.isfinite(found["y"]) and np.isnan(found["z"])
    assert score(table, {"nada": 1}).isna().all()


# -------------------------------------------------------------------------- N38 e N41


def test_n38_company_that_left_the_market_counts_until_its_last_day(root):
    data = raw_prices(years=2, stocks=30)
    gone = (data["ticker"] == "ABAA3") & (data["date"] > "2026-06-10")
    data = data[~gone]
    drop = (data["ticker"] == "ABAA3") & (data["date"] >= "2026-06-08")
    for name in ("open", "high", "low", "close"):
        data.loc[drop, name] = data.loc[drop, name] * 0.6
    cross = Cross(build_market(data), Companies(), None)
    test = Backtest(cross, load_config(root).costs)
    start = int(cross.market.dates.searchsorted(pd.Timestamp("2026-05-29")))
    end = int(cross.market.dates.searchsorted(pd.Timestamp("2026-06-30")))
    loss = test.forward(start, end)[cross.market.column("ABAA3")]
    assert loss < -30


def test_n41_higher_cost_never_helps(root, cross):
    config = load_config(root)
    strategy = next(s for s in config.strategies.estrategias if s.id == "e01")
    cheap = Backtest(cross, config.costs).walk(strategy.sinal, strategy)
    costs = config.costs.model_copy(update={"spread_minimo_pct": 3.0})
    dear = Backtest(cross, costs).walk(strategy.sinal, strategy)
    assert (dear.top <= cheap.top).all() and dear.cost.mean() > cheap.cost.mean() > 0
    assert (cheap.universe == dear.universe).all() and 0 < cheap.turnover <= 1
    verdict = assess(2, cheap.top, cheap.excess, [], cheap.cost)
    assert verdict.double_cost < verdict.excess and verdict.local is None  # menos de 10 anos


# ------------------------------------------------------------------------------- N39


def test_n39_grades_follow_the_table():
    found = {
        level: "".join(strategy_grade(level, test, 15)[1] for test in (2, 1, 0, -1))
        for level in (3, 2, 1, 0)
    }
    assert found == {3: "ABCD", 2: "ABCX", 1: "BCDX", 0: "CDXX"}
    assert [strategy_grade(level)[1] for level in (3, 2, 1, 0)] == ["B", "C", "D", "D"]
    assert strategy_grade(2, 2, 9) == strategy_grade(2)  # menos de 10 anos: só literatura
    for years in (10, 15, 17, 20, 25, 40):
        for level in range(4):
            chances = [strategy_grade(level, test, years)[0] for test in (-1, 0, 1, 2)]
            assert chances == sorted(chances)
    for real, noise in LIKELIHOOD.values():
        assert sum(real) == pytest.approx(1) and sum(noise) == pytest.approx(1)
    better, same, worse = (strategy_grade(2, 1, 15, t, 5)[0] for t in (2, 0.4, -1))
    assert better > same > worse


def test_n39_local_score():
    cases = (
        (2.4, 0.95, 1, 3),
        (2.4, 0.5, 1, 3),
        (2.4, 0.95, 0.5, 3),
        (0.3, 0.5, 0.1, 3),
        (-1.2, 0, 1, 0),
    )
    assert [local_score(*c) for c in cases] == [2, 1, 1, 0, -1]


def test_n40_useless_strategies_rarely_pass():
    """36 ideias sem valor, com 6 formas cada: em média, menos de meia recebe a nota máxima."""
    rng = np.random.default_rng(0)
    passed = 0
    for _ in range(40):
        for _ in range(36):
            common = rng.normal(0, 2, 180)
            forms = [0.9 * common + 0.44 * rng.normal(0, 2, 180) for _ in range(6)]
            t = newey_west_t(forms[0])
            if t < 2:
                continue
            robust = np.mean([newey_west_t(f) > 1 for f in forms])
            quarters = sum(p.mean() > 0 for p in np.array_split(forms[0], 4))
            passed += local_score(t, deflated_sharpe(forms[0]), robust, quarters) == 2
    assert passed / 40 < 0.5


def test_statistics():
    rng = np.random.default_rng(0)
    noise = rng.normal(0, 1, 4000)
    assert newey_west_t(noise + 0.1) == pytest.approx(0.1 * np.sqrt(4000), rel=0.25)
    assert newey_west_t(noise[:5]) == 0.0
    assert worst_fall(np.array([10.0, -50, 20, 100])) == (pytest.approx(-50), 2)
    one = rng.normal(0.05, 1, 200)
    assert deflated_sharpe(one, 6) < deflated_sharpe(one, 1)
    assert (
        0.35
        < np.mean([overfit_probability(rng.normal(0, 0.01, (600, 12))) for _ in range(15)])
        < 0.65
    )
    assert literature_only(3).grade == "B"


# ----------------------------------------------------------------- entre classes e ao vivo


def classes(days=2600, seed=0):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(end="2026-12-30", periods=days)
    names = (
        "at_bolsa_br",
        "at_bolsa_eua",
        "at_ouro",
        "at_ipca_10a",
        "at_ipca_5a",
        "at_prefixado_5a",
    )
    daily = pd.DataFrame(
        {n: 100 * np.exp(rng.normal(3e-4, 0.01, days).cumsum()) for n in names}, index
    )
    cash = pd.Series(100 * np.exp(4e-4 * np.arange(days)), index)
    month = daily.resample("ME").last().index
    rates = {
        n: pd.Series(8 + rng.normal(0, 0.3, len(month)).cumsum(), month)
        for n in (
            "br_juro_real_10a",
            "br_juro_pre_5a",
            "br_selic",
            "br_inflacao_embutida_5a",
            "br_focus_ipca_longo",
        )
    }
    stress = pd.Series(rng.integers(0, 4, days), index)
    return daily, cash, rates, stress


def test_every_rule_runs_and_none_sees_the_future():
    daily, cash, rates, stress = classes()
    cut = pd.Timestamp("2024-12-31")
    whole = {name: rule(Classes(daily, cash, rates, stress)) for name, rule in RULES.items()}
    changed = daily.mul(np.where(daily.index <= cut, 1.0, 3.0), axis=0)
    other = Classes(
        changed, cash, {k: v.where(v.index <= cut, 99.0) for k, v in rates.items()}, stress
    )
    for name, rule in RULES.items():
        walk, again = whole[name], rule(other)
        old = walk.months <= pd.Period("2024-12")
        assert old.sum() >= 24 and walk.now, name
        assert walk.result[old] == pytest.approx(again.result[: old.sum()]), name


def test_excess_discounts_the_dose_of_risk():
    """Meio dentro, meio fora, sem nenhuma habilidade: o excesso tem de ser zero."""
    from gii.strategies.classes import ClassWalk

    rng = np.random.default_rng(0)
    base, cash = rng.normal(1, 4, 120), np.full(120, 0.8)
    half = 0.5 * base + 0.5 * cash
    walk = ClassWalk(pd.period_range("2015-01", periods=120, freq="M"), half, base, cash, "")
    assert walk.excess == pytest.approx(np.zeros(120), abs=1e-9)


def test_live_record_starts_at_the_rule_and_resets_when_it_changes(root):
    config = load_config(root).strategies.estrategias
    assert register_rules(root, config, at(2026, 6, 15), []) == sum(
        s.tipo != "texto" for s in config
    )
    rules = read_rules(root)
    assert register_rules(root, config, at(2026, 12, 15), rules) == 0
    first = next(s for s in config if s.id == "e01")
    months, excess = pd.period_range("2026-01", "2027-12", freq="M"), np.full(24, 0.5)
    excess[::2] = 1.0
    t, years = live_result(first, rules, months, excess)
    assert years == pytest.approx(18 / 12) and t > 2
    new = first.model_copy(update={"sinal": {"momento_6m": 1.0}})
    assert rule_code(new) != rule_code(first) and live_result(new, rules, months, excess) == (
        0.0,
        0.0,
    )
    path = root / "dados/estado/estrategias.jsonl"
    assert first_broken_line(path) is None
    lines = path.read_text("utf-8").splitlines()
    old = json.loads(lines[1])
    lines[1] = json.dumps({**old, "desde": "2001-01-01"}, ensure_ascii=False, sort_keys=True)
    path.write_text("\n".join(lines) + "\n", "utf-8")
    assert first_broken_line(path) == 2


def test_year_of_history_is_required(cross):
    assert len(cross.universe(YEAR - 1)) == 0 and len(cross.universe(YEAR + 5)) > 40


def test_fund_report_ignores_a_borrowed_isin_and_a_wrong_scale():
    """Aconteceu com TRXF11 (outro fundo informou o ISIN dele) e com PATL11 (cota na escala errada)."""
    rows = [
        ("1", "2026-09-01", 1, 96.0, 350_000),
        ("2", "2026-10-01", 1, 0.75, 40),
        ("1", "2026-10-01", 1, 95.0, 350_000),
        ("1", "2026-11-01", 1, 0.67, 350_000),
    ]
    table = pd.DataFrame(rows, columns=["cnpj", "ref_date", "version", "book_quota", "holders"])
    found = _own_reports(table, price=45.0)
    assert found["book_quota"].tolist() == [96.0, 95.0]

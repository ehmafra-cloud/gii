"""Arquivo da carteira, concentração, simulação e risco: testes obrigatórios da E6."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from helpers import clock_at, open_state
from hypothesis import given
from hypothesis import strategies as st

from gii.calc.exposure import effective_number, hhi, weights
from gii.calc.risk import correlations, measure
from gii.core.errors import GiiError
from gii.portfolio.loader import (
    EXAMPLE,
    PortfolioError,
    build_csv,
    list_versions,
    parse_number,
    parse_portfolio,
    read_version,
    save_version,
    to_rows,
    version_on,
)
from gii.portfolio.simulate import simulate

TODAY = date(2027, 1, 20)
HEADER = "ticker;quantidade;moeda;classe"


def problems(text: str | bytes) -> list[str]:
    content = text if isinstance(text, bytes) else text.encode()
    with pytest.raises(PortfolioError) as caught:
        parse_portfolio(content, TODAY)
    return caught.value.problems


def test_1_concentration_of_three_positions():
    shares = weights({"A": 50, "B": 30, "C": 20})
    assert hhi(shares) == pytest.approx(0.38)
    assert effective_number(shares) == pytest.approx(2.63, abs=0.005)


def test_3_brazilian_file_in_windows_1252():
    text = (
        "Ticker;Quantidade;Moeda;Classe;Setor;Custo médio;Valor atual;Data valor\r\n"
        "petr4;100;BRL;Ação;Petróleo;31,20;;\r\n"
        "CDB Banco X;1;brl;renda fixa;;;10.500,75;15/01/2027\r\n;;;;;;;\r\n"
    )
    stock, bond = parse_portfolio(text.encode("cp1252"), TODAY)
    assert (stock.ticker, stock.quantity, stock.average_cost) == ("PETR4", 100, 31.2)
    assert (stock.sector, stock.asset_class, stock.instrument_id) == (
        "Petróleo",
        "acao",
        "PETR4.SA",
    )
    assert (bond.value, bond.value_date, bond.instrument_id) == (10500.75, date(2027, 1, 15), None)


def test_3_swapped_columns_name_the_line_and_the_fix():
    found = problems(f"{HEADER}\nPETR4;100;BRL;acao\nVALE3;BRL;50;acao")
    assert len(found) == 2 and all("linha 3" in text for text in found)
    assert "use BRL ou USD" in found[0] and "coluna 'quantidade': 'BRL'" in found[1]


def test_4_value_and_date_go_together():
    header = f"{HEADER};valor_atual;data_valor"
    assert "sempre juntas" in problems(f"{header}\nCDB;1;BRL;renda_fixa;10500,00;")[0]
    assert "sempre juntas" in problems(f"{header}\nCDB;1;BRL;renda_fixa;;2027-01-15")[0]
    assert "futuro" in problems(f"{header}\nCDB;1;BRL;renda_fixa;1;2027-01-21")[0]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", "vazio"),
        (HEADER, "nenhuma posição"),
        ("ticker;quantidade;moeda\nA;1;BRL", "falta a coluna 'classe'"),
        ("tiker;quantidade;moeda;classe\nA;1;BRL;acao", "seria 'ticker'?"),
        (f"{HEADER}\nPETR4;1.234;BRL;acao", "escreva 1234 ou 1,234"),
        (f"{HEADER}\nPETR4;-5;BRL;acao", "maior que zero"),
        (f"{HEADER}\nPETR4;5;BRL;acoes", "use acao"),
        (f"{HEADER}\nPETR 4;5;BRL;acao", "código de bolsa"),
        ("ticker,quantidade,moeda,classe\nPETR4,1,5,BRL,acao", "aspas"),
    ],
)
def test_other_mistakes_are_explained(text, expected):
    assert expected in " ".join(problems(text))


def test_comma_file_with_dot_and_foreign_asset():
    text = "ticker,quantidade,moeda,classe\nSPY,1.5,USD,etf\nBRK.B,2,USD,acao\n"
    spy, brk = parse_portfolio(text.encode("utf-8-sig"), TODAY)
    assert (spy.quantity, spy.instrument_id, brk.instrument_id) == (1.5, "SPY.US", "BRK.B.US")
    assert parse_number("R$ 1.234.567,89") == 1234567.89
    assert parse_number("1,234,567.89") == 1234567.89
    assert parse_number("0.123") == 0.123


@given(st.floats(min_value=1e-6, max_value=1e9))
def test_table_writes_a_file_that_reads_back(quantity):
    row = {"ticker": "PETR4", "quantidade": quantity, "moeda": "BRL", "classe": "acao"}
    position = parse_portfolio(build_csv([row]), TODAY)[0]
    assert position.quantity == pytest.approx(quantity, abs=1e-9)
    assert parse_portfolio(build_csv(to_rows([position])), TODAY) == [position]


def test_example_file_is_valid():
    assert len(parse_portfolio(EXAMPLE, TODAY)) == 5


def test_6_the_date_picks_the_version(root):
    first, second = (f"{HEADER}\nPETR4;{n};BRL;acao".encode() for n in (100, 200))
    january = save_version(open_state(root, clock_at(2027, 1, 5)), first, date(2027, 1, 5), TODAY)
    bytes_before = january.file.read_bytes()
    save_version(open_state(root, clock_at(2027, 2, 5)), second, date(2027, 2, 1), TODAY)

    def quantity(day, **limits):
        version = version_on(root, day, **limits)
        return read_version(version)[0].quantity if version else None

    assert quantity(date(2027, 1, 4)) is None
    assert quantity(date(2027, 1, 31)) == 100
    assert quantity(date(2027, 2, 1)) == 200
    # O boletim só usa o que já tinha sido enviado no corte.
    assert quantity(date(2027, 2, 3), saved_until=clock_at(2027, 2, 3).now()) == 100
    assert january.file.read_bytes() == bytes_before and len(list_versions(root)) == 2


def test_bad_file_is_not_saved_and_changed_version_is_noticed(root):
    state = open_state(root, clock_at(2027, 1, 5))
    with pytest.raises(PortfolioError):
        save_version(state, b"nada", TODAY, TODAY)
    assert list_versions(root) == []
    saved = save_version(state, EXAMPLE, TODAY, TODAY)
    saved.file.write_bytes(EXAMPLE + b" ")
    with pytest.raises(GiiError, match="alterada"):
        list_versions(root)


def test_7_contribution_matches_the_hand_calculation(root):
    before = {str(p) for p in root.rglob("*")}
    values = {"A": 5000.0, "B": 3000.0, "C": 1000.0}
    result = simulate(values, 1000, {"C": 100})
    assert result.after == pytest.approx({"A": 0.5, "B": 0.3, "C": 0.2})
    assert result.hhi_after == pytest.approx(0.38)
    assert result.hhi_before == pytest.approx((25 + 9 + 1) / 81)
    assert values == {"A": 5000.0, "B": 3000.0, "C": 1000.0}
    assert {str(p) for p in root.rglob("*")} == before
    assert simulate(values, 1000, {"D": 50, "A": 50}).after["D"] == pytest.approx(0.05)


def test_contribution_must_add_up():
    for amount, split in ((1000, {"A": 90}), (0, {"A": 100}), (10, {"A": 150, "B": -50}), (1, {})):
        with pytest.raises(GiiError):
            simulate({"A": 1.0}, amount, split)


def series(prices, start="2026-01-01") -> pd.Series:
    index = pd.bdate_range(start, periods=len(prices))
    return pd.Series(np.asarray(prices, dtype="float64"), index=index)


def test_risk_measures_match_the_definition():
    returns = np.tile([0.01, -0.01], 50)
    prices = series(100 * np.exp(np.concatenate([[0], returns.cumsum()])))
    risk = measure(prices)
    assert risk.volatility == pytest.approx(returns.std(ddof=1) * np.sqrt(252))
    assert risk.change_year is None and risk.break_day is None
    fall = measure(series([100, 120, 90, 110]))
    assert fall.drawdown == pytest.approx(-0.25)
    assert fall.drawdown_day == date(2026, 1, 5)
    assert fall.volatility is None  # poucos pregões


def test_split_and_missing_months_restart_the_calculation():
    split = measure(series([100, 100, 50, 51]))
    assert split.break_day == date(2026, 1, 5) and split.drawdown == 0
    gap = pd.concat([series([100, 100]), series([70, 71], "2026-06-01")])
    assert measure(gap).break_day == date(2026, 6, 1)


def test_correlation_needs_sixty_sessions_in_common():
    noise = np.random.default_rng(7).normal(0, 0.01, 60)
    long = series(100 * np.exp(np.concatenate([[0], noise.cumsum()])))
    mirror = series(100 * np.exp(-np.concatenate([[0], noise.cumsum()])))
    found = correlations({"A": long, "B": mirror, "C": long.iloc[1:]}, 60)
    assert found["A", "B"] == pytest.approx(-1)
    assert found["A", "C"] is None  # 59 retornos
    flat = correlations({"A": long, "B": series([5.0] * 61)}, 60)
    assert flat["A", "B"] is None  # preço parado não tem correlação

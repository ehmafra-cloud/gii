"""Avaliação da carteira, preço consultado na hora e seção do boletim."""

import json
import logging
from datetime import date

import httpx
import pytest
import respx
from fixtures import at, read, save_sgs, save_tesouro
from helpers import clock_at, open_state
from market import BRAPI, b3_line, quote_page, save_b3
from test_bulletin import check, contents, publish_at

from gii.calc.exposure import values_by, weights
from gii.core.config import load_config, load_env
from gii.core.errors import GiiError
from gii.core.logs import start_logging
from gii.data.db import database_path, open_db
from gii.portfolio.loader import parse_portfolio, save_version
from gii.portfolio.valuation import value_portfolio
from gii.sources.price_files import find_files, load_history, price_folders
from gii.sources.quotes import fetch_quotes
from gii.sources.registry import find_source
from gii.sources.terms import SourceStatus, acknowledge, current_acks, source_status

pytestmark = pytest.mark.integration
HEADER = "ticker;quantidade;moeda;classe;valor_atual;data_valor"
NOW = at(2027, 1, 13, 12)
BONDS = [
    "Tesouro IPCA+;15/05/2035;11/01/2027;7,00;7,12;2000;1990;1990",
    "Tesouro IPCA+;15/08/2040;11/01/2027;7,30;7,42;1500;1490;1490",
    "Tesouro Renda+ Aposentadoria Extra 2040;15/12/2059;11/01/2027;7;7;500;490;490",
]


@pytest.fixture
def bank(root):
    save_sgs(root, at(2027, 1, 12), [("11/01/2027", "5.00")], code=1)
    save_tesouro(root, at(2027, 1, 12), BONDS)
    read(root)
    return root


def value(root, *lines, known_at=NOW, **prices):
    positions = parse_portfolio("\n".join([HEADER, *lines]).encode(), date(2027, 1, 13))
    with open_db(database_path(root)) as con:
        return value_portfolio(con, positions, known_at, **prices)


def test_2_half_in_each_currency(bank):
    result = value(bank, "SPY;10;USD;etf;1000;2027-01-12", "Conta;5000;BRL;caixa;;")
    assert weights(values_by(result, "moeda")) == pytest.approx({"BRL": 0.5, "USD": 0.5})
    assert (result.dollar, result.dollar_day) == (5.0, date(2027, 1, 11))


def test_5_unpriced_position_does_not_change_the_others(bank):
    lines = ["A;300;BRL;caixa;;", "B;100;BRL;caixa;;"]
    alone = weights(values_by(value(bank, *lines), "ativo"))
    result = value(bank, *lines, "PETR4;100;BRL;acao;;")
    assert weights(values_by(result, "ativo")) == alone == {"A": 0.75, "B": 0.25}
    assert [i.position.ticker for i in result.unpriced] == ["PETR4"]
    assert result.total == 400


def test_8_treasury_asks_for_the_full_date_when_in_doubt(bank):
    found = value(bank, "Tesouro IPCA+ 2035;2;BRL;tesouro;;").items[0]
    assert (found.value, found.day) == (3980, date(2027, 1, 11))
    save_tesouro(
        bank, at(2027, 1, 12, 1), [*BONDS, "Tesouro IPCA+;15/11/2035;11/01/2027;7;7;900;890;890"]
    )
    read(bank)
    doubt = value(bank, "Tesouro IPCA+ 2035;2;BRL;tesouro;;").items[0]
    assert doubt.value is None
    assert "15/05/2035, 15/11/2035" in doubt.origin and "data completa" in doubt.origin
    assert value(bank, "Tesouro IPCA+ 15/11/2035;2;BRL;tesouro;;").total == 1780


def test_treasury_names_that_do_not_match(bank):
    def origin(name):
        return value(bank, f"{name};1;BRL;tesouro;;").items[0].origin

    assert "data completa" in origin("Tesouro Renda+ Aposentadoria Extra 2040")
    assert "não encontrado" in origin("Tesouro Selic 2029")
    assert "vencimento" in origin("Tesouro Selic")
    named = "Tesouro Renda+ Aposentadoria Extra 2040 15/12/2059"
    assert value(bank, f"{named};1;BRL;tesouro;;").total == 490


def test_value_from_files_and_the_age_limit(bank, monkeypatch):
    folder = bank / "precos"
    monkeypatch.setenv("GII_PRICES_DIR", str(folder))
    lines = [b3_line("PETR4", date(2027, 1, 11), 30), b3_line("VALE3", date(2027, 1, 2), 60)]
    save_b3(folder, 2027, lines)
    files = find_files(price_folders(load_config(bank), load_env(bank)))
    history = load_history(files, {"PETR4.SA", "VALE3.SA"})
    result = value(bank, "PETR4;10;BRL;acao;;", "VALE3;10;BRL;acao;;", history=history)
    assert result.items[0].value == 300 and result.items[0].day == date(2027, 1, 11)
    assert result.items[1].value is None and "02/01/2027" in result.items[1].origin
    past = value(bank, "PETR4;10;BRL;acao;;", known_at=at(2027, 1, 10), history=history)
    assert past.items[0].value is None  # o preço do dia 11 ainda não existia


def test_nothing_is_known_before_the_first_capture(bank):
    early = value(
        bank,
        "SPY;1;USD;etf;100;2027-01-02",
        "CDB;1;BRL;renda_fixa;50;2027-01-12",
        known_at=at(2027, 1, 5),
    )
    assert "dólar" in early.items[0].origin and "12/01/2027" in early.items[1].origin
    assert early.total == 0 and weights(values_by(early, "ativo")) == {}


# ------------------------------------------------------------ preço na hora


def live(root, tickers):
    clock = clock_at(2027, 1, 13)
    source = find_source(load_config(root).sources, "brapi_lista")
    with httpx.Client() as client:
        return fetch_quotes(client, clock, source, set(tickers))


@respx.mock
def test_live_price_is_used_and_never_written(bank):
    start_logging(bank, "teste", clock_at(2027, 1, 13))
    pages = [quote_page({"PETR4": 98.7654, "VALE3": 1}, True), quote_page({"BOVA11": 123.4567})]
    route = respx.get(url__startswith=BRAPI).mock(
        side_effect=[httpx.Response(200, json=page) for page in pages]
    )
    quotes = live(bank, {"PETR4", "BOVA11", "NADA3"})
    assert quotes.prices == {"PETR4": 98.7654, "BOVA11": 123.4567}
    assert not any("PETR4" in str(call.request.url) for call in route.calls)
    result = value(bank, "PETR4;10;BRL;acao;;", quotes=quotes)
    assert result.total == pytest.approx(987.654)
    save_version(
        open_state(bank, clock_at(2027, 1, 13)),
        f"{HEADER}\nPETR4;10;BRL;acao;;".encode(),
        date(2027, 1, 13),
        date(2027, 1, 13),
    )
    logging.shutdown()
    for path in bank.rglob("*"):
        if path.is_file():
            content = path.read_bytes()
            assert b"98.7654" not in content and b"987.654" not in content, path
    assert "98.7654" not in repr(quotes)


@respx.mock
@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.Response(401, json={"message": "token"}), "erro 401"),
        (httpx.Response(503), "erro 503"),
        (httpx.Response(200, text="<html>"), "formato inesperado"),
        (httpx.Response(200, json={"outra": 1}), "formato inesperado"),
        (httpx.ConnectError("sem rede"), "não respondeu"),
    ],
)
def test_failure_is_explained(root, answer, expected):
    options = {"side_effect": answer} if isinstance(answer, Exception) else {"return_value": answer}
    respx.get(url__startswith=BRAPI).mock(**options)
    with pytest.raises(GiiError, match=expected):
        live(root, {"PETR4"})


def test_live_source_asks_one_question(root):
    clock = clock_at(2027, 1, 13)
    source = find_source(load_config(root).sources, "brapi_lista")

    def status():
        ack = current_acks(open_state(root, clock)).get(source.id)
        return source_status(source, ack, load_env(root))

    assert status() == SourceStatus.PENDING
    acknowledge(open_state(root, clock), source, {"automation": "unknown"})
    assert status() == SourceStatus.FORBIDDEN
    acknowledge(open_state(root, clock), source, {"automation": "yes"})
    assert status() == SourceStatus.RELEASED


@pytest.mark.parametrize("source_id", ["b3_cotahist", "stooq_us"])
def test_manual_source_has_no_acceptance(root, source_id):
    with pytest.raises(GiiError, match="não precisa de aceite"):
        source = find_source(load_config(root).sources, source_id)
        acknowledge(open_state(root, clock_at(2027, 1, 13)), source, {})


# ---------------------------------------------------------------- boletim


def send(root, moment, *lines, day=date(2027, 1, 4)):
    content = "\n".join([HEADER, *lines]).encode()
    save_version(open_state(root, clock_at(*moment)), content, day, date(2027, 1, 31))


def test_bulletin_shows_only_percentages(bank):
    check(bank, 2027, 1, 12)
    lines = ["Conta;7777;BRL;caixa;;", "PETR4;55;BRL;acao;;", "SPY;1;USD;etf;1555,40;2027-01-12"]
    send(bank, (2027, 1, 13), *lines)
    send(bank, (2027, 1, 18, 12), "Depois;1;BRL;caixa;;")  # enviada depois do corte
    assert publish_at(bank, 2027, 1, 18, 13) == ["2027-S02"]
    files = contents(bank, "2027-S02")
    text = files["boletim.md"].decode()
    section = text.partition("## Carteira")[2].partition("\n## ")[0]
    assert "2 de 3 posições" in section and "| BRL | 50,0% |" in section
    assert "| caixa | 50,0% |" in section and "(HHI): 0,50" in section
    whole = b"".join(files.values()).decode()
    for private in ("7777", "7.777", "1555", "1.555", "PETR4", "Depois"):
        assert private not in whole
    assert json.loads(files["manifesto.json"])["capturas"]


def test_bulletin_without_portfolio_or_turned_off(bank):
    check(bank, 2027, 1, 12)
    publish_at(bank, 2027, 1, 18, 13)
    assert "Carteira" not in contents(bank, "2027-S02")["boletim.md"].decode()
    send(bank, (2027, 1, 19), "Conta;1;BRL;caixa;;")
    path = bank / "configs/app.yaml"
    text = path.read_text("utf-8")
    path.write_text(text.replace("incluir_carteira: true", "incluir_carteira: false"), "utf-8")
    check(bank, 2027, 1, 19)
    publish_at(bank, 2027, 1, 25, 13)
    assert "Carteira" not in contents(bank, "2027-S03")["boletim.md"].decode()

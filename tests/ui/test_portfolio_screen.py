from datetime import date, timedelta

import httpx
import pytest
import respx
from fixtures import read, save_sgs
from helpers import accept, open_state
from market import BRAPI, b3_line, quote_page, save_b3, weekdays
from test_capture_screens import values
from test_explorer import metrics
from test_screens import open_screen

from gii.core.clock import Clock, to_local
from gii.portfolio.loader import list_versions, read_version, save_version

pytestmark = pytest.mark.ui
HEADER = "ticker;quantidade;moeda;classe"


@pytest.fixture
def today(root) -> date:
    now = Clock().now()
    day = to_local(now).date()
    save_sgs(root, now - timedelta(days=1), [(f"{day - timedelta(days=3):%d/%m/%Y}", "5.00")], 1)
    read(root)
    return day


def send(root, *lines) -> None:
    clock = Clock()
    day = to_local(clock.now()).date()
    save_version(open_state(root, clock), "\n".join([HEADER, *lines]).encode(), day, day)


def links(screen) -> list[str]:
    return [item.proto.url for item in screen.get("link_button")]


def test_empty_screen_offers_the_downloads(root, today):
    screen = open_screen("carteira")
    assert not screen.exception and not screen.error
    assert "Nenhuma carteira válida nesta data" in values(screen.markdown)
    direct = f"https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_A{today.year}.ZIP"
    assert direct in links(screen) and "https://stooq.com/db/h/" in links(screen)


@respx.mock(assert_all_called=False)
def test_values_come_from_live_price_then_files(root, today, respx_mock):
    days = weekdays(today, 80)
    lines = [b3_line("VALE3", day, 60 + i % 3) for i, day in enumerate(days)]
    for year in {day.year for day in days}:
        chosen = [x for x, day in zip(lines, days, strict=True) if day.year == year]
        save_b3(root / "usuario" / "Downloads", year, chosen)
    send(root, "PETR4;10;BRL;acao", "VALE3;10;BRL;acao", "Conta;1000;BRL;caixa", "XPTO3;1;BRL;acao")
    screen = open_screen("carteira")
    assert "Para ligar, leia" in values(screen.info)  # sem aceite, nenhuma consulta

    accept(root, Clock(), "brapi_lista")
    route = respx_mock.get(url__startswith=BRAPI).mock(
        return_value=httpx.Response(200, json=quote_page({"PETR4": 30.0}))
    )
    screen = open_screen("carteira")
    assert not screen.exception and not screen.error
    total = 300 + 10 * (60 + 79 % 3) + 1000
    assert metrics(screen)["Total com preço"] == f"R$ {total:,.2f}".translate(
        str.maketrans(",.", ".,")
    )
    assert "1 de 4 posições" in values(screen.warning)
    assert "https://finance.yahoo.com/quote/XPTO3.SA" in links(screen)
    screen.run()
    assert route.call_count == 1  # vale por 15 minutos
    screen.multiselect(key="onde").set_value(["Conta"]).run()
    assert not screen.exception
    assert "→" in values([m for m in screen.metric if "→" in str(m.value)])


@respx.mock
def test_failed_price_shows_on_screen_and_does_not_repeat(root, today, respx_mock):
    send(root, "PETR4;10;BRL;acao", "Conta;1000;BRL;caixa")
    accept(root, Clock(), "brapi_lista")
    route = respx_mock.get(url__startswith=BRAPI).mock(return_value=httpx.Response(401))
    screen = open_screen("carteira")
    assert not screen.exception
    assert "erro 401" in values(screen.warning)
    screen.run()
    assert route.call_count == 1
    assert metrics(screen)["Total com preço"] == "R$ 1.000,00"
    logs = "".join(p.read_text("utf-8") for p in (root / "logs").glob("*.jsonl"))
    assert "consulta de preços falhou" in logs


def test_table_saves_a_new_version(root, today):
    send(root, "Conta;1000;BRL;caixa")
    screen = open_screen("carteira")
    button = next(b for b in screen.button if b.label == "Gravar a tabela")
    button.click().run()
    assert not screen.exception
    assert "Carteira gravada: 1 posições" in values(screen.success)
    versions = list_versions(root)
    assert len(versions) == 2 and read_version(versions[1])[0].quantity == 1000


def test_sources_screen_separates_what_you_download(root):
    screen = open_screen("fontes")
    text = values(screen.markdown)
    assert "Você baixa à mão" in values(screen.header) and "Stooq, histórico dos EUA" in text
    assert "brapi.dev, último preço da B3" in text

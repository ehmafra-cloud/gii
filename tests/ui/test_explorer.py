from datetime import date, timedelta

import pytest
from fixtures import read, save_sgs
from test_capture_screens import values
from test_screens import open_screen

from gii.core.clock import Clock, to_local

pytestmark = pytest.mark.ui


def metrics(screen) -> dict:
    return {metric.label: metric.value for metric in screen.metric}


@pytest.fixture
def captured(root) -> date:
    """Duas capturas: ontem a meta era 14,75; hoje a fonte corrigiu para 15,00."""
    now = Clock().now()
    today = to_local(now).date()
    day = f"{today - timedelta(days=5):%d/%m/%Y}"
    save_sgs(root, now - timedelta(days=1), [(day, "14.75")], code=432)
    save_sgs(root, now - timedelta(seconds=5), [(day, "15.00")], code=432)
    read(root)
    return today


def test_empty_screen_offers_to_build_the_database(root):
    save_sgs(root, Clock().now() - timedelta(days=1), [("01/12/2026", "15")], code=432)
    screen = open_screen("explorador")
    assert "ainda não foi montado" in values(screen.markdown)
    screen.button[0].click().run(timeout=60)
    assert not screen.exception
    assert metrics(screen)["Valor na data"] == "15,00"


def test_changing_the_date_changes_the_value(root, captured):
    screen = open_screen("explorador")
    assert not screen.exception and not screen.error
    assert metrics(screen)["Valor na data"] == "15,00"
    assert "Números revisados" in values(screen.header)
    screen.date_input(key="sabia_em").set_value(captured - timedelta(days=1)).run()
    assert not screen.exception
    assert metrics(screen)["Valor na data"] == "14,75"
    assert "linha pontilhada" in values(screen.caption)


def test_before_the_first_capture_the_screen_explains(root, captured):
    screen = open_screen("explorador")
    screen.date_input(key="sabia_em").set_value(captured - timedelta(days=30)).run()
    assert not screen.exception
    assert "O GII ainda não capturava esta série" in values(screen.markdown)
    assert not screen.metric


def test_origin_shows_the_capture(root, captured):
    screen = open_screen("explorador")
    screen.toggle(key="ver_origem").set_value(True).run()
    assert not screen.exception
    assert "SHA-256" in values(screen.markdown)

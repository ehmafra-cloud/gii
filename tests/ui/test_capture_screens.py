import httpx
import pytest
import respx
from helpers import accept, clock_at, fake_connector, make_runner, open_state
from test_screens import open_screen

pytestmark = pytest.mark.ui


def values(items) -> str:
    return " ".join(str(item.value) for item in items)


def test_user_answers_the_terms_on_screen(root):
    screen = open_screen("fontes")
    assert all(radio.value is None for radio in screen.radio)  # nada vem marcado
    screen.button[0].click().run()
    assert "Responda a todas" in values(screen.warning)
    state = open_state(root, clock_at(2027, 1, 1))
    assert state.read("termos") == []

    for name, value in (("automation", "yes"), ("storage", "permanent"), ("ml_training", "no")):
        screen.radio(key=f"bcb_sgs_{name}").set_value(value)
    screen.button[0].click().run()
    assert not screen.exception
    assert "aceite gravado. Estado: Liberada" in values(screen.success)
    records = state.read("termos")
    assert [r["source_id"] for r in records] == ["bcb_sgs"]
    assert "Concluído" in values(open_screen("inicio").markdown)


def test_update_button_without_acceptance_explains_what_is_missing(root):
    screen = open_screen("saude")
    screen.button[0].click().run(timeout=60)
    assert not screen.exception
    assert "Nenhuma fonte liberada" in values(screen.info)


@respx.mock
def test_health_shows_capture_origin_and_failure(root):
    clock = clock_at(2026, 12, 30, 12)
    accept(root, clock, "bcb_sgs", "tesouro_direto")
    respx.get(url__regex=".*bcb_sgs.*").respond(json=[1])
    respx.get(url__regex=".*tesouro.*").mock(side_effect=httpx.ConnectError("sem rede"))
    connectors = dict.fromkeys(("bcb_sgs", "tesouro_direto"), fake_connector(("a", "day")))
    make_runner(root, clock, connectors).update()

    screen = open_screen("saude")
    assert not screen.exception
    text = values(screen.markdown)
    assert "Falha: 1 seguida(s)" in text and "sem rede" in values(screen.text)
    screen.toggle(key="ver_bcb_sgs").set_value(True).run()
    assert "SHA-256" in values(screen.markdown)
    assert "Banco Central do Brasil, SGS" in values(screen.caption)
    assert not open_screen("ajuda").exception

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from gii.ui import components

pytestmark = pytest.mark.ui
APP = Path(components.__file__).with_name("app.py")
KEY = "chave-falsa-0123456789"


def open_screen(view: str) -> AppTest:
    screen = AppTest.from_file(str(APP), default_timeout=30).run()
    return screen.switch_page(f"views/{view}.py").run()


PHASE_1 = ["inicio", "fontes", "saude", "explorador", "boletins", "carteira", "ajuda"]
PHASE_2 = ["juros", "fundos", "macro_eua", "posicionamento", "mudancas", "teses"]
VIEWS = [*PHASE_1, *PHASE_2, "sinais", "laboratorio"]


@pytest.mark.parametrize("view", VIEWS)
def test_screen_opens_with_explanation(root, view):
    screen = open_screen(view)
    assert not screen.exception and not screen.error
    assert "Como isto foi calculado" in [box.label for box in screen.expander]


def test_first_steps_are_all_pending(root):
    screen = open_screen("inicio")
    text = " ".join(item.value for item in screen.markdown)
    for step in ("termos", "backup", "chaves", "primeira atualização", "carteira"):
        assert step in text
    assert text.count("Pendente") == 4 and "Não é preciso por enquanto" in text


def test_button_writes_the_diagnostic(root):
    (root / ".env").write_text(f"BRAPI_TOKEN={KEY}\n", "utf-8")
    screen = open_screen("ajuda")
    screen.button[0].click().run()
    assert "logs/diagnostico_" in screen.success[0].value
    assert KEY not in next((root / "logs").glob("diagnostico_*.md")).read_text("utf-8")
    assert not any(KEY in block.value for block in screen.code)


def test_broken_configuration_shows_on_screen_and_in_the_log(root):
    path = root / "configs/app.yaml"
    path.write_text(path.read_text("utf-8").replace("fuso", "fusso"), "utf-8")
    screen = open_screen("inicio")
    screen.run()  # redesenhar não repete a linha no log
    assert "interface.fusso" in screen.error[0].value
    assert "Ver detalhes" in [box.label for box in screen.expander]
    lines = [
        line
        for log in (root / "logs").glob("*.jsonl")
        for line in log.read_text("utf-8").splitlines()
    ]
    assert len(lines) == 1 and "interface.fusso" in lines[0]
    # A tela de ajuda continua abrindo e mostra o erro.
    helped = open_screen("ajuda")
    assert not helped.error
    assert any("falha na tela Início" in box.label for box in helped.expander)


def test_unexpected_error_hides_the_key(root):
    (root / ".env").write_text(f"BRAPI_TOKEN={KEY}\n", "utf-8")

    def page():
        from gii.ui.components import run_view

        def broken():
            raise RuntimeError("valor chave-falsa-0123456789")

        run_view("Teste", broken)

    screen = AppTest.from_function(page, default_timeout=30).run()
    assert "Algo deu errado" in screen.error[0].value
    assert "***" in screen.code[0].value and KEY not in screen.code[0].value

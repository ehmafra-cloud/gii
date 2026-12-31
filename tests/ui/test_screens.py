"""As quatro telas, sem dados, com dados e com erro (N44)."""

import json
from pathlib import Path

import httpx
import pytest
import respx
from filelock import FileLock
from helpers import accept, attempts, clock_at, fake_connector, make_runner, open_state
from replies import answer, good_block
from streamlit.testing.v1 import AppTest

from gii.core.clock import Clock
from gii.core.logs import start_logging, stop_logging
from gii.package.publish import current_package
from gii.ui import components

pytestmark = pytest.mark.ui
APP = Path(components.__file__).with_name("app.py")
KEY = "chave-falsa-0123456789"
VIEWS = ["painel", "fontes", "respostas", "saude"]


def open_screen(view: str) -> AppTest:
    screen = AppTest.from_file(str(APP), default_timeout=60).run()
    return screen if view == "painel" else screen.switch_page(f"views/{view}.py").run()


def values(items) -> str:
    return " ".join(str(item.value) for item in items)


def button(screen: AppTest, label: str):
    return next(b for b in screen.button if b.label == label)


@pytest.mark.parametrize("view", VIEWS)
def test_screen_opens_without_data(root, view):
    screen = open_screen(view)
    assert not screen.exception and not screen.error
    assert "Backup não configurado" in values(screen.warning)


@pytest.mark.parametrize("view", VIEWS)
def test_screen_opens_with_data(built, view):
    ready = built
    accept(ready, clock_at(2027, 1, 1), "bcb_sgs")
    screen = open_screen(view)
    assert not screen.exception and not screen.error
    if view == "painel":
        assert "Último pacote:" in values(screen.markdown)
        assert "resposta da IA sobre o último pacote" in values(screen.markdown)
        assert "gii-analista" in values(screen.code)


@pytest.mark.parametrize("view", VIEWS)
def test_broken_configuration_shows_on_every_screen_and_in_the_log(root, view):
    path = root / "configs/app.yaml"
    path.write_text(path.read_text("utf-8").replace("fuso", "fusso"), "utf-8")
    screen = open_screen(view)
    screen.run()  # redesenhar não repete a linha no log
    assert "interface.fusso" in screen.error[0].value
    assert "Ver detalhes" in [box.label for box in screen.expander]
    logs = "".join(p.read_text("utf-8") for p in (root / "logs").glob("*.jsonl"))
    assert "interface.fusso" in logs


def test_unexpected_error_hides_the_key(root):
    (root / ".env").write_text(f"CONTATO_SEC={KEY}\n", "utf-8")

    def page():
        from gii.ui.components import run_view

        def broken():
            raise RuntimeError("valor chave-falsa-0123456789")

        run_view("Teste", broken)

    screen = AppTest.from_function(page, default_timeout=30).run()
    assert "Algo deu errado" in screen.error[0].value
    assert "***" in screen.code[0].value and KEY not in screen.code[0].value


def test_group_acceptance_needs_the_box_and_one_click(root):
    screen = open_screen("fontes")
    accept_all = button(screen, "Aceitar todas")
    assert accept_all.disabled and all(radio.value is None for radio in screen.radio)
    state = open_state(root, clock_at(2027, 1, 1))
    assert state.read("termos") == []
    screen.checkbox(key="li_grupo").check().run()
    button(screen, "Aceitar todas").click().run()
    assert not screen.exception and "fontes aceitas" in values(screen.success)
    records = {r["source_id"] for r in state.read("termos")}
    assert "bcb_sgs" in records and "nefin_factors" not in records and len(records) > 15


def test_individual_answer(root):
    screen = open_screen("fontes")
    confirm = next(b for b in screen.button if b.label == "Li os termos e confirmo")
    confirm.click().run()
    assert "Responda a todas" in values(screen.warning)
    for name, value in (("automation", "yes"), ("storage", "permanent"), ("ml_training", "no")):
        screen.radio(key=f"nefin_factors_{name}").set_value(value)
    next(b for b in screen.button if b.label == "Li os termos e confirmo").click().run()
    assert "aceite gravado. Estado: Liberada" in values(screen.success)
    state = open_state(root, clock_at(2027, 1, 1))
    assert [r["source_id"] for r in state.read("termos")] == ["nefin_factors"]


def test_the_button_without_acceptance_explains_what_is_missing(root):
    screen = open_screen("painel")
    button(screen, "Atualizar e gerar pacote").click().run(timeout=120)
    assert not screen.exception
    assert "Aceite os termos" in values(screen.warning)
    assert "esperam o seu aceite, num clique só" in values(screen.markdown)


def test_reply_is_checked_on_screen(built):
    folder = current_package(built)
    screen = open_screen("respostas")
    screen.text_area[0].set_value("nada aqui")
    button(screen, "Conferir e registrar").click().run()
    assert "não encontrei o bloco" in values(screen.error)

    wrong = good_block(folder)
    wrong["cenarios"]["br"]["recessao"] = 0.9
    screen = open_screen("respostas")
    screen.text_area[0].set_value(answer(wrong))
    button(screen, "Conferir e registrar").click().run()
    assert "recusada" in values(screen.error) and "Corrija só estes pontos" in values(screen.code)

    screen = open_screen("respostas")
    screen.text_area[0].set_value(answer(good_block(folder)))
    button(screen, "Conferir e registrar").click().run()
    assert "Resposta aceita" in values(screen.success)
    again = open_screen("respostas")
    assert "Nenhuma previsão venceu" in values(again.markdown) and again.dataframe
    assert "resposta da IA sobre o último" not in values(open_screen("painel").markdown)


def test_reply_saved_in_the_folder_is_found_when_the_panel_opens(built):
    ready, folder = built, current_package(built)
    (ready / "respostas").mkdir()
    text = answer(good_block(folder))
    (ready / "respostas" / f"{folder.name}.md").write_text(text, "utf-8")
    assert "Resposta aceita" in values(open_screen("painel").info)


@respx.mock
def test_health_shows_failures_and_errors(root):
    clock = clock_at(2026, 12, 30, 12)
    start_logging(root, "comando", Clock())
    accept(root, clock, "bcb_sgs", "tesouro_direto")
    respx.get(url__regex=".*bcb_sgs.*").respond(json=[1])
    respx.get(url__regex=".*tesouro.*").mock(side_effect=httpx.ConnectError("sem rede"))
    connectors = dict.fromkeys(("bcb_sgs", "tesouro_direto"), fake_connector(("a", "day")))
    make_runner(root, clock, connectors).update()
    stop_logging()
    screen = open_screen("saude")
    assert not screen.exception
    table = screen.dataframe[0].value
    assert table["Situação"].tolist() == ["Falhou 1 vez(es)", "Em dia"]
    assert "sem rede" in table["Última falha"].tolist()[0]
    assert any("captura: failed" in box.label for box in screen.expander)
    assert "sem rede" in str(attempts(root))


def test_backup_diagnostic_and_check_run_from_the_buttons(root, tmp_path_factory):
    folder = tmp_path_factory.mktemp("externo") / "copia"
    (root / ".env").write_text(f"GII_BACKUP_DIR={folder}\nCONTATO_SEC={KEY}\n", "utf-8")
    screen = open_screen("saude")
    assert "Nenhum backup foi feito" in values(screen.warning)
    button(screen, "Fazer backup agora").click().run(timeout=60)
    assert not screen.exception and "arquivo(s) novo(s)" in values(screen.success)
    assert (folder / "dados/estado/execucoes.jsonl").is_file()

    screen = open_screen("saude")
    button(screen, "Gerar diagnóstico").click().run(timeout=60)
    assert "logs/diagnostico_" in values(screen.success)
    assert KEY not in values(screen.code)
    button(screen, "Conferir tudo").click().run(timeout=60)
    assert "Conferência do GII" in values(screen.markdown)


def test_disk_limit_is_explained_on_screen(root):
    path = root / "configs/app.yaml"
    text = path.read_text("utf-8").replace("limite_disco_gb: 40", "limite_disco_gb: 0.000001")
    path.write_text(text, "utf-8")
    (root / "pacotes").mkdir()
    (root / "pacotes/x").write_bytes(b"0" * 2000)
    assert "a captura está parada" in values(open_screen("saude").warning)


def test_saved_reply_has_only_known_fields(built):
    ready, folder = built, current_package(built)
    (ready / "respostas").mkdir()
    text = answer(good_block(folder) | {"html": "<script>"})
    (ready / "respostas" / f"{folder.name}.md").write_text(text, "utf-8")
    open_screen("painel")
    saved = json.loads(next((ready / "dados/estado/respostas").glob("*.json")).read_text("utf-8"))
    assert "html" not in saved["resposta"]


def test_panel_follows_work_started_before_leaving_the_screen(root):
    """Clicar, sair e voltar mostra o andamento, sem oferecer um segundo clique."""
    state = open_state(root, Clock())
    lock = FileLock(str(root / "dados/estado/update.lock"))
    with lock:
        state.append("execucoes", {"event": "start", "kind": "update", "code_version": "x"})
        screen = open_screen("painel")
        assert not screen.exception
        assert "Atualização em andamento" in values(screen.markdown)
        assert button(screen, "Atualizar e gerar pacote").disabled
    screen = open_screen("painel")
    assert "Atualização em andamento" not in values(screen.markdown)
    assert not button(screen, "Atualizar e gerar pacote").disabled

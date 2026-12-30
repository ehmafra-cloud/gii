import pytest
from fixtures import at, read, save_sgs
from helpers import accept, clock_at, open_state
from test_capture_screens import values
from test_screens import open_screen

import gii.data.db
from gii.core.config import load_config
from gii.data.db import database_path
from gii.report.bulletin import publish_pending

pytestmark = pytest.mark.ui


@pytest.fixture
def published(root):
    accept(root, clock_at(2026, 1, 5), "bcb_sgs")
    for day, value in ((6, "15.00"), (13, "14.75")):
        save_sgs(root, at(2026, 1, day), [(f"{day:02d}/01/2026", value)], 432)
        open_state(root, clock_at(2026, 1, day)).append(
            "tentativas", {"source_id": "bcb_sgs", "resource": "x", "outcome": "new"}
        )
    read(root)
    publish_pending(open_state(root, clock_at(2026, 1, 19, 12)), load_config(root))
    return root


def test_reads_and_compares_without_the_database(published, monkeypatch):
    database_path(published).unlink()

    def forbidden(*_, **__):
        raise AssertionError("a tela consultou o banco")

    monkeypatch.setattr(gii.data.db.duckdb, "connect", forbidden)
    screen = open_screen("boletins")
    assert not screen.exception and not screen.error
    assert "Igual ao publicado" in values(screen.markdown)
    assert screen.selectbox(key="boletim").options == ["2026-S03", "2026-S02"]
    table = screen.dataframe[0].value.set_index("Indicador")
    assert table.loc["Meta Selic", "2026-S03"] == "14,75 (13/01/2026)"
    assert table.loc["Meta Selic", "2026-S02"] == "15,00 (06/01/2026)"
    assert not database_path(published).exists()


def test_changed_bulletin_is_accused_on_screen(published):
    path = published / "resultados/boletins/2026-S03/boletim.html"
    path.write_bytes(path.read_bytes() + b" ")
    screen = open_screen("boletins")
    assert "não conferem" in values(screen.error)


def test_empty_list_says_when_the_first_one_comes(root):
    assert "Nenhum boletim publicado" in values(open_screen("boletins").markdown)

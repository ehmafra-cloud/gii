import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest
import respx
from fixtures import at, read, save_sgs, save_tesouro
from helpers import URL, accept, clock_at, fake_connector, make_runner, open_state
from typer.testing import CliRunner

import gii.report.bulletin as bulletin
from gii.cli import app
from gii.core.config import load_config
from gii.core.errors import GiiError
from gii.data.backup import _files
from gii.data.db import database_path
from gii.report.health import lost_weeks
from gii.ui.theme import PALETTES

pytestmark = pytest.mark.integration
KEY = "chave-falsa-0123456789"


def check(root, *moment, outcome="new", run="r", message=None) -> None:
    open_state(root, clock_at(*moment), f"{run}{moment}").append(
        "tentativas",
        {"source_id": "bcb_sgs", "resource": "x", "outcome": outcome, "message": message},
    )


def publish_at(root, *moment) -> list[str]:
    return bulletin.publish_pending(open_state(root, clock_at(*moment)), load_config(root))


def folder(root, name) -> Path:
    return root / "resultados/boletins" / name


def contents(root, name) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder(root, name).iterdir()}


def indicators(root, name) -> dict[str, dict]:
    manifest = json.loads(contents(root, name)["manifesto.json"])
    return {item["key"]: item for item in manifest["indicadores"]}


@pytest.fixture
def two_weeks(root):
    """Semana 1 (04 a 10/01/2027) e semana 2. A Selic muda e um dólar antigo é corrigido."""
    accept(root, clock_at(2027, 1, 4), "bcb_sgs", "tesouro_direto")
    check(root, 2027, 1, 5)
    check(root, 2027, 1, 12)
    selic = ("01/01/2027", "31/12/2027")
    save_sgs(root, at(2027, 1, 5), [("05/01/2027", "15.00")], 432, window=selic)
    save_sgs(root, at(2027, 1, 12), [("12/01/2027", "14.75")], 432, window=selic)
    first = [("04/01/2027", "5.00"), ("05/01/2027", "5.10")]
    save_sgs(root, at(2027, 1, 5), first, code=1)
    save_sgs(root, at(2027, 1, 12), [first[0], ("05/01/2027", "5.20"), ("11/01/2027", "5.50")], 1)
    months = [(f"01/{m:02d}/2026", "0,50") for m in range(1, 13)]
    save_sgs(root, at(2027, 1, 12), months)
    save_tesouro(
        root,
        at(2027, 1, 12),
        [
            "Tesouro Prefixado;01/01/2029;11/01/2027;12,10;12,22;790;787;787",
            "Tesouro Prefixado;01/01/2030;11/01/2027;12,50;12,62;690;687;687",
            "Tesouro Prefixado com Juros Semestrais;01/01/2030;11/01/2027;9,9;9,9;9;9;9",
            "Tesouro IPCA+;15/05/2035;11/01/2027;7,00;7,12;2000;1990;1990",
            "Tesouro IPCA+;15/08/2040;11/01/2027;7,30;7,42;1500;1490;1490",
            "Tesouro IPCA+;15/01/2037;08/01/2027;1,00;1,12;1500;1490;1490",
        ],
    )
    read(root)
    return root


def test_values_and_changes(two_weeks):
    root = two_weeks
    assert publish_at(root, 2027, 1, 18, 12) == ["2027-S01", "2027-S02"]
    first, second = indicators(root, "2027-S01"), indicators(root, "2027-S02")
    assert (first["selic"]["text"], first["selic"]["change"]) == ("15,00", "sem comparação")
    assert second["selic"]["change"] == "-0,25 p.p. (era 15,00, 05/01/2027)"
    assert second["dolar"]["change"] == "+7,84% (era 5,10, 05/01/2027)"
    assert first["ipca"]["text"] == "sem dado"
    assert second["ipca_12m"]["text"] == "6,17" and second["ipca_12m"]["period"] == "12/2026"
    assert "01/01/2030" in second["prefixado"]["label"] and second["prefixado"]["text"] == "12,50"
    assert "15/05/2035" in second["ipca_bond"]["label"] and second["ipca_bond"]["text"] == "7,00"
    assert second["focus_ipca_0"]["label"] == "Focus, IPCA em 2027"


def test_revised_numbers_show_before_and_after(two_weeks):
    publish_at(two_weeks, 2027, 1, 18, 12)
    first = contents(two_weeks, "2027-S01")["boletim.md"].decode()
    assert "é a primeira semana com dados" in first
    second = contents(two_weeks, "2027-S02")["boletim.md"].decode()
    assert "| Dólar PTAX, venda | 05/01/2027 | 5,10 | 5,20 | R$ por US$ |" in second
    assert second.count("| 05/01/2027 |") == 1  # o que não mudou não aparece
    html = contents(two_weeks, "2027-S02")["boletim.html"].decode()
    assert '<td class="numero">5,10</td><td class="numero">5,20</td>' in html


def test_t15_only_data_up_to_the_cutoff_and_same_bytes(two_weeks):
    root = two_weeks
    publish_at(root, 2027, 1, 11, 12)
    before = contents(root, "2027-S01")
    # Um segundo depois do corte da semana 1, e ainda mais tarde, chegam dados novos.
    late = at(2027, 1, 11, 3)
    save_sgs(root, late, [("05/01/2027", "99.00")], 432, resource="tarde")
    check(root, 2027, 1, 11, 3, outcome="failed")
    read(root)
    name = bulletin.republish(open_state(root, clock_at(2027, 3, 1)), load_config(root), "2027-S01")
    assert name == "2027-S01-r2"
    after = contents(root, name)
    for file in bulletin.FILES:
        assert after[file] == before[file]
    assert contents(root, "2027-S01") == before
    assert b"99,00" not in after["boletim.html"]


def test_running_again_changes_nothing(two_weeks):
    root = two_weeks
    publish_at(root, 2027, 1, 18, 12)
    before = {p.name: contents(root, p.name) for p in folder(root, "").iterdir()}
    assert publish_at(root, 2027, 1, 18, 13) == [] and publish_at(root, 2027, 1, 20) == []
    assert {p.name: contents(root, p.name) for p in folder(root, "").iterdir()} == before
    assert publish_at(root, 2027, 1, 25, 3) == []  # semana 3 sem verificação


def test_computer_off_for_three_weeks(root):
    accept(root, clock_at(2027, 1, 4), "bcb_sgs")
    check(root, 2027, 1, 5)
    save_sgs(root, at(2027, 1, 5), [("05/01/2027", "15.00")], 432)
    read(root)
    check(root, 2027, 2, 2)  # volta na semana 5
    assert publish_at(root, 2027, 2, 2, 1) == ["2027-S01"]
    attempts = open_state(root, clock_at(2027, 2, 2)).read("tentativas")
    assert lost_weeks(attempts, at(2027, 2, 2)) == [(2027, 2), (2027, 3), (2027, 4)]
    assert publish_at(root, 2027, 2, 8, 12) == ["2027-S05"]
    text = contents(root, "2027-S05")["boletim.md"].decode()
    assert "Semanas perdidas, sem nenhuma verificação: 2027-S02, 2027-S03, 2027-S04." in text


def test_failed_check_does_not_make_a_bulletin(root):
    check(root, 2027, 1, 5, outcome="failed")
    read(root)
    assert publish_at(root, 2027, 1, 18) == []


def test_changed_or_broken_bulletin_is_noticed(two_weeks):
    root = two_weeks
    publish_at(root, 2027, 1, 18, 12)
    path = folder(root, "2027-S01") / "boletim.md"
    path.write_bytes(path.read_bytes().replace(b"15,00", b"10,00"))
    (folder(root, "2027-S02") / "manifesto.json").write_text("{", "utf-8")
    assert [(p.name, p.intact) for p in bulletin.list_published(root)] == [
        ("2027-S02", False),
        ("2027-S01", False),
    ]


def test_t12_page_is_safe_offline_and_has_no_key(two_weeks):
    root = two_weeks
    (root / ".env").write_text(f"BRAPI_TOKEN={KEY}\n", "utf-8")
    config = (root / "configs/fontes.yaml").read_text("utf-8")
    config = config.replace("nome: Banco Central, séries", f"nome: <script>{KEY}</script> séries")
    (root / "configs/fontes.yaml").write_text(config, "utf-8")
    publish_at(root, 2027, 1, 18, 12)
    for name in ("2027-S01", "2027-S02"):
        for content in contents(root, name).values():
            assert KEY.encode() not in content
        html = contents(root, name)["boletim.html"].decode()
        assert "<script" not in html and "&lt;script&gt;***" in html
        assert not re.search(r"""(src|href)=|url\(|@import""", html)  # abre sem internet
        for word in ("compre", "venda agora", "recomendamos", "por causa"):
            assert word not in html.lower()


def test_page_colors_come_from_the_palette():
    page = Path(bulletin.__file__).with_name("templates") / "boletim.html"
    used = set(re.findall(r"#[0-9A-F]{6}", page.read_text("utf-8")))
    assert used <= {color for palette in PALETTES.values() for color in palette.values()}


def test_restricted_source_never_appears_as_a_value(two_weeks):
    path = two_weeks / "configs/fontes.yaml"
    path.write_text(
        path.read_text("utf-8").replace(
            "    redistribuicao: livre", "    redistribuicao: proibida", 1
        ),
        "utf-8",
    )
    with pytest.raises(GiiError, match="bcb_sgs"):
        publish_at(two_weeks, 2027, 1, 18, 12)
    assert not folder(two_weeks, "2027-S01").exists()


def test_republish_refuses_what_does_not_exist(two_weeks):
    state, config = open_state(two_weeks, clock_at(2027, 1, 18)), load_config(two_weeks)
    for name in ("2027-S01", "2027-S99", "../fora"):
        with pytest.raises(GiiError):
            bulletin.republish(state, config, name)


@respx.mock
def test_update_publishes_by_itself_and_command_works(root):
    accept(root, clock_at(2026, 1, 5), "bcb_sgs")
    respx.get(url__startswith=URL).respond(json=[1])
    connectors = {"bcb_sgs": fake_connector(("a", "day"))}
    first = make_runner(root, clock_at(2026, 1, 6), connectors, run_id="a").update()
    assert "oletim" not in first.message
    second = make_runner(root, clock_at(2026, 1, 12, 12), connectors, run_id="b").update()
    assert second.status == "ok" and "Boletim publicado: 2026-S02." in second.message
    run = CliRunner()
    assert "2026-S02-r2" in run.invoke(app, ["bulletin", "--republish", "2026-S02"]).output
    assert run.invoke(app, ["bulletin", "--republish", "2020-S01"]).exit_code == 1
    assert "2026-S03" in run.invoke(app, ["bulletin"]).output


@respx.mock
def test_bulletin_failure_is_visible_and_keeps_the_capture(root, monkeypatch):
    accept(root, clock_at(2026, 1, 5), "bcb_sgs")
    respx.get(url__startswith=URL).respond(json=[1])
    monkeypatch.setattr("gii.sources.runner.publish_pending", lambda *_: 1 / 0)
    result = make_runner(
        root, clock_at(2026, 1, 6), {"bcb_sgs": fake_connector(("a", "day"))}
    ).update()
    assert result.status == "partial" and "boletim NÃO foi gerado" in result.message
    assert result.outcomes == {"new": 1}


@respx.mock
def test_outdated_database_does_not_make_a_bulletin(root, monkeypatch):
    accept(root, clock_at(2026, 1, 5), "bcb_sgs")
    respx.get(url__startswith=URL).respond(json=[1])
    connectors = {"bcb_sgs": fake_connector(("a", "day"))}
    make_runner(root, clock_at(2026, 1, 6), connectors, run_id="a").update()
    with monkeypatch.context() as patch:
        patch.setattr("gii.sources.runner.normalize", lambda *_: 1 / 0)
        broken = make_runner(root, clock_at(2026, 1, 12, 12), connectors, run_id="b").update()
    assert broken.status == "partial" and not folder(root, "2026-S02").exists()
    fixed = make_runner(root, clock_at(2026, 1, 12, 13), connectors, run_id="c").update()
    assert "Boletim publicado: 2026-S02." in fixed.message


def test_interrupted_publication_is_ignored_and_redone(two_weeks):
    half = folder(two_weeks, "2027-S01.tmp")
    half.mkdir(parents=True)
    (half / "boletim.md").write_text("metade")
    assert bulletin.list_published(two_weeks) == []
    assert _files(two_weeks / "resultados") == []  # não vai para o backup
    publish_at(two_weeks, 2027, 1, 18, 12)
    assert not half.exists() and folder(two_weeks, "2027-S01").exists()


def test_reading_an_old_bulletin_does_not_need_the_database(two_weeks):
    publish_at(two_weeks, 2027, 1, 18, 12)
    database_path(two_weeks).unlink()
    assert all(p.intact for p in bulletin.list_published(two_weeks))
    assert not database_path(two_weeks).exists()


def test_new_year_uses_the_year_of_the_cutoff(root):
    """A semana 53 de 2026 termina em 03/01/2027: o Focus mostra 2027 e 2028."""
    check(root, 2026, 12, 30)
    read(root)
    assert publish_at(root, 2027, 1, 4, 12) == ["2026-S53"]
    labels = [i["label"] for i in indicators(root, "2026-S53").values()]
    assert "Focus, IPCA em 2027" in labels and "Focus, IPCA em 2028" in labels
    assert date(2027, 1, 3) == date.fromisocalendar(2026, 53, 1) + timedelta(days=6)

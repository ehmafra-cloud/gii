import pytest
from helpers import YES, accept, clock_at, open_state

from gii.core.config import EnvSettings, load_config
from gii.report.health import build_alerts
from gii.sources.registry import CONNECTORS, find_source
from gii.sources.terms import acknowledge

GB = 1024**3


def plan(root, source_id):
    source = find_source(load_config(root).sources, source_id)
    return CONNECTORS[source_id](source).plan(clock_at(2027, 1, 4, 12).now(), [])


def test_other_cvm_plans(root):
    registry = plan(root, "cvm_cadastro")
    assert [(t.resource, t.ext, t.every) for t in registry] == [
        ("registro_fundo_classe", "zip", "month"),
        ("cad_fi", "csv", "month"),
    ]
    assert registry[1].url == "https://dados.cvm.gov.br/dados/FI/CAD/DADOS/cad_fi.csv"
    assert [t.resource for t in plan(root, "cvm_dfp")] == ["dfp_2027", "dfp_2026"]
    itr = plan(root, "cvm_itr")[1]
    assert itr.url.endswith("itr_cia_aberta_2026.zip") and itr.may_be_missing
    assert [t.resource for t in plan(root, "cvm_cda")] == ["cda_202612", "cda_202611", "cda_202610"]


@pytest.fixture
def alerts(root):
    config = load_config(root)

    def build(*moment, env=EnvSettings(backup_dir="x"), used=0) -> str:  # noqa: B008
        clock = clock_at(*moment)
        return " ".join(build_alerts(config, env, open_state(root, clock), used, clock.now()))

    return build


def attempt(root, *moment, outcome, run):
    open_state(root, clock_at(*moment), run).append(
        "tentativas", {"source_id": "bcb_sgs", "resource": "r", "outcome": outcome}
    )


def test_backup_and_disk_alerts(root, alerts):
    assert "Backup não configurado" in alerts(2027, 1, 4, env=EnvSettings())
    assert "Nenhum backup" in alerts(2027, 1, 4)
    open_state(root, clock_at(2027, 1, 4)).append("backups", {"kind": "backup", "status": "ok"})
    assert alerts(2027, 1, 11) == ""
    assert "mais de 7 dias" in alerts(2027, 1, 11, 1)
    assert alerts(2027, 1, 5, used=15.9 * GB) == ""
    assert "80%" in alerts(2027, 1, 5, used=16 * GB)
    assert "captura está parada" in alerts(2027, 1, 5, used=20 * GB)


def test_late_source_and_three_failures_in_a_row(root, alerts):
    open_state(root, clock_at(2027, 1, 4)).append("backups", {"kind": "backup", "status": "ok"})
    accept(root, clock_at(2027, 1, 4), "bcb_sgs")
    attempt(root, 2027, 1, 4, outcome="new", run="a")
    assert alerts(2027, 1, 8) == ""
    assert "atrasada" in alerts(2027, 1, 9)
    for day in (5, 6):
        attempt(root, 2027, 1, day, outcome="failed", run=str(day))
    assert "seguidas" not in alerts(2027, 1, 7)
    attempt(root, 2027, 1, 7, outcome="failed", run="7")
    assert "3 falhas seguidas" in alerts(2027, 1, 7)


def test_optional_source_is_off_until_the_user_turns_it_on(root):
    source = find_source(load_config(root).sources, "cvm_dfp")
    state = open_state(root, clock_at(2027, 1, 4))
    assert acknowledge(state, source, YES | {"enabled": "yes"})["enabled"] == "yes"

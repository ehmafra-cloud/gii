"""Experimento do registro à decisão, com fatores artificiais (E8, E9 e E13)."""

import json
import shutil
from datetime import date

import pandas as pd
import pytest
from fixtures import at, read
from helpers import accept, clock_at, open_state
from phase2 import fake_factors, nefin_csv
from test_bulletin import check, contents
from typer.testing import CliRunner

import gii.report.bulletin as bulletin
from gii.cli import app
from gii.core.config import load_config, load_env
from gii.core.errors import GiiError
from gii.data.backup import make_backup, restore_backup
from gii.data.db import database_path, open_db
from gii.data.vault import save_capture
from gii.validation.history import history_for_test
from gii.validation.registry import (
    build_report,
    list_experiments,
    mark_useful,
    open_reserved,
    register,
    reserved_period_opened,
    results,
    run_development,
)

pytestmark = pytest.mark.integration
WHEN = (2026, 7, 6)  # uma segunda-feira
START = "2001-01-02"


def save_nefin(root, when, factors) -> None:
    content = nefin_csv(factors)
    save_capture(
        root, "nefin_factors", "fatores_diarios", "csv", content, when, "https://x", "teste"
    )


def choose(root, rule="moderada", **changes) -> None:
    path = root / "configs/experimento.yaml"
    text = path.read_text("utf-8")
    text = text.replace("regra: null", f"regra: {rule}")
    for old, new in changes.items():
        text = text.replace(old.replace("__", ": "), new)
    path.write_text(text, "utf-8")


def report_of(root, identifier, when=(2026, 7, 10)):
    state, config = open_state(root, clock_at(*when)), load_config(root)
    experiment = next(e for e in list_experiments(root) if e.id == identifier)
    with open_db(database_path(root)) as con:
        return build_report(
            con, state, config, load_env(root), experiment, clock_at(*when).now(), 8
        )


def state_at(root, *when):
    return open_state(root, clock_at(*(when or WHEN)))


def prepare(root, sharpe: float, seed: int = 4):
    accept(root, clock_at(2026, 7, 1), "nefin_factors")
    factors = fake_factors(27, sharpe, seed, START)
    factors = factors[factors.index <= "2026-06-30"]
    save_nefin(root, at(2026, 7, 2), factors)
    read(root)
    return factors


@pytest.fixture
def strong(root):
    prepare(root, 1.5)
    choose(root)
    return root


def begin(root):
    config = load_config(root)
    experiment = register(state_at(root), config, load_env(root))
    run_development(state_at(root), config, experiment.id)
    return config, experiment.id


def test_e9_1_rule_is_required_and_each_change_is_a_new_attempt(root):
    prepare(root, 1.5)
    with pytest.raises(GiiError, match="regra"):
        register(state_at(root), load_config(root), load_env(root))
    choose(root)
    config, first = begin(root)
    assert register(state_at(root, 2026, 7, 7), config, load_env(root)).id == first
    assert report_of(root, first).attempts == 1
    choose(root, vol_alvo__0="vol_alvo: 0")  # nada muda: mesma configuração
    path = root / "configs/experimento.yaml"
    path.write_text(path.read_text("utf-8").replace("vol_alvo: 0.12", "vol_alvo: 0.10"), "utf-8")
    _, second = begin(root)
    assert second != first and report_of(root, second).attempts == 2
    dsr = [report_of(root, i).development["dsr"] for i in (first, second)]
    assert all(0 <= value <= 1 for value in dsr)


def test_e9_7_nothing_from_the_reserved_period_before_opening(strong):
    config, identifier = begin(strong)
    record = results(state_at(strong), identifier)[0]
    assert record["medidas"]["ate"] == "2020-12-31"
    assert record["reproduzido"] and record["pesos_ok"]
    folder = strong / "dados/estado/experimentos"
    text = (folder / f"{identifier}.resultados.jsonl").read_text("utf-8")
    measures = json.dumps(json.loads(text)["medidas"])
    assert not any(str(year) in measures for year in range(2021, 2027))
    report = report_of(strong, identifier)
    assert report.final is None and report.decision == "em_validacao"
    assert report.gates["robustez"].state == report.gates["estatistica"].state == "pendente"
    assert not reserved_period_opened(state_at(strong))


def test_e9_6_reserved_period_opens_once_and_only_with_typed_name(strong):
    config, identifier = begin(strong)
    with pytest.raises(GiiError, match="não confere"):
        open_reserved(state_at(strong), config, identifier, "outro")
    open_reserved(state_at(strong), config, identifier, identifier)
    report = report_of(strong, identifier)
    assert report.final["ate"] == "2026-06-30"
    assert report.decision == "aprovado_em_acompanhamento"
    assert reserved_period_opened(state_at(strong))
    with pytest.raises(GiiError, match="já foi aberto"):
        open_reserved(state_at(strong), config, identifier, identifier)
    # Outra configuração da família roda, mas não pode mais ser aprovada.
    path = strong / "configs/experimento.yaml"
    path.write_text(path.read_text("utf-8").replace("vol_alvo: 0.12", "vol_alvo: 0.10"), "utf-8")
    config, other = begin(strong)
    with pytest.raises(GiiError, match="já foi aberto"):
        open_reserved(state_at(strong), config, other, other)
    late = report_of(strong, other)
    assert "já usado" in late.gates["estatistica"].evidence and late.decision == "descartado"


def test_e9_6_weak_development_closes_the_case(root):
    prepare(root, -1.0)
    choose(root)
    config, identifier = begin(root)
    with pytest.raises(GiiError, match="mínimo"):
        open_reserved(state_at(root), config, identifier, identifier)
    assert report_of(root, identifier).decision == "descartado"
    with pytest.raises(GiiError, match="por que"):
        mark_useful(state_at(root), identifier, " ")
    mark_useful(state_at(root, 2026, 7, 7), identifier, "ajuda a entender o risco")
    assert report_of(root, identifier).decision == "contexto"


def test_e9_8_restored_backup_gives_the_same_result(strong, tmp_path_factory):
    config, identifier = begin(strong)
    before = results(state_at(strong), identifier)[0]["medidas"]
    copy = tmp_path_factory.mktemp("copia") / "backup"
    make_backup(state_at(strong), str(copy))
    make_backup(state_at(strong), str(copy))  # repetir não acusa diferença
    shutil.rmtree(strong / "dados")
    restore_backup(state_at(strong), copy)
    read(strong)
    assert [e.id for e in list_experiments(strong)] == [identifier]
    again = run_development(state_at(strong, 2026, 7, 8), config, identifier)
    assert again["medidas"] == before and again["reproduzido"]


def test_terms_and_missing_data_block_the_registration(root):
    choose(root)
    with pytest.raises(GiiError, match="não está liberada"):
        register(state_at(root), load_config(root), load_env(root))
    accept(root, clock_at(2026, 7, 1), "nefin_factors")
    read(root)
    with pytest.raises(GiiError, match="ainda não tem os fatores"):
        register(state_at(root), load_config(root), load_env(root))


def test_e8_4_history_refuses_sources_without_permission(root):
    prepare(root, 0)
    catalog = load_config(root).sources
    until, now = date(2020, 1, 10), at(2026, 7, 10)
    with open_db(database_path(root)) as con:
        for forbidden in ("bcb_sgs:432", "cftc_cot:13874a:total"):
            with pytest.raises(GiiError, match="não pode entrar"):
                history_for_test(con, catalog, [forbidden], until, now)
        rows = history_for_test(con, catalog, ["nefin_factors:WML"], until, now)
        assert rows["valid_start"].max().date() == date(2020, 1, 9)  # nada do próprio dia
        empty = history_for_test(con, catalog, ["nefin_factors:WML"], until, at(2026, 7, 1))
        assert empty.empty  # captura posterior ao limite não entra


def test_tracking_and_bulletin_after_new_data(strong):
    config, identifier = begin(strong)
    open_reserved(state_at(strong), config, identifier, identifier)
    old = fake_factors(27, 1.5, 4, START)
    old = old[old.index <= "2026-06-30"]
    new = fake_factors(0.6, -9.0, 9, "2026-07-01")
    save_nefin(strong, at(2027, 3, 1), pd.concat([old, new]))
    read(strong)
    report = report_of(strong, identifier, (2027, 3, 2))
    assert report.tracking.weeks >= 26 and report.decision == "contrariado"
    assert report_of(strong, identifier).tracking.state == "poucos_dados"  # viagem no tempo

    check(strong, 2027, 3, 3)
    for week in range(1, 9):  # o portão de operação pede oito semanas publicadas
        (strong / f"resultados/boletins/2027-S0{week}").mkdir(parents=True)
    state = open_state(strong, clock_at(2027, 3, 8, 12))
    assert bulletin.publish_pending(state, load_config(strong)) == ["2027-S09"]
    text = contents(strong, "2027-S09")["boletim.md"].decode()
    assert "## Experimentos" in text and "Contrariado pelos dados novos" in text
    assert "não prova retorno" in text
    first = contents(strong, "2027-S09")["boletim.html"]
    again = bulletin.republish(state, load_config(strong), "2027-S09")
    assert contents(strong, again)["boletim.html"] == first


def test_commands(strong):
    runner = CliRunner()
    assert "Nenhum" in runner.invoke(app, ["exp", "list"]).output
    done = runner.invoke(app, ["exp", "register"])
    assert done.exit_code == 0, done.output
    identifier = done.output.split()[-1]
    assert identifier in runner.invoke(app, ["exp", "list"]).output
    assert "ganho de" in runner.invoke(app, ["exp", "run", identifier]).output
    assert runner.invoke(app, ["exp", "open", identifier], input="nao\n").exit_code == 1
    assert "Período inteiro" in (
        runner.invoke(app, ["exp", "open", identifier], input=f"{identifier}\n").output
    )
    assert "desconhecido" in runner.invoke(app, ["exp", "run", "nada"]).output

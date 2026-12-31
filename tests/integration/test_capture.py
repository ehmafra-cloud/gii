import json
import os
import subprocess
import sys

import httpx
import pytest
import respx
from filelock import FileLock
from helpers import (
    URL,
    accept,
    attempts,
    clock_at,
    fake_connector,
    make_runner,
    open_state,
    raw_files,
)
from phase2 import NEFIN
from typer.testing import CliRunner

from gii.cli import app
from gii.core.clock import Clock
from gii.core.config import load_env
from gii.core.errors import GiiError
from gii.core.logs import start_logging, stop_logging
from gii.sources.runner import QUOTA_SHARE

pytestmark = pytest.mark.integration
TESOURO = (
    "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;"
    "PU Compra Manha;PU Venda Manha;PU Base Manha\n"
    "Tesouro Prefixado;01/01/2029;04/01/2027;12,34;12,46;790,12;787,50;787,10\n"
)
SGS, FOCUS = "bcb_sgs", "bcb_focus"
KEY = "chave-falsa-0123456789"
ONE = {SGS: fake_connector(("a", "day"))}


def log_text(root) -> str:
    return "\n".join(p.read_text("utf-8") for p in (root / "logs").iterdir())


@respx.mock
def test_t16_without_acceptance_nothing_is_requested(root):
    route = respx.route().respond(json=[])
    result = CliRunner().invoke(app, ["update"])
    assert result.exit_code == 0 and "Nenhuma fonte liberada" in result.output
    assert not route.called and attempts(root) == []
    with pytest.raises(GiiError, match="Pendente"):
        make_runner(root, clock_at(2027, 1, 4)).fetch(SGS)
    assert not route.called


@respx.mock
def test_page_instead_of_json_is_not_a_capture(root):
    start_logging(root, "comando", Clock())
    clock = clock_at(2027, 1, 4)
    accept(root, clock, SGS)
    respx.route().respond(200, html="<html>manutenção programada</html>")
    result = make_runner(root, clock, ONE).update()
    assert result.status == "failed" and result.exit_code == 1
    assert attempts(root)[0]["outcome"] == "failed"
    assert not (root / "dados/brutos").exists()
    assert "manutenção programada" in log_text(root)


@respx.mock
def test_429_waits_what_the_source_asks(root):
    clock = clock_at(2027, 1, 4)
    accept(root, clock, SGS)
    respx.route().mock(
        side_effect=[httpx.Response(429, headers={"Retry-After": "2"}), httpx.Response(200, json=1)]
    )
    before = clock.now()
    assert make_runner(root, clock, ONE).update().status == "ok"
    assert (clock.now() - before).total_seconds() == 2
    assert [(a["outcome"], a["requests"]) for a in attempts(root)] == [("new", 2)]
    assert len(raw_files(root)) == 2


@respx.mock
def test_very_long_wait_is_left_for_the_next_run(root):
    clock = clock_at(2027, 1, 4)
    accept(root, clock, SGS)
    route = respx.route().respond(503, headers={"Retry-After": "Mon, 04 Jan 2027 10:00:00 GMT"})
    assert make_runner(root, clock, ONE).update().status == "failed"
    assert route.call_count == 1


@respx.mock
@pytest.mark.parametrize(("other_status", "expected"), [(200, "partial"), (500, "failed")])
def test_500_four_times(root, other_status, expected):
    clock = clock_at(2027, 1, 4)
    accept(root, clock, SGS, FOCUS)
    broken = respx.get(f"{URL}/{SGS}/a").respond(500)
    respx.get(f"{URL}/{FOCUS}/a").respond(other_status, json=[])
    connectors = dict.fromkeys((SGS, FOCUS), fake_connector(("a", "day")))
    result = make_runner(root, clock, connectors).update()
    assert result.status == expected
    assert broken.call_count == 4
    assert attempts(root)[0]["requests"] == 4


@respx.mock
def test_connection_failure_is_retried_and_recorded(root):
    clock = clock_at(2027, 1, 4)
    accept(root, clock, SGS)
    route = respx.route().mock(side_effect=httpx.ConnectError("sem rede"))
    assert make_runner(root, clock, ONE).update().status == "failed"
    assert route.call_count == 4
    assert attempts(root)[0]["error_type"] == "ConnectError"


@respx.mock
@pytest.mark.parametrize(
    ("missing", "outcome", "status"),
    [(False, "failed", "failed"), (True, "not_published", "ok")],
)
def test_404_is_tried_once(root, missing, outcome, status):
    clock = clock_at(2027, 1, 4)
    accept(root, clock, SGS)
    route = respx.route().respond(404)
    connectors = {SGS: fake_connector(("a", "day"), may_be_missing=missing)}
    assert make_runner(root, clock, connectors).update().status == status
    assert route.call_count == 1
    assert attempts(root)[0]["outcome"] == outcome


@respx.mock
def test_each_resource_comes_back_in_its_own_period(root):
    names = ("dia", "semana", "mes", "unico")
    tasks = zip(names, ("day", "week", "month", "once"), strict=True)
    connectors = {SGS: fake_connector(*tasks)}
    routes = {name: respx.get(f"{URL}/{SGS}/{name}").respond(json=[1]) for name in names}
    accept(root, clock_at(2027, 1, 31), SGS)

    def calls(*moment) -> dict:
        before = {name: route.call_count for name, route in routes.items()}
        make_runner(root, clock_at(*moment), connectors).update()
        return {n for n, route in routes.items() if route.call_count > before[n]}

    assert calls(2027, 1, 31, 15) == set(names)  # domingo
    assert calls(2027, 1, 31, 18) == set()
    assert calls(2027, 2, 1, 2) == set()  # 23h de domingo em São Paulo
    assert calls(2027, 2, 1, 15) == {"dia", "semana", "mes"}  # segunda, novo mês
    assert calls(2027, 2, 2, 15) == {"dia"}


@respx.mock
def test_only_what_failed_is_repeated(root):
    accept(root, clock_at(2027, 1, 4), SGS)
    connectors = {SGS: fake_connector(("bom", "day"), ("ruim", "day"))}
    good = respx.get(f"{URL}/{SGS}/bom").respond(json=[1])
    bad = respx.get(f"{URL}/{SGS}/ruim").respond(400)
    assert make_runner(root, clock_at(2027, 1, 4, 12), connectors).update().status == "partial"
    bad.respond(json=[2])
    assert make_runner(root, clock_at(2027, 1, 4, 13), connectors).update().status == "ok"
    assert (good.call_count, bad.call_count) == (1, 2)


@respx.mock
def test_fetch_ignores_the_period_and_same_content_is_not_stored_twice(root):
    accept(root, clock_at(2027, 1, 4), SGS, automation="no")
    respx.route().respond(json=[1])
    first = make_runner(root, clock_at(2027, 1, 4, 12), ONE)
    assert first.update().outcomes == {}  # só manual: fica fora do update
    assert first.fetch(SGS).outcomes == {"new": 1}
    before = raw_files(root)
    again = make_runner(root, clock_at(2027, 1, 4, 13), ONE)
    assert again.fetch(SGS).outcomes == {"unchanged": 1}
    assert raw_files(root) == before


@respx.mock
def test_clock_behind_shows_a_clear_error_and_keeps_everything(root):
    accept(root, clock_at(2027, 1, 4), SGS)
    route = respx.route().respond(json=[1])
    make_runner(root, clock_at(2027, 1, 4, 12), ONE).update()
    before = raw_files(root)
    route.respond(json=[2])
    assert make_runner(root, clock_at(2027, 1, 3, 12), ONE).update().status == "failed"
    assert "confira o relógio" in attempts(root)[-1]["message"]
    assert raw_files(root) == before


@respx.mock
def test_interval_between_requests_of_the_same_source(root):
    clock = clock_at(2027, 1, 4)
    accept(root, clock, "tesouro_direto")
    respx.route().respond(json=[1])
    before = clock.now()
    connectors = {"tesouro_direto": fake_connector(("a", "day"), ("b", "day"), ("c", "day"))}
    make_runner(root, clock, connectors).update()
    assert (clock.now() - before).total_seconds() == 10  # 5 s no catálogo, dois intervalos


@respx.mock
def test_quota_stops_the_source_for_the_month(root):
    (root / ".env").write_text(f"BRAPI_TOKEN={KEY}\n", "utf-8")
    clock = clock_at(2027, 1, 20)
    accept(root, clock, "brapi_br_prices")
    used = int(QUOTA_SHARE * 1000)
    open_state(root, clock).append(
        "tentativas",
        {"source_id": "brapi_br_prices", "resource": "x", "outcome": "failed", "requests": used},
    )
    route = respx.route().respond(json=[1])
    connectors = {"brapi_br_prices": fake_connector(("a", "day"), ("b", "day"))}
    result = make_runner(root, clock, connectors).update()
    assert result.outcomes == {"quota": 1} and not route.called
    assert make_runner(root, clock_at(2027, 2, 2), connectors).update().outcomes == {"new": 2}


@respx.mock
def test_broken_connector_does_not_stop_the_others(root):
    class Broken:
        def __init__(self, source): ...

        def plan(self, now, instruments):
            raise RuntimeError("plano com defeito")

    clock = clock_at(2027, 1, 4)
    accept(root, clock, SGS, FOCUS)
    respx.route().respond(json=[1])
    connectors = {SGS: Broken, FOCUS: fake_connector(("a", "day"))}
    assert make_runner(root, clock, connectors).update().outcomes == {"failed": 1, "new": 1}


def test_second_update_at_the_same_time_leaves_with_code_3(root):
    lock = root / "dados/estado/update.lock"
    lock.parent.mkdir(parents=True)
    with FileLock(str(lock)):
        done = subprocess.run(
            [sys.executable, "-m", "gii.cli", "update"],
            capture_output=True,
            env=os.environ | {"PYTHONIOENCODING": "utf-8"},
            timeout=60,
        )
    assert done.returncode == 3
    assert "em andamento" in done.stdout.decode("utf-8")
    records = open_state(root, clock_at(2027, 1, 1)).read("execucoes")
    assert [(r["event"], r.get("status")) for r in records] == [("start", None), ("end", "busy")]


@respx.mock
def test_t12_key_is_never_written(root):
    (root / ".env").write_text(f"BRAPI_TOKEN={KEY}\n", "utf-8")
    start_logging(root, "comando", Clock(), load_env(root).secrets)
    clock = clock_at(2027, 1, 4)
    accept(root, clock, "brapi_br_prices")
    connectors = {
        "brapi_br_prices": fake_connector(
            ("bom", "day"),
            ("ruim", "day"),
            ("pagina", "day"),
            ("queda", "day"),
            params={"token": KEY},
            headers={"Authorization": f"Bearer {KEY}"},
        )
    }
    base = f"{URL}/brapi_br_prices"
    good = respx.get(url__startswith=f"{base}/bom").respond(json=[1])
    respx.get(url__startswith=f"{base}/ruim").respond(401, text=KEY)
    respx.get(url__startswith=f"{base}/pagina").respond(200, html=f"<p>{KEY}</p>")
    respx.get(url__startswith=f"{base}/queda").mock(side_effect=httpx.ConnectError(f"x {KEY}"))
    result = make_runner(root, clock, connectors).update()
    assert result.outcomes == {"new": 1, "failed": 3}
    assert good.calls[0].request.headers["Authorization"] == f"Bearer {KEY}"
    stop_logging()
    assert CliRunner().invoke(app, ["diagnose"]).exit_code == 0
    written = [p for name in ("dados", "logs") for p in (root / name).rglob("*") if p.is_file()]
    assert len(written) > 5
    for path in written:
        assert KEY.encode() not in path.read_bytes(), path
    sidecar = next((root / "dados/brutos").rglob("*.captura.json"))
    assert json.loads(sidecar.read_text("utf-8"))["url"].endswith("token=***")


@respx.mock
def test_real_plans_run_from_the_command_line(root):
    """Os quatro conectores reais, com respostas simuladas."""
    clock = clock_at(2027, 1, 4)
    accept(root, clock, SGS, FOCUS, "tesouro_direto", "nefin_factors")
    respx.get(host="api.bcb.gov.br").respond(json=[{"data": "01/01/2027", "valor": "1,0"}])
    respx.get(host="olinda.bcb.gov.br").respond(json={"value": []})
    respx.get(host="www.tesourotransparente.gov.br").respond(text=TESOURO)
    respx.get(host="nefin.com.br").respond(text=NEFIN)
    result = make_runner(root, clock).update()
    assert result.status == "ok" and set(result.outcomes) == {"new"}
    folders = {p.parts[-3] for p in (root / "dados/brutos").rglob("*.captura.json")}
    assert folders == {SGS, FOCUS, "tesouro_direto", "nefin_factors"}


def test_terms_commands_record_only_what_the_user_answers(root):
    runner = CliRunner()
    listed = runner.invoke(app, ["terms", "list"])
    assert "bcb_sgs" in listed.output and "Bloqueada" in listed.output
    cancelled = runner.invoke(app, ["terms", "ack", SGS], input="1\n1\n3\nnao\n")
    assert cancelled.exit_code == 1
    state = open_state(root, clock_at(2027, 1, 1))
    assert state.read("termos") == []
    done = runner.invoke(app, ["terms", "ack", SGS], input="1\n9\n2\n3\nsim\n")
    assert done.exit_code == 0 and "Liberada" in done.output
    entry = state.read("termos")[0]
    assert (entry["automation"], entry["storage"], entry["ml_training"]) == (
        "yes",
        "license_bound",
        "unknown",
    )
    assert runner.invoke(app, ["terms", "ack", "fred_alfred"]).exit_code == 1
    assert "fonte desconhecida" in runner.invoke(app, ["fetch", "nada"]).output
    assert "Pendente" in runner.invoke(app, ["fetch", FOCUS]).output

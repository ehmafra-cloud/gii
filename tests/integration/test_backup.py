import json
from pathlib import Path

import pytest
import respx
from helpers import (
    accept,
    attempts,
    clock_at,
    fake_connector,
    make_runner,
    open_state,
    raw_files,
)
from phase2 import daily_zip
from typer.testing import CliRunner

import gii.data.backup as backup_module
from gii.cli import app
from gii.core.clock import Clock
from gii.core.errors import GiiError
from gii.data.backup import make_backup, merge_records, restore_backup
from gii.sources.terms import current_acks

pytestmark = pytest.mark.integration
SGS = "bcb_sgs"
CONNECTORS = {SGS: fake_connector(("a", "day"), ("b", "once"))}


@pytest.fixture
def target(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("externo") / "copia"


def set_folder(root, folder) -> None:
    (root / ".env").write_text(f"GII_BACKUP_DIR={folder}\n", "utf-8")


def capture(root, *moment, content=1, storage="permanent"):
    clock = clock_at(*moment)
    accept(root, clock, SGS, storage=storage)
    respx.route().respond(json=[content])
    return make_runner(root, clock, CONNECTORS, run_id=f"captura-{moment}").update()


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*.*")}


@respx.mock
def test_first_backup_copies_everything_and_the_second_nothing(root, target):
    capture(root, 2027, 1, 4, 12)
    (root / "resultados/boletins").mkdir(parents=True)
    (root / "resultados/boletins/b.html").write_text("x")
    state = open_state(root, clock_at(2027, 1, 4, 13))
    first = make_backup(state, str(target))
    assert first.copied == 5  # dois brutos, dois metadados e um resultado
    saved = tree(target)
    assert {k.removeprefix("dados/brutos/") for k in saved if "/brutos/" in k} == {
        Path(name).as_posix() for name in raw_files(root)
    }
    assert "estado_semanal/2027-S01/termos.jsonl" in saved
    assert not [name for name in saved if name.endswith((".lock", ".tmp"))]
    second = make_backup(state, str(target))
    assert (second.copied, second.bytes) == (0, 0)
    assert {k: v for k, v in tree(target).items() if "/estado/" not in k} == {
        k: v for k, v in saved.items() if "/estado/" not in k
    } | {"estado_semanal/2027-S01/backups.jsonl": tree(target)["dados/estado/backups.jsonl"]}


@respx.mock
@pytest.mark.parametrize("damage", ["menor", "diferente", "sumiu"])
def test_record_that_shrank_stops_the_backup(root, target, damage):
    capture(root, 2027, 1, 4, 12)
    state = open_state(root, clock_at(2027, 1, 4, 13))
    make_backup(state, str(target))
    path = state.path("tentativas")
    if damage == "menor":
        path.write_bytes(path.read_bytes().splitlines(keepends=True)[0])
    elif damage == "diferente":
        path.write_bytes(path.read_bytes().replace(b"new", b"old"))
    else:
        path.unlink()
    before = tree(target)
    with pytest.raises(GiiError, match="tentativas.jsonl"):
        make_backup(state, str(target))
    assert tree(target) == before
    assert state.read("backups")[-1]["status"] == "failed"


@respx.mock
def test_copy_that_comes_out_different_is_refused(root, target, monkeypatch):
    capture(root, 2027, 1, 4, 12)
    codes = iter(range(1000))
    monkeypatch.setattr(backup_module, "_digest", lambda content: str(next(codes)))
    with pytest.raises(GiiError, match="diferente do original"):
        make_backup(open_state(root, clock_at(2027, 1, 4, 13)), str(target))
    assert not [name for name in tree(target) if name.endswith((".gz", ".json", ".tmp"))]


@respx.mock
def test_corrupted_raw_file_is_not_accepted_as_a_copy(root, target):
    capture(root, 2027, 1, 4, 12)
    raw = next((root / "dados/brutos").rglob("*.gz"))
    raw.write_bytes(raw.read_bytes()[:-9] + b"\0" * 9)
    with pytest.raises(Exception, match=r"corrompido|CRC|Compressed|gzip"):
        make_backup(open_state(root, clock_at(2027, 1, 4, 13)), str(target))


def test_bad_folders_are_refused(root, tmp_path_factory):
    outside = tmp_path_factory.mktemp("fora")
    for folder, reason in (
        ("", "não foi escolhida"),
        ("copia", "caminho completo"),
        (root / "copia", "dentro da pasta do GII"),
        (root, "dentro da pasta do GII"),
        (outside / "hd_desligado" / "copia", "não encontrei"),
    ):
        with pytest.raises(GiiError, match=reason):
            make_backup(open_state(root, clock_at(2027, 1, 4)), str(folder))
    assert list(outside.iterdir()) == []


@respx.mock
def test_restore_needs_an_empty_folder_and_brings_everything_back(root, target, monkeypatch):
    capture(root, 2027, 1, 4, 12)
    set_folder(root, target)
    assert CliRunner().invoke(app, ["backup"]).exit_code == 0
    refused = CliRunner().invoke(app, ["restore", str(target)])
    assert refused.exit_code == 1 and "dados/brutos vazia" in refused.output

    before, known = raw_files(root), attempts(root)
    (root / "dados").rename(root.parent / f"{root.name}-perdida")
    accept(root, clock_at(2027, 1, 5), "bcb_focus")  # algo novo antes de restaurar
    assert CliRunner().invoke(app, ["restore", str(target)]).exit_code == 0
    assert raw_files(root) == before and attempts(root) == known
    state = open_state(root, Clock())
    assert set(current_acks(state)) == {SGS, "bcb_focus"}
    assert CliRunner().invoke(app, ["backup"]).exit_code == 0  # o registro só cresceu
    with pytest.raises(GiiError, match="não parece um backup"):
        restore_backup(state, root / "configs")


def test_merge_keeps_every_line():
    assert merge_records(b"a\nb\n", b"") == b"a\nb\n"
    assert merge_records(b"a\n", b"a\nb\n") == b"a\nb\n"
    assert merge_records(b"a\nb", b"b\nc\n") == b"a\nb\nc\n"


@respx.mock
def test_purge_with_the_right_name_reaches_the_backup(root, target):
    capture(root, 2026, 1, 5, 12, storage="license_bound")
    set_folder(root, target)
    run = CliRunner()
    assert run.invoke(app, ["backup"]).exit_code == 0
    here, there = raw_files(root), tree(target)

    wrong = run.invoke(app, ["purge", SGS], input="bcb\n")
    assert wrong.exit_code == 1 and "Nada foi apagado" in wrong.output
    assert raw_files(root) == here and tree(target) == there

    done = run.invoke(app, ["purge", SGS], input=f"{SGS}\nfim da licença\n")
    assert done.exit_code == 0, done.output
    assert raw_files(root) == {}
    assert not [name for name in tree(target) if "/brutos/" in name]
    state = open_state(root, Clock())
    entry = state.read("expurgos")[0]
    hashes = {json.loads(v)["sha256"] for k, v in here.items() if k.endswith(".captura.json")}
    assert set(entry["sha256"]) == hashes and entry["reason"] == "fim da licença"
    assert current_acks(state) == {}  # a fonte volta a pedir aceite
    # Aceita de novo, até o recurso "uma vez só" é capturado outra vez.
    assert capture(root, 2030, 1, 1, content=2).outcomes == {"new": 2}


@respx.mock
def test_purge_is_refused_without_license_limit_or_with_backup_unplugged(root, target):
    capture(root, 2027, 1, 4, 12)
    result = CliRunner().invoke(app, ["purge", SGS], input=f"{SGS}\nx\n")
    assert result.exit_code == 1 and "prazo de licença" in result.output
    capture(root, 2027, 1, 5, 12, storage="license_bound")
    set_folder(root, target)  # escolhida, mas ainda não existe
    result = CliRunner().invoke(app, ["purge", SGS], input=f"{SGS}\nx\n")
    assert result.exit_code == 1 and raw_files(root)


@respx.mock
def test_update_makes_one_backup_a_day_and_its_failure_is_visible(root, target):
    set_folder(root, target)
    assert "Backup feito" in capture(root, 2027, 1, 4, 12).message
    assert "ackup" not in capture(root, 2027, 1, 4, 13).message
    assert "Backup feito" in capture(root, 2027, 1, 5, 12, content=2).message
    set_folder(root, target.parent / "desligado" / "copia")
    result = capture(root, 2027, 1, 6, 12, content=3)
    assert result.status == "partial" and "backup FALHOU" in result.message
    assert result.outcomes == {"new": 1}  # a captura não se perde


@respx.mock
def test_disk_limit_stops_the_capture(root):
    path = root / "configs/app.yaml"
    path.write_text(
        path.read_text("utf-8").replace("limite_disco_gb: 20", "limite_disco_gb: 0.000001"), "utf-8"
    )
    (root / "resultados").mkdir()
    (root / "resultados/x").write_bytes(b"0" * 2000)
    clock = clock_at(2027, 1, 4)
    accept(root, clock, SGS)
    route = respx.route().respond(json=[1])
    result = make_runner(root, clock, CONNECTORS).update()
    assert result.status == "failed" and "limite" in result.message
    assert not route.called and (root / "resultados/x").exists()


def test_cvm_plan_and_file_not_published_yet(root):
    """Em 04/01/2027: pede dezembro e janeiro; janeiro ainda não existe e volta no dia seguinte."""
    source = "cvm_informe_diario"
    base = "https://dados.cvm.gov.br/dados/FI/DOC/INF_DIARIO/DADOS/inf_diario_fi_"
    accept(root, clock_at(2027, 1, 4), source)
    with respx.mock(assert_all_called=False) as mock:
        january = mock.get(f"{base}202701.zip").respond(404)
        others = mock.get(url__startswith=base).respond(200, content=daily_zip())
        result = make_runner(root, clock_at(2027, 1, 4, 12)).update()
        assert result.status == "ok"
        assert result.outcomes == {"not_published": 1, "new": 11}
        names = [a["resource"] for a in attempts(root)]
        assert names[:2] == ["inf_diario_202701", "inf_diario_202612"]
        assert names[-1] == "inf_diario_202602"
        assert make_runner(root, clock_at(2027, 1, 5, 12)).update().outcomes == {"not_published": 1}
        assert (january.call_count, others.call_count) == (2, 11)

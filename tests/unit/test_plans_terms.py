import re
from datetime import date, timedelta

import pytest
from helpers import YES, accept, clock_at, open_state

from gii.core.config import EnvSettings, load_config
from gii.core.errors import GiiError
from gii.sources.bcb import sgs_windows, slug
from gii.sources.http import InvalidContent, check_content, full_url
from gii.sources.registry import CONNECTORS, find_source
from gii.sources.terms import (
    SourceStatus,
    acknowledge,
    acknowledge_group,
    latest_acks,
    pending_group,
    source_status,
)


def plan(root, source_id, *moment):
    source = find_source(load_config(root).sources, source_id)
    return CONNECTORS[source_id](source).plan(clock_at(*moment).now(), 2024)


@pytest.mark.parametrize("today", [date(2026, 12, 31), date(2029, 12, 31), date(2030, 1, 1)])
def test_sgs_windows_have_no_gap_or_overlap(today):
    windows = sgs_windows(date(2000, 1, 1), today)
    assert windows[0][2] == date(2000, 1, 1) and windows[-1][3] == today
    for first, last, begin, end in windows:
        assert last - first == 9
        assert begin <= end < begin.replace(year=begin.year + 10)
    for before, after in zip(windows, windows[1:], strict=False):
        assert after[2] - before[3] == timedelta(days=1)


def test_sgs_plan(root):
    tasks = {t.resource: t for t in plan(root, "bcb_sgs", 2027, 1, 4, 12)}
    assert len(tasks) == 4 * len(load_config(root).sources.ativas[0].series)
    assert tasks["sgs_433_2000_2009"].every == "quarter"
    assert tasks["sgs_433_2000_2009"].may_be_missing  # a série pode ter começado depois
    assert not tasks["sgs_433_recente"].may_be_missing
    task = tasks["sgs_433_2020_2029"]
    assert task.every == "month"
    assert full_url(task) == (
        "https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados"
        "?formato=json&dataInicial=01/01/2020&dataFinal=04/01/2027"
    )
    assert tasks["sgs_433_recente"].params["dataInicial"] == "06/09/2026"
    # 01h em UTC ainda é o dia anterior em São Paulo
    late = {t.resource: t for t in plan(root, "bcb_sgs", 2027, 1, 5, 1)}
    assert late["sgs_1_recente"].params["dataFinal"] == "04/01/2027"


def test_focus_plan(root):
    tasks = {t.resource: t for t in plan(root, "bcb_focus", 2027, 1, 4, 12)}
    assert len(tasks) == (8 + 5) * (1 + 13)  # oito anuais e cinco dos outros serviços
    every = {year: tasks[f"anuais_pib-total_{year}"].every for year in (2015, 2025, 2026, 2027)}
    assert every == {2015: "once", 2025: "once", 2026: "month", 2027: "month"}
    url = full_url(tasks["anuais_pib-total_recente"])
    assert "$filter=Indicador%20eq%20'PIB%20Total'%20and%20Data%20ge%20'2026-11-05'" in url
    assert "+" not in url
    monthly = full_url(tasks["mensais_ipca_recente"])
    assert "/ExpectativaMercadoMensais?" in monthly and "Suavizada" not in monthly
    assert "Suavizada%20eq%20'S'" in full_url(tasks["doze_ipca_2026"])
    assert slug("Câmbio") == "cambio"


def test_every_plan_has_valid_and_unique_names(root):
    for source_id in CONNECTORS:
        names = [t.resource for t in plan(root, source_id, 2027, 1, 4)]
        assert names and len(names) == len(set(names))
        assert all(re.fullmatch(r"[a-z0-9_-]+", name) for name in names)
    blocked = {s.id for s in load_config(root).sources.fontes if s.situacao == "bloqueada"}
    assert not blocked & set(CONNECTORS)


@pytest.mark.parametrize(
    ("ext", "good", "bad"),
    [
        ("json", b"\xef\xbb\xbf[]", b"<html>erro</html>"),
        ("zip", b"PK\x03\x04", b"<html>"),
        ("csv", b"a;b\n1;2", b"\xef\xbb\xbf  <!doctype html>"),
        ("csv", b"a", b"  "),
    ],
)
def test_content_is_checked_by_type(ext, good, bad):
    check_content(ext, good)
    with pytest.raises(InvalidContent):
        check_content(ext, bad)


# ------------------------------------------------------------------------- termos

KEY = EnvSettings(keys={"CONTATO_SEC": "x@y.z"})
NO_KEY = EnvSettings()


@pytest.mark.parametrize(
    ("source_id", "answers", "env", "expected"),
    [
        ("fred_alfred", None, NO_KEY, SourceStatus.BLOCKED),
        ("bcb_sgs", None, NO_KEY, SourceStatus.PENDING),
        ("bcb_sgs", YES | {"storage": "forbidden"}, NO_KEY, SourceStatus.FORBIDDEN),
        ("bcb_sgs", YES | {"storage": "unknown"}, NO_KEY, SourceStatus.FORBIDDEN),
        ("sec_edgar", YES, NO_KEY, SourceStatus.MISSING_KEY),
        ("sec_edgar", YES, KEY, SourceStatus.RELEASED),
        ("bcb_sgs", YES | {"automation": "no"}, NO_KEY, SourceStatus.MANUAL),
        ("bcb_sgs", YES | {"automation": "unknown"}, NO_KEY, SourceStatus.MANUAL),
        ("bcb_sgs", YES | {"storage": "license_bound"}, NO_KEY, SourceStatus.RELEASED),
    ],
)
def test_every_source_status(root, source_id, answers, env, expected):
    source = find_source(load_config(root).sources, source_id)
    state = open_state(root, clock_at(2027, 1, 4))
    ack = acknowledge(state, source, answers) if answers else None
    assert source_status(source, ack, env) == expected


def test_new_terms_address_asks_again_and_the_last_answer_wins(root):
    clock = clock_at(2027, 1, 4)
    accept(root, clock, "bcb_sgs", automation="no")
    accept(root, clock, "bcb_sgs")
    source = find_source(load_config(root).sources, "bcb_sgs")
    records = open_state(root, clock).read("termos")
    assert len(records) == 2
    ack = latest_acks(records)["bcb_sgs"]
    assert source_status(source, ack, NO_KEY) == SourceStatus.RELEASED
    moved = source.model_copy(update={"termos_url": "https://outro.endereco"})
    assert source_status(moved, ack, NO_KEY) == SourceStatus.PENDING


def test_incomplete_or_blocked_acceptance_is_refused(root):
    state = open_state(root, clock_at(2027, 1, 4))
    catalog = load_config(root).sources
    for source_id, answers in (
        ("fred_alfred", YES),
        ("bcb_sgs", {"automation": "yes"}),
        ("bcb_sgs", YES | {"storage": "talvez"}),
    ):
        with pytest.raises(GiiError):
            acknowledge(state, find_source(catalog, source_id), answers)
    assert state.read("termos") == []


def test_group_acceptance_is_one_record_per_open_source(root):
    clock, sources = clock_at(2027, 1, 4), load_config(root).sources.fontes
    state = open_state(root, clock)
    group = pending_group(sources, {})
    assert {"bcb_sgs", "ibge_sidra", "ocde_cli"} <= {s.id for s in group}
    assert not {"nefin_factors", "sec_edgar", "b3_cotahist"} & {s.id for s in group}
    entries = acknowledge_group(state, group)
    assert len(entries) == len(group) == len(state.read("termos"))
    acks = latest_acks(state.read("termos"))
    assert all(source_status(s, acks[s.id], NO_KEY) == SourceStatus.RELEASED for s in group)
    assert pending_group(sources, acks) == []
    with pytest.raises(GiiError, match="licença aberta"):
        acknowledge_group(state, [find_source(load_config(root).sources, "sec_edgar")])

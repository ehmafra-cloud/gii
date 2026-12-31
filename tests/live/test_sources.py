"""Fontes reais, só no computador do usuário e só com os termos aceitos por ele.

Rodar com: python -m pytest -m live -o addopts=""
Confere se a resposta tem o formato esperado. Não grava nada.
"""

from dataclasses import replace

import pytest

from gii.core.clock import Clock
from gii.core.config import load_config, load_env
from gii.core.paths import project_root
from gii.data.state import State
from gii.sources.http import USER_AGENT, Downloader, check_content, new_client
from gii.sources.registry import CONNECTORS, find_source
from gii.sources.terms import SourceStatus, latest_acks, source_status

pytestmark = pytest.mark.live


@pytest.mark.parametrize("source_id", list(CONNECTORS))
def test_source_answers_in_the_expected_format(source_id):
    root, clock = project_root(), Clock()
    source = find_source(load_config(root).sources, source_id)
    ack = latest_acks(State(root, clock, "live").read("termos")).get(source_id)
    status = source_status(source, ack, load_env(root))
    if status not in (SourceStatus.RELEASED, SourceStatus.MANUAL):
        pytest.skip(f"{source_id}: {status}. Aceite os termos antes.")
    connector = CONNECTORS[source_id](source)
    task = connector.plan(clock.now(), clock.now().year - 1)[0]
    if task.contact:
        contact = load_env(root).keys[source.chave]
        task = replace(task, headers={"User-Agent": f"{USER_AGENT} {contact}"})
    with new_client() as client:
        result = Downloader(client, clock).get(task, source.intervalo_minimo_s)
    assert result.error is None and result.response.is_success, result
    content = result.response.content
    check_content(task.ext, content)
    assert task.must_contain.encode() in content, content[:300]
    if connector.parser_version:
        meta = {"source_id": source_id, "resource": task.resource, "url": result.url}
        parsed = connector.parse(meta, content)
        assert len(parsed.observations) or any(len(t) for t in parsed.tables.values())

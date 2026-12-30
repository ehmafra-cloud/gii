"""Fontes reais, só no computador do usuário e só com os termos aceitos por ele.

Rodar com: python -m pytest -m live -o addopts=""
Confere se a resposta tem o formato esperado. Não grava nada.
"""

import json

import pytest

from gii.core.clock import Clock
from gii.core.config import load_config, load_env
from gii.core.paths import project_root
from gii.data.state import State
from gii.sources.http import Downloader, check_content, new_client
from gii.sources.quotes import fetch_quotes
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
    task = CONNECTORS[source_id](source).plan(clock.now(), [])[0]
    with new_client() as client:
        result = Downloader(client, clock).get(task, source.intervalo_minimo_s)
    assert result.error is None and result.response.is_success, result
    content = result.response.content
    check_content(task.ext, content)
    if source_id == "bcb_sgs":
        assert {"data", "valor"} <= set(json.loads(content)[0])
    elif source_id == "bcb_focus":
        fields = {"Indicador", "Data", "DataReferencia", "Mediana", "baseCalculo"}
        assert fields <= set(json.loads(content)["value"][0])
    else:
        print(source_id, content[:300].decode("utf-8", "replace").splitlines()[0])


def test_live_price_list():
    root, clock = project_root(), Clock()
    source = find_source(load_config(root).sources, "brapi_lista")
    ack = latest_acks(State(root, clock, "live").read("termos")).get(source.id)
    if source_status(source, ack, load_env(root)) != SourceStatus.RELEASED:
        pytest.skip("brapi_lista: responda os termos antes.")
    with new_client(20, 10) as client:
        quotes = fetch_quotes(client, clock, source, {"PETR4", "VALE3", "BOVA11"})
    assert set(quotes.prices) == {"PETR4", "VALE3", "BOVA11"}

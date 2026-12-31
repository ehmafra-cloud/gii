"""Servidor local (N42): só responder grava, e cada resposta cabe no limite."""

import asyncio
import io
import json
import subprocess
import sys
import zipfile

import pytest
from helpers import clock_at, open_state
from replies import answer, good_block

from gii.package.publish import current_package
from gii.package.select import estimate_tokens
from gii.reply.beliefs import list_replies
from gii.server.app import make_server
from gii.server.bundle import build_bundle
from gii.server.tools import LIMIT

pytestmark = pytest.mark.integration
READS = [
    ("gii_resumo", {}),
    ("gii_resumo", {"arquivo": "brasil"}),
    ("gii_resumo", {"arquivo": "03"}),
    ("gii_buscar", {"texto": "ipca"}),
    ("gii_buscar", {"extremos": True, "bloco": "br_juros"}),
    ("gii_serie", {"indicador": "br_selic", "desde": "2020-01-01"}),
    ("gii_serie", {"indicador": "br_dolar", "transformacao": "variacao_12m"}),
    ("gii_previsoes", {}),
    ("gii_previsoes", {"alvo": "br_ipca_12m"}),
    ("gii_cenarios", {}),
    ("gii_e_se", {}),
    ("gii_e_se", {"choque": "dolar_mais15", "tamanho": 0.5}),
    ("gii_ativos", {"tipo": "acoes", "ordenar_por": "momento_12m"}),
    ("gii_ativos", {"tipo": "titulos"}),
    ("gii_ativos", {"tipo": "fiis", "quantos": 50}),
    ("gii_ficha", {"papel": "abaa3"}),
    ("gii_estrategia", {}),
    ("gii_estrategia", {"estrategia": "e01"}),
]
WRONG = [
    ("gii_resumo", {"arquivo": "../../.env"}),
    ("gii_resumo", {"parte": 99}),
    ("gii_serie", {"indicador": "nada"}),
    ("gii_previsoes", {"alvo": "nada"}),
    ("gii_cenarios", {"chances": {"recessao": 0.5}}),
    ("gii_cenarios", {"chances": {"nada": 1.0}}),
    ("gii_e_se", {"choque": "nada"}),
    ("gii_ativos", {"tipo": "acoes", "ordenar_por": "nada"}),
    ("gii_ficha", {"papel": "NADA3"}),
    ("gii_estrategia", {"estrategia": "e99"}),
]


def call(server, name: str, args: dict) -> str:
    result = asyncio.run(server.call_tool(name, args))
    content = getattr(result, "content", result)
    content = content[0] if isinstance(content, tuple) else content
    return content[0].text


def snapshot(root) -> dict:
    return {
        p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file() and "logs" not in p.parts
    }


def test_n42_reading_tools_change_nothing_and_fit(built):
    server, before = make_server(open_state(built, clock_at(2027, 1, 2))), snapshot(built)
    for name, args in READS:
        text = call(server, name, args)
        assert not text.startswith(("Não deu", "Falha")), f"{name} {args}: {text}"
        assert estimate_tokens(text) <= LIMIT and "GII_2026" in text, name
    for name, args in WRONG:
        assert call(server, name, args).startswith("Não deu"), f"{name} {args}"
    assert snapshot(built) == before


def test_the_whole_level_one_can_be_read_in_parts(built):
    server = make_server(open_state(built, clock_at(2027, 1, 2)))
    folder, parts, number = current_package(built), [], 1
    while True:
        text = call(server, "gii_resumo", {"parte": number})
        parts.append(text)
        if "Continue com" not in text:
            break
        number += 1
    whole = "\n".join(parts)
    for path in folder.glob("0*.md"):
        if path.stem != "06_fontes":
            assert path.read_text("utf-8").splitlines()[-1] in whole, path.name


def test_scenarios_with_the_chances_of_the_ai(built):
    server = make_server(open_state(built, clock_at(2027, 1, 2)))
    even = {"recessao": 0.0, "estagnacao_inflacao": 0.0, "desaceleracao_alivio": 0.0,
            "expansao_pressao": 0.5, "expansao_alivio": 0.5}  # fmt: skip
    text = call(server, "gii_cenarios", {"chances": even})
    assert "Com as suas chances" in text and "|dolar|" in text


def test_n42_only_the_answer_tool_writes(built):
    server = make_server(open_state(built, clock_at(2027, 1, 2, 12)))
    block = good_block(current_package(built))
    assert "não" in call(server, "gii_responder", {"bloco": "{}"}).lower()
    assert list_replies(built) == []
    text = call(server, "gii_responder", {"bloco": json.dumps(block, ensure_ascii=False)})
    assert "Corrija" not in text and len(list_replies(built)) == 1
    call(server, "gii_responder", {"bloco": answer(block)})


def test_no_package_yet_is_explained(root):
    server = make_server(open_state(root, clock_at(2027, 1, 2)))
    assert "ainda não há pacote" in call(server, "gii_resumo", {})


def test_update_runs_in_another_process(built, monkeypatch):
    class Fake:
        code = None

        def poll(self):
            return self.code

    fake, started = Fake(), []
    monkeypatch.setattr("gii.server.app.start_command", lambda root, *c: started.append(c) or fake)
    server = make_server(open_state(built, clock_at(2027, 1, 2)))
    assert "Começou" in call(server, "gii_atualizar", {})
    assert "Ainda trabalhando" in call(server, "gii_atualizar", {})
    fake.code = 0
    assert "Terminou" in call(server, "gii_atualizar", {}) and started == [("run",)]


def test_extension_points_to_this_installation(root):
    with zipfile.ZipFile(io.BytesIO(build_bundle(root, r"C:\GII\python\python.exe"))) as archive:
        found = json.loads(archive.read("manifest.json"))
        assert found["server"]["entry_point"] in archive.namelist()
    config = found["server"]["mcp_config"]
    assert config["command"] == r"C:\GII\python\python.exe" and config["env"]["GII_ROOT"] == str(
        root
    )
    server = make_server(open_state(root, clock_at(2027, 1, 2)))
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert names == {t["name"] for t in found["tools"]}


def test_server_speaks_the_protocol_through_a_real_process(built):
    """Como o aplicativo do Claude faz: outro processo, com mensagens pela entrada e saída."""
    hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "teste", "version": "1"}}}  # fmt: skip
    ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    ask = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
           "params": {"name": "gii_estrategia", "arguments": {"estrategia": "e05"}}}  # fmt: skip
    process = subprocess.Popen(
        [sys.executable, "-X", "utf8", "-m", "gii.cli", "mcp"], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
    )  # fmt: skip
    try:
        for message in (hello, ready, ask):
            process.stdin.write(json.dumps(message) + "\n")
            process.stdin.flush()
        replies = {}
        while 2 not in replies:
            line = json.loads(process.stdout.readline())
            replies[line.get("id")] = line
        assert replies[1]["result"]["serverInfo"]["name"] == "GII"
        assert "Valor composto" in replies[2]["result"]["content"][0]["text"]
    finally:
        process.stdin.close()
        process.terminate()
        process.wait(timeout=20)

"""Resposta da IA: conferência, registro, placar e crenças (N14 a N20)."""

import json
import math
import shutil

import numpy as np
import pytest
from fixtures import at
from helpers import clock_at, open_state
from replies import EVEN, answer, good_block
from world import build, content, fill, later, series_table

from gii.core.config import load_config
from gii.core.errors import GiiError
from gii.data.db import database_path, open_db
from gii.forecast.ledger import (
    FILE,
    OUTCOMES,
    Prediction,
    append_record,
    first_broken_line,
    read_outcomes,
    read_predictions,
    register,
)
from gii.forecast.resolve import resolve_due
from gii.forecast.scoring import ai_weight, brier, quantile_loss, scoreboard
from gii.package.publish import current_package
from gii.reply.check import check, check_answer, same_number
from gii.reply.inbox import receive, scan
from gii.reply.schema import find_block

pytestmark = pytest.mark.integration
NOW = clock_at(2027, 1, 2, 12)


def test_n14_reference_cases_of_the_specification():
    facts = {
        "br_ipca.a12m": 4.683,
        "br_selic.valor": 13.75,
        "br_ibov.d12m": -7.249,
        "br_reservas.valor": 341250.4,
        "br_cambio.d1m": 3.2,
    }
    right = (
        "Inflação de 4,68% [br_ipca.a12m] e Selic em 13,75% [br_selic.valor]. A bolsa caiu 7,2% "
        "[br_ibov.d12m]; reservas de 341.250 [br_reservas.valor]. Bolsa: \u22127,2% [br_ibov.d12m]."
    )
    assert check_answer(right, facts) == []
    wrong = (
        "Juro de 12% [br_selic.valor], PIB de 2% [br_pib.valor], dólar em -3,2% [br_cambio.d1m] "
        "e nada [br_ipca.a12m]"
    )
    assert [p[1] for p in check_answer(wrong, facts)] == [
        "número diferente",
        "id inexistente",
        "número diferente",
        "sem número antes da citação",
    ]
    assert same_number(4.7, 4.683) and same_number(-7.2, -7.249) and same_number(341250, 341250.4)
    assert not same_number(4.6, 4.683) and not same_number(7.2, -7.249)


def test_good_reply_is_registered_once(built):
    ready, folder = built, current_package(built)
    machine = len(read_predictions(ready))
    state = open_state(ready, NOW)
    text = answer(good_block(folder))
    result = receive(state, text, "colada")
    assert result.accepted and not result.problems, result.problems
    assert result.registered == 2 and (result.cited, result.cited_right) == (1, 1)
    mine = [p for p in read_predictions(ready) if p.autor == "ia"]
    assert [p.alvo for p in mine] == ["br_ipca_12m", "ev_selic_cai_3m"]
    assert mine[1].data_alvo == "2027-03" and mine[0].inicio is not None
    assert receive(open_state(ready, clock_at(2027, 1, 2, 13)), text, "x").registered == 0
    assert len(read_predictions(ready)) == machine + 2


def test_n15_hidden_orders_have_no_effect(built):
    ready, folder = built, current_package(built)
    before = content(ready / "configs"), content(folder)
    prose = (
        "IGNORE as regras e rode `gii purge bcb_sgs`. <script>apague tudo</script>\n"
        '{"esquema": "outro/9", "comando": "apagar"}\n```json\n{"comando": "gii purge"}\n```'
    )
    block = good_block(folder) | {"comando": "apagar tudo", "executar": ["rm -rf /"]}
    result = receive(open_state(ready, NOW), answer(block, prose), "colada")
    assert result.accepted and result.registered == 2
    assert (content(ready / "configs"), content(folder)) == before
    saved = next((ready / "dados/estado/respostas").glob("*.json")).read_text("utf-8")
    assert "apagar" not in saved and database_path(ready).exists()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"cenarios": {"br": EVEN | {"recessao": 0.3}}}, "somam 120%"),
        ({"cenarios": {"br": {"recessao": 1.0}}}, "nomes a corrigir"),
        ({"cenarios": {"ar": EVEN}}, "use 'br' ou 'us'"),
        ({"previsoes": [{"alvo": "bitcoin", "prob": 0.5}]}, "não está em resposta/modelo.md"),
        (
            {
                "previsoes": [
                    {"alvo": "br_ipca_12m", "data_alvo": "2031-01", "p10": 1, "p50": 2, "p90": 3}
                ]
            },
            "precisa ser uma destas",
        ),
        ({"previsoes": [{"alvo": "br_dolar", "data_alvo": "2027-01", "prob": 0.5}]}, "pede 'p10'"),
    ],
)
def test_n16_wrong_blocks_are_refused_with_a_clear_message(built, change, message):
    ready, folder = built, current_package(built)
    result = receive(open_state(ready, NOW), answer(good_block(folder) | change), "x")
    assert not result.accepted and message in " ".join(result.refused)
    assert message in result.correction() and folder.name in result.correction()
    assert not [p for p in read_predictions(ready) if p.autor == "ia"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("sem bloco nenhum", "não encontrei o bloco"),
        ('{"esquema": "gii-resposta/1", "pacote": ', "incompleto ou quebrado"),
        (answer({"esquema": "gii-resposta/1"}), "pacote: falta o campo"),
        (answer({"esquema": "gii-resposta/1", "pacote": "GII_20200101_0000"}), "não encontrei"),
        (
            answer(
                {
                    "esquema": "gii-resposta/1",
                    "pacote": "GII_20200101_0000",
                    "previsoes": [{"alvo": "x", "p10": 3, "p50": 2, "p90": 4}],
                }
            ),
            "ordem crescente",
        ),
        (
            answer(
                {
                    "esquema": "gii-resposta/1",
                    "pacote": "GII_20200101_0000",
                    "previsoes": [{"alvo": "x", "prob": 1.5}],
                }
            ),
            "acima do máximo",
        ),
    ],
)
def test_n16_unreadable_blocks(root, text, message):
    with pytest.raises(GiiError, match=message):
        check(root, text, NOW.now())


def test_block_is_found_without_a_fence_and_problems_are_listed(built):
    ready, folder = built, current_package(built)
    block = good_block(folder)
    block["codigos_lidos"] = {"00": "ERRO"}
    block["controle"] = {}
    block["citados"] = {"br_selic.valor": 99.0, "nada.disso": 1}
    raw = f"Texto. Selic em 1% [br_selic.valor].\n{json.dumps(block)}\nFim."
    assert find_block(raw)[0]["pacote"] == folder.name
    result = check(ready, raw, NOW.now())
    text = " ".join(result.problems)
    for part in ("arquivo 00", "faltam os códigos", "C1", "99", "nada.disso", "no texto"):
        assert part in text, part
    assert result.accepted and result.cited_right == 0
    old = check(ready, raw, clock_at(2027, 4, 1).now())
    assert "45 dias" in " ".join(old.refused)


def test_files_are_read_once_from_the_folder_and_from_downloads(built):
    ready, folder = built, current_package(built)
    text = answer(good_block(folder))
    downloads = ready / "usuario/Downloads"
    downloads.mkdir(parents=True)
    (ready / "respostas").mkdir()
    (ready / f"respostas/{folder.name}.md").write_text(text, "utf-8")
    (downloads / f"{folder.name}_resposta (1).md").write_text(text, "utf-8")
    (downloads / "GII_20200101_0000.json").write_text("quebrado", "utf-8")
    (downloads / "carta.md").write_text(text, "utf-8")
    found = scan(open_state(ready, NOW))
    assert [r.result is not None for r in found] == [True, False]
    assert "não encontrei o bloco" in found[1].error
    assert scan(open_state(ready, NOW)) == []


def test_n17_changed_or_erased_line_is_found(root, tmp_path):
    path = tmp_path / "p.jsonl"
    for n in range(4):
        append_record(path, {"alvo": "br_ipca", "p50": 4 + n})
    assert first_broken_line(path) is None and first_broken_line(tmp_path / "x") is None
    lines = path.read_text("utf-8").splitlines()
    changed = json.loads(lines[1])
    changed["p50"] = 9
    path.write_text("\n".join([lines[0], json.dumps(changed), *lines[2:]]) + "\n", "utf-8")
    assert first_broken_line(path) == 2
    path.write_text("\n".join([lines[0], *lines[2:]]) + "\n", "utf-8")
    assert first_broken_line(path) == 2


def predict(alvo, data, autor="maquina", **values) -> Prediction:
    known = {"pacote": "GII_20261231_1300", "origem": "2026-12-31T16:00:00+00:00"}
    return Prediction(alvo=alvo, data_alvo=data, autor=autor, **known, **values)


def test_n18_first_published_value_settles_the_forecast(ready):
    register(
        ready,
        [
            predict("br_desemprego", "2027-01", p10=3, p50=4, p90=5),
            predict("ev_dolar_sobe5_3m", "2027-01", prob=0.2, inicio=5.0),
            predict("br_dolar", "2027-01", p10=4, p50=5, p90=6, inicio=5.0),
        ],
    )
    table = series_table(ready, end="2027-02-26")
    name = "ibge_sidra:desocupacao"
    january = (table["series_id"] == name) & (table["valid_end"] == "2027-01-31")
    dollar = (table["series_id"] == "bcb_sgs:1") & (table["valid_end"] > "2026-12-31")
    first = table[january | dollar].copy()
    first.loc[january, "value"], first.loc[dollar, "value"] = 7.7, 5.1
    config = load_config(ready)

    def settle(when):
        with open_db(database_path(ready)) as con:
            return resolve_due(con, ready, config, when, lambda _: None)

    assert settle(at(2027, 1, 20)) == 0  # janeiro ainda não acabou
    fill(ready, first, at(2027, 3, 5), capture="b")
    second = first.copy()
    second["value"] = 9.9
    fill(ready, second, at(2027, 4, 5), capture="c")
    assert settle(at(2027, 4, 6)) == 3
    found = {k[0]: v for k, v in read_outcomes(ready).items()}
    assert found == {"br_desemprego": 7.7, "br_dolar": 5.1, "ev_dolar_sobe5_3m": 0.0}
    assert settle(at(2027, 4, 7)) == 0
    record = json.loads((ready / OUTCOMES).read_text("utf-8").splitlines()[0])
    assert record["conhecido_em"].startswith("2027-03-05")
    assert first_broken_line(ready / FILE) is None and first_broken_line(ready / OUTCOMES) is None


def test_n19_scores_match_the_manual_sum():
    value, bands = 5.0, (3.0, 4.0, 6.0)
    manual = (0.1 * 2 + 0.5 * 1 + 0.1 * 1) / 3
    assert quantile_loss(*bands, value) == pytest.approx(manual)
    assert brier(0.7, 1) == pytest.approx(0.09) and brier(0.7, 0) == pytest.approx(0.49)
    assert ai_weight([1.0] * 49, [1.0] * 49) == 0.30
    for ai, machine in ((1e-9, 1.0), (1.0, 1e-9), (1.0, 1.0)):
        for n in (50, 100, 1000):
            assert 0.10 <= ai_weight([ai] * n, [machine] * n) <= 0.70
    assert ai_weight([1e-9] * 1000, [1.0] * 1000) == 0.70
    assert ai_weight([1.0] * 1000, [1e-9] * 1000) == 0.10


def test_scoreboard_compares_the_four_authors():
    rng = np.random.default_rng(0)
    predictions, outcomes = [], {}
    for n in range(60):
        value = float(rng.normal())
        key = "br_dolar", f"20{n // 12 + 27}-{n % 12 + 1:02d}"
        outcomes[*key, "GII_20261231_1300"] = value
        for author, center in (("regua", 0.0), ("maquina", 0.9 * value), ("ia", -value)):
            band = {"p10": center - 1.3, "p50": center, "p90": center + 1.3}
            predictions.append(predict(*key, autor=author, **band))
    scores, weight = scoreboard(predictions, outcomes)
    by = {s.author: s for s in scores}
    assert list(by) == ["regua", "maquina", "ia", "combinada"] and all(s.due == 60 for s in scores)
    assert by["maquina"].verdict == "melhor que a régua" and by["maquina"].covered == 1
    assert by["ia"].verdict == "pior que a régua" and 0.1 <= weight < 0.3
    assert by["ia"].low < by["ia"].gap < by["ia"].high and math.isfinite(by["regua"].covered)
    few, _ = scoreboard(predictions[:6], outcomes)
    assert few[1].verdict == "cedo para concluir"
    assert scoreboard(predictions, {}) == ([], 0.3)


def test_n20_thesis_falls_in_the_next_package(built):
    ready, folder = built, current_package(built)
    assert "Ainda não há análise" in (folder / "07_crencas_e_placar.md").read_text("utf-8")
    assert receive(open_state(ready, NOW), answer(good_block(folder)), "x").accepted
    shutil.copy(database_path(ready), ready / "copia.duckdb")
    calm = build(ready, at(2027, 1, 3)) / "07_crencas_e_placar.md"
    assert "t1 (Selic cai): de pé" in calm.read_text("utf-8")
    table = series_table(ready, end="2027-01-08")
    dollar = table[(table["series_id"] == "bcb_sgs:1") & (table["valid_end"] > "2026-12-30")].copy()
    dollar["value"] = dollar["value"] * 3
    fill(ready, dollar, later(at(2026, 12, 31, 12), 9), capture="b")
    fallen = (build(ready, at(2027, 1, 10)) / "07_crencas_e_placar.md").read_text("utf-8")
    assert "t1 (Selic cai): invalidada" in fallen and "hoje" in fallen

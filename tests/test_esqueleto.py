"""Confere o kit inicial. Os testes do programa entram a partir da etapa E0."""

from pathlib import Path

import yaml

import gii

ROOT = Path(__file__).resolve().parents[1]
SOURCES = yaml.safe_load((ROOT / "configs/fontes.yaml").read_text("utf-8"))["fontes"]


def test_package_is_installed():
    assert gii.__version__


def test_every_config_file_opens():
    for path in sorted((ROOT / "configs").glob("*.yaml")):
        assert yaml.safe_load(path.read_text("utf-8")), path.name


def test_every_source_shows_its_terms():
    for source in SOURCES:
        assert source["termos_url"].startswith("https://"), source["id"]


def test_blocked_sources_have_no_connector_data():
    for source in SOURCES:
        if source["situacao"] == "bloqueada":
            assert "acesso" not in source and source["motivo"], source["id"]
        elif source["situacao"] == "manual":
            assert "acesso" not in source and source["leitura_dos_termos"], source["id"]
        else:
            assert source["frequencia"] in ("diaria", "semanal", "mensal"), source["id"]
            assert source["redistribuicao"] in ("livre", "proibida", "nao_informada"), source["id"]
            assert source["uso_historico"] in ("nenhum", "mercado", "vintages"), source["id"]
            assert source["atribuicao"], source["id"]

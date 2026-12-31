import re

import pytest

from gii.core.config import load_config, load_env
from gii.core.errors import ConfigError


def edit(root, name, old, new):
    path = root / "configs" / name
    text = path.read_text("utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), "utf-8")


def test_repository_files_are_valid(root):
    config = load_config(root)
    assert config.app.interface.fuso == "America/Sao_Paulo"
    assert {s.situacao for s in config.sources.fontes} == {
        "ativa",
        "manual",
        "bloqueada",
    }


@pytest.mark.parametrize(
    ("name", "old", "new", "expected"),
    [
        ("app.yaml", "limite_disco_gb", "limite_disko_gb", "captura.limite_disko_gb"),
        ("app.yaml", "fuso: America/Sao_Paulo, ", "", "interface.fuso"),
        ("app.yaml", "America/Sao_Paulo", "America/Sampa", "interface.fuso"),
        ("app.yaml", "avisar_em_pct: 80", "avisar_em_pct: 180", "no máximo 100"),
        ("fontes.yaml", "    frequencia: diaria", "    frequencia: diario", "[bcb_sgs].frequencia"),
        ("fontes.yaml", "    nome: Banco", "    nomi: Banco", "[bcb_sgs].nomi"),
        ("fontes.yaml", "    situacao: ativa", "    situacao: ligada", "[bcb_sgs].situacao"),
        ("fontes.yaml", "    situacao: ativa\n", "", "[bcb_sgs].situacao"),
        ("fontes.yaml", "id: bcb_focus", "id: bcb_sgs", "fonte repetida: bcb_sgs"),
        ("indicadores.yaml", "id: br_ipca15", "id: br_ipca", "indicador repetido: br_ipca"),
        ("indicadores.yaml", "bloco: br_juros", "bloco: br_jurus", "bloco desconhecido: br_jurus"),
        ("alvos.yaml", "regra: acima", "regra: maior", "eventos[ev_ipca_acima_teto_12m].regra"),
        ("cenarios.yaml", "pct: 30}", "pct: 30, pontos: 1}", "choques[petroleo_mais30]"),
        ("alvos.yaml", "versao: 1", "versao: [", "formato YAML"),
    ],
)
def test_wrong_field_message_names_file_and_field(root, name, old, new, expected):
    edit(root, name, old, new)
    with pytest.raises(ConfigError) as caught:
        load_config(root)
    assert f"configs/{name}" in str(caught.value)
    assert expected in str(caught.value)
    assert not re.search(r"(?i)field required|extra inputs|should be", str(caught.value))


def test_missing_or_empty_file(root):
    (root / "configs/app.yaml").write_text("", "utf-8")
    with pytest.raises(ConfigError, match="vazio"):
        load_config(root)
    (root / "configs/app.yaml").unlink()
    with pytest.raises(ConfigError, match="não encontrado"):
        load_config(root)


def test_env_is_optional_and_never_shows_keys(root):
    assert load_env(root).secrets == ()
    (root / ".env").write_text(
        "GII_BACKUP_DIR=D:\\novo\\backup\nCONTATO_SEC=segredo-$HOME-123\nMASSIVE_API_KEY=antiga\n",
        "utf-8-sig",  # o Bloco de Notas grava assim
    )
    env = load_env(root)
    assert env.backup_dir == "D:\\novo\\backup"
    assert env.keys == {"CONTATO_SEC": "segredo-$HOME-123"}
    assert "antiga" in env.secrets and env.problems == ()  # chave da versão 0.2.0
    assert "segredo" not in repr(env)


@pytest.mark.parametrize(
    "line",
    [r"C:\temp\Ana Luiza\novo", r'"C:\temp\Ana Luiza\novo"', r"  C:\temp\Ana Luiza\novo  "],
)
def test_windows_backup_path_is_read_as_written(root, line):
    (root / ".env").write_text(f"GII_BACKUP_DIR=\nGII_BACKUP_DIR={line}\n", "utf-8")
    assert load_env(root).backup_dir == r"C:\temp\Ana Luiza\novo"


def test_key_pasted_in_the_wrong_place_is_treated_as_secret(root):
    (root / ".env").write_text("chave-solta-987\nCONTATO_SECN=trocada-654\n", "utf-8")
    env = load_env(root)
    assert {"chave-solta-987", "trocada-654"} <= set(env.secrets)
    assert len(env.problems) == 1
    assert "987" not in env.problems[0] and "654" not in env.problems[0]


def test_env_in_other_encoding_has_a_clear_message(root):
    (root / ".env").write_bytes("CONTATO_SEC=abcdef".encode("utf-16"))
    with pytest.raises(ConfigError, match="UTF-8"):
        load_env(root)


def test_settings_of_the_old_version_still_open(root):
    """O instalador mantém o app.yaml do usuário, que tem campos da 0.2.0 (N43)."""
    path = root / "configs/app.yaml"
    old = "boletim: {incluir_carteira: true}\nprecos: {acompanhar: [SPY.US], dias_por_rotina: 30}\n"
    path.write_text(path.read_text("utf-8") + old, "utf-8")
    assert load_config(root).app.pacote.tokens_nivel_1 == 30_000

"""A extensão de um clique para o aplicativo do Claude (.mcpb). Só aponta para o GII instalado."""

import io
import json
import sys
import zipfile
from pathlib import Path

import gii

FILE = "GII.mcpb"
LAUNCHER = '''"""Abre o servidor local do GII, que fica na pasta do programa."""

from gii.cli import app

if __name__ == "__main__":
    app(["mcp"])
'''


def manifest(root: Path, python: str) -> dict:
    names = {
        "gii_resumo": "Lê o último pacote",
        "gii_buscar": "Procura indicadores",
        "gii_serie": "História de um indicador",
        "gii_previsoes": "Previsões com faixa",
        "gii_cenarios": "Cenários e efeitos",
        "gii_e_se": "Efeito de um choque",
        "gii_ativos": "Lista de ativos",
        "gii_ficha": "Ficha de um papel",
        "gii_estrategia": "Evidência de uma estratégia",
        "gii_responder": "Registra a análise",
        "gii_atualizar": "Atualiza os dados e monta outro pacote",
    }
    return {
        "manifest_version": "0.3",
        "name": "gii",
        "display_name": "GII",
        "version": gii.__version__.partition("a")[0],
        "description": "Dados econômicos e de mercado calculados no seu computador, para o Claude interpretar.",
        "author": {"name": "Projeto GII"},
        "server": {
            "type": "python",
            "entry_point": "server/main.py",
            "mcp_config": {
                "command": python,
                "args": ["-X", "utf8", "-m", "gii.cli", "mcp"],
                "env": {"GII_ROOT": str(root), "PYTHONNOUSERSITE": "1"},
            },
        },
        "tools": [{"name": n, "description": d} for n, d in names.items()],
        "compatibility": {"platforms": ["win32", "darwin", "linux"]},
    }


def build_bundle(root: Path, python: str | None = None) -> bytes:
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        text = json.dumps(manifest(root, python or sys.executable), ensure_ascii=False, indent=2)
        archive.writestr("manifest.json", text)
        archive.writestr("server/main.py", LAUNCHER)
    return target.getvalue()

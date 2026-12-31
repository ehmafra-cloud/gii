"""Roda todas as verificações do GII e junta o resultado em logs/teste_completo.txt.

Uso no Windows: testar_tudo.bat. As etapas com internet só usam fontes que você já aceitou.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = (
    ("Estilo do código", ["-m", "ruff", "check", "."]),
    ("Formato do código", ["-m", "ruff", "format", "--check", "."]),
    ("Testes automáticos de todas as etapas", ["-m", "pytest", "-q", "-n", "auto", "--cov"]),
    ("Atualização e pacote com as fontes que você aceitou", ["-m", "gii.cli", "run"]),
    ("Fontes reais", ["-m", "pytest", "-q", "-rs", "-m", "live", "-o", "addopts="]),
    ("Conferência de cada etapa com os seus dados", ["-m", "gii.cli", "verify"]),
)


def main() -> int:
    from gii.core.config import load_env
    from gii.core.redact import redact

    secrets = load_env(ROOT).secrets
    target = ROOT / "logs" / "teste_completo.txt"
    target.parent.mkdir(exist_ok=True)
    results = []
    with target.open("w", encoding="utf-8") as report:

        def write(text: str) -> None:
            clean = redact(text, secrets)
            report.write(clean + "\n")
            report.flush()
            encoding = sys.stdout.encoding or "utf-8"
            print(clean.encode(encoding, "replace").decode(encoding), flush=True)

        for number, (name, command) in enumerate(STEPS, start=1):
            write(f"\n=== {number} de {len(STEPS)}: {name} ===")
            process = subprocess.Popen(
                [sys.executable, "-X", "utf8", *command],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
            )
            for line in process.stdout:
                write(line.rstrip())
            results.append((name, process.wait() == 0))
        write("\n=== RESUMO ===")
        for name, passed in results:
            write(f"{'OK     ' if passed else 'FALHOU '} {name}")
    print(f"\nRelatório: {target}")
    return 0 if all(passed for _, passed in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())

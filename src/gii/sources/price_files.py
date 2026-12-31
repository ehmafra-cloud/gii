"""Onde estão os arquivos de preço que o usuário baixou: B3 (COTAHIST) e Stooq.

O programa nunca acessa esses sites: só mostra o link e procura o arquivo pelo nome exato.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from gii.core.clock import to_local
from gii.core.config import Config, EnvSettings

_B3 = re.compile(r"COTAHIST_A(\d{4})(?: ?\(\d+\))?\.(?:ZIP|TXT)", re.IGNORECASE)
_US = re.compile(r"d_us_txt(?: ?\(\d+\))?\.zip", re.IGNORECASE)
STALE_DAYS = 10


@dataclass(frozen=True)
class PriceFiles:
    b3: dict[int, Path]  # ano -> arquivo mais recente
    us: Path | None

    def signature(self) -> tuple:
        """Muda quando um arquivo é trocado: serve para saber se é preciso reler."""
        paths = [*(self.b3[year] for year in sorted(self.b3)), *([self.us] if self.us else [])]
        return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths)


def price_folders(config: Config, env: EnvSettings) -> list[Path]:
    """A pasta escolhida e a Downloads do usuário."""
    return [Path(env.prices_dir or config.app.arquivos.pasta), Path.home() / "Downloads"]


def find_files(folders: list[Path]) -> PriceFiles:
    """Procura só pelos nomes exatos. Outros arquivos das pastas não são abertos nem listados."""
    b3: dict[int, Path] = {}
    us: list[Path] = []
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in folder.iterdir():
            if (match := _B3.fullmatch(path.name)) and path.is_file():
                year = int(match[1])
                current = b3.get(year)
                if current is None or path.stat().st_mtime_ns > current.stat().st_mtime_ns:
                    b3[year] = path
            elif _US.fullmatch(path.name) and path.is_file():
                us.append(path)
    return PriceFiles(b3, max(us, key=lambda p: p.stat().st_mtime_ns, default=None))


FIRST_YEAR = 2008  # de onde os links começam: cobre a crise de 2008 e dá 18 anos de teste


def wanted_years(now: datetime) -> list[int]:
    """Anos com link na tela, do mais novo ao mais antigo."""
    return list(range(to_local(now).year, FIRST_YEAR - 1, -1))


def missing_years(config: Config, env: EnvSettings, now: datetime) -> list[int]:
    """O que vale baixar agora: o ano atual, se faltar ou estiver velho, e o anterior."""
    files = find_files(price_folders(config, env)).b3
    today = to_local(now)
    need = [y for y in (today.year - 1,) if y not in files]
    current = files.get(today.year)
    first_days = today.month == 1 and today.day <= 5  # o arquivo do ano novo ainda não existe
    if current is None:
        return need if first_days else [today.year, *need]
    age = today.timestamp() - current.stat().st_mtime
    return [today.year, *need] if age > STALE_DAYS * 86400 else need

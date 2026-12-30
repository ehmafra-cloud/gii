"""Leitura dos arquivos de preço que o usuário baixou: B3 (COTAHIST) e Stooq.

O programa nunca acessa esses sites. Os preços ficam só na memória: nada daqui é gravado.
"""

import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from gii.core.config import Config, EnvSettings
from gii.core.errors import GiiError

_B3 = re.compile(r"COTAHIST_A(\d{4})(?: ?\(\d+\))?\.(?:ZIP|TXT)", re.IGNORECASE)
_US = re.compile(r"d_us_txt(?: ?\(\d+\))?\.zip", re.IGNORECASE)
_SPOT = b"010"  # mercado à vista
_US_COLUMNS = ["<TICKER>", "<PER>", "<DATE>", "<CLOSE>"]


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


def _series(points: dict[date, float]) -> pd.Series:
    days = sorted(points)
    return pd.Series([points[d] for d in days], index=pd.DatetimeIndex(days), dtype="float64")


def _damaged(path: Path, detail: str) -> GiiError:
    return GiiError(
        f"não consegui ler {path.name}: {detail}",
        "O download pode ter parado no meio. Apague o arquivo e baixe de novo.",
    )


def read_b3(path: Path, tickers: set[str]) -> dict[str, dict[date, float]]:
    """Fechamentos do mercado à vista, sem ajuste. Posições do layout oficial da B3 (2020)."""
    wanted = {ticker.encode("ascii").ljust(12): ticker for ticker in tickers}
    found: dict[str, dict[date, float]] = {ticker: {} for ticker in tickers}
    try:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                names = [n for n in archive.namelist() if n.upper().endswith(".TXT")]
                if len(names) != 1:
                    raise _damaged(path, "esperava um arquivo TXT dentro dele")
                with archive.open(names[0]) as raw:
                    _scan_b3(path, io.BufferedReader(raw, 1 << 20), wanted, found)
        else:
            with path.open("rb") as raw:
                _scan_b3(path, raw, wanted, found)
    except (zipfile.BadZipFile, EOFError, OSError, ValueError) as exc:
        raise _damaged(path, "arquivo incompleto ou em outro formato") from exc
    return found


def _scan_b3(path: Path, lines, wanted: dict[bytes, str], found: dict) -> None:
    if not next(lines, b"").startswith(b"00COTAHIST"):
        raise _damaged(path, "o começo não é o de um arquivo da B3")
    ended = False
    for line in lines:
        ticker = wanted.get(line[12:24])
        if ticker is None or line[24:27] != _SPOT or line[:2] != b"01":
            ended = line[:2] == b"99" or (ended and not line.strip())
            continue
        day = date(int(line[2:6]), int(line[6:8]), int(line[8:10]))
        price = int(line[108:121]) / 100 / int(line[210:217])  # preço por lote -> por unidade
        if price > 0:
            found[ticker][day] = price
    if not ended:
        raise _damaged(path, "falta o final do arquivo")


def read_us(path: Path, tickers: set[str]) -> dict[str, dict[date, float]]:
    """Fechamentos do Stooq: um arquivo por ativo dentro do ZIP."""
    found: dict[str, dict[date, float]] = {ticker: {} for ticker in tickers}
    wanted = {f"{ticker.lower().replace('.', '-')}.us.txt": ticker for ticker in tickers}
    try:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                ticker = wanted.get(name.rpartition("/")[2].lower())
                if ticker is None or archive.getinfo(name).file_size == 0:
                    continue
                with archive.open(name) as raw:
                    data = pd.read_csv(raw, dtype={"<DATE>": "str"})
                missing = [c for c in _US_COLUMNS if c not in data]
                if missing:
                    raise _damaged(path, f"faltam colunas: {', '.join(missing)}")
                data = data[(data["<PER>"] == "D") & (data["<CLOSE>"] > 0)]
                days = pd.to_datetime(data["<DATE>"], format="%Y%m%d")
                found[ticker] = {
                    d.date(): float(v) for d, v in zip(days, data["<CLOSE>"], strict=True)
                }
    except (zipfile.BadZipFile, EOFError, OSError, ValueError) as exc:
        raise _damaged(path, "arquivo incompleto ou em outro formato") from exc
    return found


@dataclass(frozen=True)
class History:
    series: dict[str, pd.Series]  # código com mercado ('PETR4.SA') -> fechamentos
    problems: list[str]  # arquivos que não puderam ser lidos


def load_history(files: PriceFiles, instruments: set[str]) -> History:
    """Lê só os ativos pedidos. Arquivo com defeito vira aviso e não impede os outros."""
    problems: list[str] = []
    points: dict[str, dict[date, float]] = {}

    def collect(reader, path: Path, suffix: str) -> None:
        tickers = {i.removesuffix(suffix) for i in instruments if i.endswith(suffix)}
        if not tickers:
            return
        try:
            for ticker, values in reader(path, tickers).items():
                points.setdefault(ticker + suffix, {}).update(values)
        except GiiError as exc:
            problems.append(f"{exc}. {exc.hint}")

    for year in sorted(files.b3):
        collect(read_b3, files.b3[year], ".SA")
    if files.us:
        collect(read_us, files.us, ".US")
    return History({i: _series(p) for i, p in points.items() if p}, problems)

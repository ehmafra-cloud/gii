"""Cache local dos arquivos da B3: um Parquet por ano, refeito quando o arquivo muda (N36)."""

import json
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from gii.core.logs import log_event
from gii.core.paths import inside
from gii.prices.b3 import read_b3_options, read_b3_year
from gii.sources.price_files import PriceFiles

FOLDER = "cache/precos"
VERSION = 1
OPTION_DAYS = 45
COLUMNS = ["date", "ticker", "isin", "spec", "bdi", "open", "high", "low", "close", "bid", "ask",
           "trades", "value", "rights"]  # fmt: skip


@dataclass(frozen=True)
class CacheReport:
    read: list[int]
    problems: dict[int, str]


def cache_folder(root: Path) -> Path:
    return inside(root, FOLDER)


def _stamp(path: Path) -> list:
    info = path.stat()
    return [VERSION, path.name, info.st_size, info.st_mtime_ns]


def _index(root: Path) -> dict:
    path = cache_folder(root) / "indice.json"
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def refresh(root: Path, files: PriceFiles, progress=lambda text: None) -> CacheReport:
    """Lê só os arquivos novos ou trocados. Arquivo com defeito não derruba os outros."""
    folder = cache_folder(root)
    folder.mkdir(parents=True, exist_ok=True)
    known, read, problems = _index(root), [], {}
    for year in sorted(files.b3):
        path = files.b3[year]
        target, stamp = folder / f"b3_{year}.parquet", _stamp(path)
        if known.get(str(year)) == stamp and target.is_file():
            continue
        progress(f"Preços da B3 de {year}")
        try:
            table = read_b3_year(path)[COLUMNS]
            _save(table, target)
            if year == max(files.b3):
                since = table["date"].max() - pd.Timedelta(days=OPTION_DAYS)
                _save(read_b3_options(path, f"{since:%Y%m%d}"), folder / "opcoes.parquet")
        except Exception as exc:  # arquivo cortado, trocado ou em uso
            log_event(logging.ERROR, "arquivo de preços não pôde ser lido", exc, resource=path.name)
            problems[year] = str(exc)
            continue
        known[str(year)] = stamp
        read.append(year)
        _save_index(folder, known)
    return CacheReport(read, problems)


def _save(table: pd.DataFrame, target: Path) -> None:
    temporary = target.with_suffix(".tmp")
    table.to_parquet(temporary, index=False, compression="zstd")
    temporary.replace(target)


def _save_index(folder: Path, known: dict) -> None:
    temporary = folder / "indice.tmp"
    temporary.write_text(json.dumps(known, sort_keys=True), "utf-8")
    temporary.replace(folder / "indice.json")


def cached_years(root: Path) -> list[int]:
    return sorted(int(p.stem[3:]) for p in cache_folder(root).glob("b3_*.parquet"))


def load_year(root: Path, year: int) -> pd.DataFrame:
    return pd.read_parquet(cache_folder(root) / f"b3_{year}.parquet")


def load_options(root: Path) -> pd.DataFrame | None:
    path = cache_folder(root) / "opcoes.parquet"
    return pd.read_parquet(path) if path.is_file() else None


def clear(root: Path) -> int:
    """Apaga todos os preços guardados. Os arquivos que o usuário baixou não são tocados."""
    folder = cache_folder(root)
    count = len(list(folder.glob("*.parquet"))) if folder.is_dir() else 0
    if folder.is_dir():
        shutil.rmtree(folder)
    return count

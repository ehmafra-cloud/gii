"""Um mundo inteiro de mentira: todas as séries do catálogo, direto no banco. Nada aqui é real."""

import re
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
from helpers import clock_at, open_state

from gii.core.config import load_config, load_env
from gii.data.db import database_path, ensure_schema, open_db, to_db
from gii.engine.run import build_package
from gii.features.derived import SERIES_NAME
from gii.package.publish import current_package

LEVELS = {  # começo do nome da série: (nível, tamanho do passo, é preço?)
    "bcb_sgs:1": (5.0, 0.008, True),
    "bcb_sgs:432": (12.0, 0.02, False),
    "bcb_sgs:4382": (9e6, 0.005, True),
    "fed_board:RIFL": (3.5, 0.04, False),
    "philly_rtdsm:ruc": (5.0, 0.1, False),
}
FREQUENCY = {"bcb_sgs:4382": "mensal", "bcb_sgs:433": "mensal", "bcb_sgs:1": "diaria"}


def _dates(frequency: str, end: pd.Timestamp, years: int) -> pd.DatetimeIndex:
    start = end - pd.DateOffset(years=years)
    if frequency == "diaria":
        return pd.bdate_range(start, end)
    if frequency == "semanal":
        return pd.date_range(start, end, freq="W-TUE")
    if frequency == "trimestral":
        return pd.date_range(start, end - pd.Timedelta(days=62), freq="QE")
    return pd.date_range(start, end - pd.Timedelta(days=12), freq="ME")


def _walk(rng, size: int, name: str, kind: str) -> np.ndarray:
    level, step, price = next(
        (v for k, v in LEVELS.items() if name == k or (k[-1] in "Lc" and name.startswith(k))),
        (100.0, 0.01, True) if kind in ("indice", "preco") else (4.0, 0.05, False),
    )
    if kind == "taxa_mensal" and not price:
        return 0.35 + 0.25 * np.sin(np.arange(size) * np.pi / 6) + rng.normal(0, 0.12, size)
    noise = rng.normal(0, step, size)
    if price:
        return level * np.exp(np.cumsum(noise + step / 10))
    values = np.empty(size)
    values[0] = level
    for t in range(1, size):
        values[t] = values[t - 1] + 0.02 * (level - values[t - 1]) + noise[t]
    return np.maximum(values, 0.1)


def series_table(root, end: str = "2026-12-30", years: int = 22, seed: int = 7) -> pd.DataFrame:
    """Linhas de `observations`, menos as datas de captura."""
    catalog = load_config(root).indicators
    last = pd.Timestamp(end)
    kinds: dict[str, tuple[str, str]] = {}
    for item in catalog.indicadores:
        for name in [item.serie] if item.serie else SERIES_NAME.findall(item.conta):
            kinds.setdefault(name, (item.freq, "indice" if "variacao" in item.conta else item.tipo))
    kinds["bcb_sgs:433"] = ("mensal", "taxa_mensal")
    kinds["bcb_sgs:4382"] = ("mensal", "preco")
    kinds["bcb_sgs:1"] = ("diaria", "preco")
    parts = []

    def add(name: str, dates: pd.DatetimeIndex, values: np.ndarray) -> None:
        parts.append(pd.DataFrame({"series_id": name, "valid_end": dates, "value": values}))

    for name, (frequency, kind) in sorted(kinds.items()):
        rng = np.random.default_rng([seed, *name.encode()])
        dates = _dates(frequency, last, years)
        add(name, dates, _walk(rng, len(dates), name, kind))
    rng = np.random.default_rng(seed)
    days = _dates("diaria", last, years)
    for slug, level in (("tesouro-prefixado", 12.0), ("tesouro-ipca+", 6.0)):
        rate = level + _walk(rng, len(days), "x", "taxa") - 4.0
        for year in range(last.year - years + 1, last.year + 25):
            maturity = pd.Timestamp(year, 1, 1)
            alive = days[(days < maturity) & (days > maturity - pd.DateOffset(years=20))]
            spread = 0.08 * ((maturity - alive).days / 365.25)
            base = pd.Series(rate, index=days)[alive].to_numpy()
            add(f"tesouro_direto:{slug}:{maturity:%Y-%m-%d}:taxa_compra", alive, base + spread)
    surveys = pd.bdate_range(last - pd.DateOffset(years=min(years, 12)), last, freq="W-FRI")
    centers = {
        "ipca": 4.0,
        "pib-total": 2.0,
        "selic": 11.0,
        "cambio": 5.5,
        "resultado-primario": -0.5,
        "divida-bruta-do-governo-geral": 80.0,
        "taxa-de-desocupacao": 6.0,
        "conta-corrente": -40.0,
    }
    for name, center in centers.items():
        for year in range(surveys[0].year, last.year + 5):
            dates = surveys[(surveys.year <= year) & (surveys.year >= year - 4)]
            values = center + rng.normal(0, 0.03, len(dates)).cumsum()
            if len(dates):
                add(f"bcb_focus:{name}:{year}:mediana", dates, values)
    for month in pd.date_range(surveys[0], last + pd.DateOffset(months=24), freq="ME"):
        dates = surveys[(surveys <= month) & (surveys > month - pd.DateOffset(months=24))]
        if len(dates):
            values = 0.33 + rng.normal(0, 0.01, len(dates)).cumsum() / 3
            add(f"bcb_focus:ipca:m:{month:%Y-%m}:mediana", dates, values)
    for year in range(surveys[0].year, last.year + 3):
        for meeting in range(1, 9):
            dates = surveys[(surveys.year <= year) & (surveys.year >= year - 2)]
            if len(dates):
                values = 11 + rng.normal(0, 0.03, len(dates)).cumsum()
                add(f"bcb_focus:selic:r:{year}-r{meeting}:mediana", dates, values)
    weeks = _dates("semanal", last, years)
    codes = {c for i in catalog.indicadores for c in re.findall(r'cot\("(\w+)"\)', i.conta)}
    for code in sorted(codes):
        add(f"cftc_cot:{code}:total", weeks, np.full(len(weeks), 1000.0))
        net = 1000 * np.tanh(_walk(rng, len(weeks), "x", "taxa") - 4)
        add(f"cftc_cot:{code}:alavancados", weeks, net)
    return pd.concat(parts, ignore_index=True)


def fill(root, table: pd.DataFrame, when: datetime, capture: str = "a") -> None:
    """Grava como se cada fonte tivesse sido capturada em `when`."""
    path = database_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = table.copy()
    frame["valid_start"] = frame["valid_end"]
    frame["source"] = frame["series_id"].str.partition(":")[0]
    stamp = f"{when:%Y%m%dT%H%M%S%fZ}"
    frame["capture_id"] = frame["source"] + f"/{capture}/{stamp}"
    with open_db(path) as con:
        ensure_schema(con)
        con.register("rows_in", frame)
        con.execute(
            "INSERT INTO series SELECT DISTINCT series_id, source, series_id, 'x', NULL, 'mensal' "
            "FROM rows_in ON CONFLICT DO NOTHING"
        )
        con.execute(
            "INSERT INTO captures SELECT DISTINCT capture_id, source, $c, $at, 1, 1, NULL "
            "FROM rows_in",
            {"c": capture, "at": to_db(when)},
        )
        con.execute(
            "INSERT INTO observations SELECT series_id, CAST(valid_start AS DATE), "
            "CAST(valid_end AS DATE), value, $at, NULL, capture_id FROM rows_in",
            {"at": to_db(when)},
        )
        con.unregister("rows_in")


def later(when: datetime, days: int) -> datetime:
    return when + timedelta(days=days)


CAPTURE = datetime(2026, 12, 31, 12, tzinfo=UTC)
KNOWN = datetime(2026, 12, 31, 16, tzinfo=UTC)


def build(root, known=KNOWN, clock=None):
    """Monta um pacote e devolve a pasta dele."""
    state = open_state(root, clock or clock_at(2027, 1, 2))
    result = build_package(state, load_config(root), load_env(root), known)
    assert result.status == "ok", result.message
    return current_package(root)


def content(folder) -> dict[str, bytes]:
    return {
        str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()
    }

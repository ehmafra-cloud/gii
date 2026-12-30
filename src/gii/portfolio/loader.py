"""Arquivo da carteira: leitura do CSV e versões guardadas em dados/carteira/ (E6)."""

import csv
import difflib
import hashlib
import io
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from gii.core.errors import GiiError
from gii.core.paths import inside
from gii.data.state import State

FOLDER = "dados/carteira"
REQUIRED = ("ticker", "quantidade", "moeda", "classe")
OPTIONAL = ("setor", "custo_medio", "corretora", "valor_atual", "data_valor")
COLUMNS = (*REQUIRED, *OPTIONAL)
EXCHANGE = ("acao", "etf", "fii", "bdr")  # negociados em bolsa
CLASSES = (*EXCHANGE, "tesouro", "renda_fixa", "fundo", "caixa", "outro")
MAX_BYTES = 1_000_000
_SUFFIX = {"BRL": ".SA", "USD": ".US"}


@dataclass(frozen=True)
class Position:
    ticker: str
    quantity: float
    currency: str
    asset_class: str
    sector: str = ""
    average_cost: float | None = None
    broker: str = ""
    value: float | None = None  # valor total informado, na moeda da posição
    value_date: date | None = None

    @property
    def instrument_id(self) -> str | None:
        """Código com o mercado: PETR4.SA, SPY.US. Só para o que é negociado em bolsa."""
        if self.asset_class not in EXCHANGE:
            return None
        return self.ticker + _SUFFIX[self.currency]


class PortfolioError(GiiError):
    """Um ou mais erros no arquivo, cada um com linha, coluna e correção sugerida."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems), "Corrija o arquivo e envie de novo.")
        self.problems = problems


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[\s-]+", "_", text.strip().lower())


def parse_number(text: str) -> float:
    """Aceita '1.234,56', '31,20', '31.20' e '100'. Recusa '1.234', que pode ser dois números."""
    clean = text.strip().replace("R$", "").replace("US$", "").replace("\xa0", "").replace(" ", "")
    if "," in clean and "." in clean:
        if clean.rfind(",") < clean.rfind("."):
            clean = clean.replace(",", "")
        else:
            clean = clean.replace(".", "").replace(",", ".")
    elif "," in clean:
        clean = clean.replace(",", ".")
    elif re.fullmatch(r"-?[1-9]\d{0,2}\.\d{3}", clean):
        whole = clean.replace(".", "")
        raise ValueError(f"escreva {whole} ou {clean.replace('.', ',')}, para não haver dúvida")
    if not re.fullmatch(r"-?\d+(\.\d+)?", clean):
        raise ValueError("escreva só o número, como 1234,56")
    return float(clean)


def parse_day(text: str) -> date:
    text = text.strip()
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, pattern).date()  # noqa: DTZ007
        except ValueError:
            continue
    raise ValueError("escreva a data como 2027-01-15 ou 15/01/2027")


def parse_portfolio(content: bytes, today: date) -> list[Position]:
    """Lê o CSV. Junta todos os erros, para corrigir de uma vez."""
    if len(content) > MAX_BYTES:
        raise PortfolioError(["o arquivo é grande demais para uma carteira"])
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    first = text.partition("\n")[0]
    separator = ";" if first.count(";") >= first.count(",") else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=separator))
    if not rows or not any(cell.strip() for cell in rows[0]):
        raise PortfolioError(["o arquivo está vazio"])

    header = [_plain(cell) for cell in rows[0]]
    while header and not header[-1]:
        header.pop()
    problems = []
    for name in header:
        if name not in COLUMNS:
            close = difflib.get_close_matches(name, COLUMNS, n=1)
            tip = f"; seria '{close[0]}'?" if close else f". Use: {', '.join(COLUMNS)}"
            problems.append(f"linha 1: coluna desconhecida '{name}'{tip}")
        elif header.count(name) > 1:
            problems.append(f"linha 1: a coluna '{name}' aparece mais de uma vez")
    problems += [f"linha 1: falta a coluna '{n}'" for n in REQUIRED if n not in header]
    if problems:
        raise PortfolioError(list(dict.fromkeys(problems)))

    positions = []
    for number, cells in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in cells):
            continue
        if len([c for c in cells[len(header) :] if c.strip()]):
            problems.append(
                f"linha {number}: há mais valores do que colunas. Número com vírgula em arquivo "
                "separado por vírgula precisa de aspas"
            )
            continue
        row = dict(zip(header, [c.strip() for c in cells], strict=False))
        position = _parse_row(row, number, today, problems)
        if position:
            positions.append(position)
    if problems:
        raise PortfolioError(problems)
    if not positions:
        raise PortfolioError(["o arquivo não tem nenhuma posição"])
    return positions


def _parse_row(row: dict, number: int, today: date, problems: list[str]) -> Position | None:
    before = len(problems)

    def fail(column: str, detail: str) -> None:
        problems.append(f"linha {number}, coluna '{column}': {detail}")

    def read(column: str, parser):
        text = row.get(column, "")
        if not text:
            return None
        try:
            return parser(text)
        except ValueError as exc:
            fail(column, f"'{text}' não serve; {exc}")
            return None

    for column in REQUIRED:
        if not row.get(column):
            fail(column, "está vazia")
    asset_class = _plain(row.get("classe", ""))
    if asset_class and asset_class not in CLASSES:
        close = difflib.get_close_matches(asset_class, CLASSES, n=1)
        fail("classe", f"'{row['classe']}' não existe; use {close[0] if close else CLASSES}")
    currency = row.get("moeda", "").upper()
    if currency and currency not in _SUFFIX:
        fail("moeda", f"'{row['moeda']}' não serve; use BRL ou USD")
    quantity = read("quantidade", parse_number)
    if quantity is not None and quantity <= 0:
        fail("quantidade", "precisa ser maior que zero")
    cost = read("custo_medio", parse_number)
    value = read("valor_atual", parse_number)
    if value is not None and value < 0:
        fail("valor_atual", "não pode ser negativo")
    day = read("data_valor", parse_day)
    if day and day > today:
        fail("data_valor", "está no futuro")
    if bool(row.get("valor_atual")) != bool(row.get("data_valor")):
        empty = "data_valor" if row.get("valor_atual") else "valor_atual"
        fail(empty, "valor_atual e data_valor vão sempre juntas")
    ticker = re.sub(r"\s+", " ", row.get("ticker", ""))
    if asset_class in EXCHANGE:
        ticker = re.sub(r"\.(SA|US)$", "", ticker.upper())
        if ticker and not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,11}", ticker):
            fail("ticker", f"'{ticker}' não parece um código de bolsa, como PETR4 ou SPY")
    if len(problems) > before:
        return None
    return Position(
        ticker=ticker,
        quantity=quantity,
        currency=currency,
        asset_class=asset_class,
        sector=row.get("setor", ""),
        average_cost=cost,
        broker=row.get("corretora", ""),
        value=value,
        value_date=day,
    )


def build_csv(rows: list[dict]) -> bytes:
    """CSV no formato que o Excel brasileiro abre: ponto e vírgula e vírgula decimal."""
    target = io.StringIO()
    writer = csv.writer(target, delimiter=";", lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for row in rows:
        cells = [_cell(row.get(name)) for name in COLUMNS]
        if any(cells):
            writer.writerow(cells)
    return target.getvalue().encode("utf-8-sig")


def _cell(value) -> str:
    if value is None or value != value:  # célula vazia da tabela vem como NaN
        return ""
    if isinstance(value, float):
        return f"{value:.10f}".rstrip("0").rstrip(".").replace(".", ",")
    return value.isoformat() if isinstance(value, date) else str(value).strip()


def to_rows(positions: list[Position]) -> list[dict]:
    return [
        {
            "ticker": p.ticker,
            "quantidade": p.quantity,
            "moeda": p.currency,
            "classe": p.asset_class,
            "setor": p.sector,
            "custo_medio": p.average_cost,
            "corretora": p.broker,
            "valor_atual": p.value,
            "data_valor": p.value_date,
        }
        for p in positions
    ]


EXAMPLE = build_csv(
    [
        {"ticker": "PETR4", "quantidade": 100.0, "moeda": "BRL", "classe": "acao"},
        {"ticker": "BOVA11", "quantidade": 20.0, "moeda": "BRL", "classe": "etf"},
        {"ticker": "Tesouro IPCA+ 2035", "quantidade": 1.5, "moeda": "BRL", "classe": "tesouro"},
        {
            "ticker": "CDB Banco X",
            "quantidade": 1.0,
            "moeda": "BRL",
            "classe": "renda_fixa",
            "valor_atual": 10500.0,
            "data_valor": date(2026, 12, 30),
        },
        {"ticker": "Conta corrente", "quantidade": 2500.0, "moeda": "BRL", "classe": "caixa"},
    ]
)


# ----------------------------------------------------------------------- versões


@dataclass(frozen=True)
class Version:
    name: str
    saved_at: datetime
    valid_from: date
    file: Path


def save_version(state: State, content: bytes, valid_from: date, today: date) -> Version:
    """Cada envio é uma versão nova. Nada é sobrescrito."""
    parse_portfolio(content, today)  # arquivo com erro não é guardado
    now = state.clock.now()
    folder = inside(state.root, FOLDER)
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(content).hexdigest()
    name = f"{now:%Y%m%dT%H%M%S%fZ}_{digest[:12]}"
    meta = {
        "saved_at": now.isoformat(timespec="microseconds"),
        "valid_from": valid_from.isoformat(),
        "sha256": digest,
        "file": f"{name}.csv",
        "run_id": state.run_id,
    }
    text = json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8")
    for target, data in ((folder / f"{name}.csv", content), (folder / f"{name}.json", text)):
        if target.exists():
            raise GiiError("já existe uma versão gravada neste instante", "Tente de novo.")
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_bytes(data)
        os.replace(temporary, target)
    return Version(name, now, valid_from, folder / f"{name}.csv")


def list_versions(root: Path) -> list[Version]:
    """Da mais antiga à mais nova, na ordem em que passam a valer."""
    found = []
    for path in sorted((root / FOLDER).glob("*.json")):
        meta = json.loads(path.read_text("utf-8"))
        file = path.with_name(meta["file"])
        if hashlib.sha256(file.read_bytes()).hexdigest() != meta["sha256"]:
            raise GiiError(
                f"a versão da carteira {path.stem} foi alterada depois de guardada",
                "Recupere a pasta dados/carteira do backup.",
            )
        found.append(
            Version(
                path.stem,
                datetime.fromisoformat(meta["saved_at"]),
                date.fromisoformat(meta["valid_from"]),
                file,
            )
        )
    return sorted(found, key=lambda v: (v.valid_from, v.saved_at))


def version_on(root: Path, day: date, saved_until: datetime | None = None) -> Version | None:
    """Versão válida no dia. `saved_until` limita ao que já tinha sido enviado (boletim)."""
    valid = [
        v
        for v in list_versions(root)
        if v.valid_from <= day and (saved_until is None or v.saved_at <= saved_until)
    ]
    return valid[-1] if valid else None


def read_version(version: Version) -> list[Position]:
    return parse_portfolio(version.file.read_bytes(), date.max)

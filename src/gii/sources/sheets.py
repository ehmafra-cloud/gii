"""Leitura de planilhas .xls e .xlsx, por nome de aba. Só valores: fórmula e macro não rodam."""

import io
from datetime import date, datetime, time

from python_calamine import CalamineError, CalamineWorkbook


def sheet_rows(content: bytes, name: str = "") -> list[list]:
    """Linhas da aba cujo nome contém `name`, sem olhar maiúsculas. Vazio: a primeira aba."""
    try:
        book = CalamineWorkbook.from_filelike(io.BytesIO(content))
        names = [n for n in book.sheet_names if name.lower() in n.lower()]
        if not names:
            raise ValueError(f"a planilha não tem a aba '{name}'")
        return book.get_sheet_by_name(names[0], load_merged_cells=False).to_python()
    except CalamineError as exc:
        raise ValueError("a planilha não pôde ser lida") from exc


def text_of(cell: object) -> str:
    """'1947:01' continua texto, 243.0 vira '243.0' e vazio vira ''."""
    if cell is None:
        return ""
    if isinstance(cell, float) and cell.is_integer() and abs(cell) < 1e15:
        return str(int(cell))
    return str(cell)


def day_of(cell: object) -> date | None:
    """Data da célula, quando ela é mesmo uma data."""
    if isinstance(cell, datetime):
        return cell.date()
    return cell if isinstance(cell, date) and not isinstance(cell, time) else None


def number_of(cell: object) -> float | None:
    if isinstance(cell, bool) or not isinstance(cell, (int, float)):
        return None
    return float(cell)

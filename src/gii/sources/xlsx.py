"""Leitura mínima de planilha .xlsx: a primeira aba, como textos. Dispensa outra dependência."""

import io
import re
import zipfile
from xml.etree import ElementTree

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
MAX_BYTES = 300_000_000  # descompactada: planilha maior que isto não é a esperada


def _column(reference: str) -> int:
    """'A1' é 0, 'B7' é 1, 'AA3' é 26."""
    number = 0
    for letter in re.match(r"[A-Z]+", reference)[0]:
        number = number * 26 + ord(letter) - 64
    return number - 1


def _text(element) -> str:
    return "".join(part.text or "" for part in element.iter(_MAIN + "t"))


def first_sheet(content: bytes) -> list[list[str]]:
    """Linhas da primeira aba. Célula vazia vira texto vazio."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        sheets = sorted(
            (n for n in archive.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
            key=lambda n: int(re.search(r"\d+", n.rpartition("/")[2])[0]),
        )
        if not sheets:
            raise ValueError("a planilha não tem nenhuma aba")
        if sum(archive.getinfo(n).file_size for n in archive.namelist()) > MAX_BYTES:
            raise ValueError("a planilha é grande demais")
        shared = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = [_text(item) for item in root.findall(_MAIN + "si")]
        rows = []
        with archive.open(sheets[0]) as sheet:
            for _, element in ElementTree.iterparse(sheet):
                if element.tag != _MAIN + "row":
                    continue
                cells: dict[int, str] = {}
                for position, cell in enumerate(element.findall(_MAIN + "c")):
                    column = _column(cell.get("r")) if cell.get("r") else position
                    kind, value = cell.get("t"), cell.find(_MAIN + "v")
                    if kind == "inlineStr":
                        cells[column] = _text(cell)
                    elif value is not None and value.text is not None:
                        cells[column] = shared[int(value.text)] if kind == "s" else value.text
                rows.append([cells.get(i, "") for i in range(max(cells, default=-1) + 1)])
                element.clear()
    return rows

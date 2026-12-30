"""Números e datas no formato brasileiro."""

import re
import unicodedata
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pandas as pd


def numbers(texts: pd.Series) -> pd.Series:
    """'1.234,56' e '0,45' viram 1234.56 e 0.45. Vazio vira ausente. Outro texto é erro."""
    clean = texts.astype("str").str.strip()
    comma = clean.str.contains(",", regex=False, na=False)
    fixed = clean.where(
        ~comma, clean.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    )
    empty = texts.isna() | clean.isin(["", "nan", "None", "-"])
    return pd.to_numeric(fixed.mask(empty), errors="raise").astype("float64")


def days(texts: pd.Series) -> pd.Series:
    """'01/11/2026' vira data. Data inválida é erro, nunca adivinhação."""
    return pd.to_datetime(texts.astype("str").str.strip(), format="%d/%m/%Y")


def month_end(starts: pd.Series) -> pd.Series:
    return starts + pd.offsets.MonthEnd(0)


def series_slug(text: str) -> str:
    """'Tesouro IPCA+ com Juros' vira 'tesouro-ipca+-com-juros'."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[\s.]+", "-", plain.lower().strip())


def query_value(url: str, name: str) -> str:
    """Parâmetro do endereço guardado no metadado."""
    return parse_qs(urlsplit(url).query).get(name, [""])[0]


def br_day(text: str) -> date:
    day, month, year = text.split("/")
    return date(int(year), int(month), int(day))

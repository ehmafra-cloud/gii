"""Arquivos de preço sintéticos, no formato da B3 e do Stooq. Nenhum preço é real."""

import zipfile
from datetime import date, timedelta
from pathlib import Path

BRAPI = "https://brapi.dev/api/quote/list"
US_HEADER = "<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>"


def b3_line(ticker, day: date, price: float, market="010", lot=1) -> str:
    """Uma linha de 245 posições, com cada campo na posição do layout oficial."""
    line = [" "] * 245

    def put(start: int, text: str) -> None:  # posição como no documento, a partir de 1
        line[start - 1 : start - 1 + len(text)] = text

    put(1, "01")
    put(3, f"{day:%Y%m%d}")
    put(11, "02")
    put(13, ticker.ljust(12))
    put(25, market)
    for start in (57, 70, 83, 96):  # abertura, máxima, mínima e média: diferentes de propósito
        put(start, f"{99999:013d}")
    put(109, f"{round(price * 100):013d}")
    put(211, f"{lot:07d}")
    return "".join(line)


def save_b3(folder: Path, year: int, lines: list[str], name=None, trailer=True) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    text = [f"00COTAHIST.{year}BOVESPA {year}1230".ljust(245), *lines]
    if trailer:
        text.append(f"99COTAHIST.{year}BOVESPA {year}1230".ljust(245))
    path = folder / (name or f"COTAHIST_A{year}.ZIP")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        content = "\r\n".join(text) + "\r\n"
        archive.writestr(f"COTAHIST_A{year}.TXT", content.encode("latin-1"))
    return path


def save_us(folder: Path, prices: dict[str, dict[date, float]]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "d_us_txt.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data/daily/us/nyse etfs/1/vazio.us.txt", "")
        for ticker, points in prices.items():
            rows = [
                f"{ticker}.US,D,{day:%Y%m%d},000000,1,1,1,{price},100,0"
                for day, price in points.items()
            ]
            name = f"data/daily/us/nyse etfs/1/{ticker.lower()}.us.txt"
            archive.writestr(name, "\r\n".join([US_HEADER, *rows]))
    return path


def weekdays(last: date, count: int) -> list[date]:
    days, day = [], last
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    return days[::-1]


def quote_page(prices: dict[str, float], more=False) -> dict:
    stocks = [{"stock": t, "name": t, "close": p, "type": "stock"} for t, p in prices.items()]
    return {"stocks": stocks, "hasNextPage": more}


def b3_row(ticker="PETR4", day="20261230", market="010", spec="PN  EJ  N2", close=3050, factor=1,
         rights=201, strike=0, expiry="99991231", trades=123):  # fmt: skip
    """Uma linha com todos os campos que o leitor usa."""
    text = f"01{day}02{ticker:<12}{market}{'PETROBRAS':<12}{spec:<10}   R$  "
    text += "".join(f"{v:013d}" for v in (3000, 3100, 2900, 3010, close, close - 1, close + 1))
    text += f"{trades:05d}{1000:018d}{3010000:018d}{strike:013d}0{expiry}{factor:07d}{0:013d}"
    text += f"BRPETRACNPR6{rights:03d}"
    assert len(text) == 245
    return text

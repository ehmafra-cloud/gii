"""Números e textos no formato brasileiro, iguais em telas e boletins."""


def needed_places(value: float, places: int) -> int:
    """Taxa diária, como 0,054266, pede mais casas; 0,05 não."""
    small = 0 < abs(value) < 0.1 and round(value, places) != value
    return max(places, 6) if small else places


def fixed(value: float, places: int) -> str:
    return f"{value:,.{places}f}".translate(str.maketrans(",.", ".,"))


def number(value: float, places: int = 2) -> str:
    """1234.5 vira '1.234,50'. Número muito pequeno ganha mais casas."""
    return fixed(value, needed_places(value, places))


def signed(value: float, places: int = 2) -> str:
    """Com sinal e casas fixas. Variação que arredonda para zero aparece sem sinal."""
    text = fixed(value, places)
    if not text.strip("-0,."):
        return text.removeprefix("-")
    return f"+{text}" if value > 0 else text

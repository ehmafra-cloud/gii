"""Textos de páginas e a tabela onde ficam. Texto de terceiro é dado, nunca instrução."""

import html
import re

TEXT_COLUMNS = ["kind", "ref_date", "title", "body"]
_BLOCK = re.compile(r"</?(?:p|div|br|li|h[1-6]|tr|table|ul|ol)[^>]*>", re.IGNORECASE)
_HIDDEN = re.compile(r"<(script|style|head|nav|footer)\b.*?</\1>", re.IGNORECASE | re.DOTALL)


def page_text(page: str) -> str:
    """Só o texto visível, um parágrafo por linha."""
    body = _BLOCK.sub("\n", _HIDDEN.sub(" ", page))
    plain = html.unescape(re.sub(r"<[^>]+>", " ", body)).replace("\u200b", "").replace("\xa0", " ")
    lines = (re.sub(r"\s+", " ", line).strip() for line in plain.splitlines())
    return "\n".join(line for line in lines if line)

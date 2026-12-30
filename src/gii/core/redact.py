"""Remoção de chaves de textos (regra R11). Código de referência da seção 9 da especificação."""

import re

_QUERY = re.compile(r"(?i)([?&](?:api_?key|api_token|token|userid|registrationkey)=)[^&\s\"']+")


def redact(text: str, secrets: tuple[str, ...]) -> str:
    """Remove chaves de um texto. Aplicar ANTES de gravar em log, metadado, estado ou tela."""
    for secret in sorted((s for s in secrets if len(s) >= 6), key=len, reverse=True):
        text = text.replace(secret, "***")
    return _QUERY.sub(r"\1***", text)

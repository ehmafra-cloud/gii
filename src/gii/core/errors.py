"""Erros que o usuário vê. A mensagem é em português e vem com uma sugestão."""


class GiiError(Exception):
    """Erro previsto. `hint` diz o que fazer."""

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.hint = hint


class PathOutsideRoot(GiiError):
    """Tentativa de usar um caminho fora da pasta do programa (regra R7)."""


class ConfigError(GiiError):
    """Arquivo de configuração ausente, ilegível ou com campo errado."""

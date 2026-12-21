"""Tipos do domínio da revisão: chave do chamado, achados, vereditos da verificação e saída do agente."""
from dataclasses import dataclass

from .config import PADRAO_CHAVE, PREFIXO_AGENTE


class ChaveInvalida(ValueError):
    pass


@dataclass(frozen=True)
class ChaveChamado:
    texto: str

    def __post_init__(self) -> None:
        if not PADRAO_CHAVE.fullmatch(self.texto):
            raise ChaveInvalida(self.texto)

    def nome_do_agente(self, carimbo: int, papel: str = "") -> str:
        return f"{PREFIXO_AGENTE}{papel}{self.texto.lower()}-{carimbo}"

    def __str__(self) -> str:
        return self.texto

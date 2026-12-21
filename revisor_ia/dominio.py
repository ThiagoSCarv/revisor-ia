"""Tipos do domínio da revisão: chave do chamado, achados, vereditos da verificação e saída do agente."""
from dataclasses import dataclass

from .config import PADRAO_CHAVE, PREFIXO_AGENTE
from .constantes import Gravidade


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


@dataclass(frozen=True)
class Achado:
    gravidade: Gravidade
    arquivo: str
    linha: int
    problema: str
    cenario: str
    sugestao: str

    @classmethod
    def de_dict(cls, dados: dict) -> "Achado":
        return cls(Gravidade(dados["gravidade"]), dados["arquivo"], dados["linha"], dados["problema"],
                   dados["cenario"], dados["sugestao"])

    def para_dict(self) -> dict:
        return {"gravidade": self.gravidade.value, "arquivo": self.arquivo, "linha": self.linha,
                "problema": self.problema, "cenario": self.cenario, "sugestao": self.sugestao}

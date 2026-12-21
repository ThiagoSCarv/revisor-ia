"""Tipos do domínio da revisão: chave do chamado, achados, vereditos da verificação e saída do agente."""
from dataclasses import dataclass, replace
from typing import Iterator

from .config import PADRAO_CHAVE, PREFIXO_AGENTE
from .constantes import GRAVIDADES_VERIFICADAS, Gravidade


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


def _rebaixado(achado: Achado) -> Achado:
    return replace(achado, gravidade=Gravidade.MEDIO)


def _grave_sem_prova(achado: Achado) -> bool:
    provado = bool(achado.arquivo.strip() and achado.linha > 0 and achado.cenario.strip())
    return achado.gravidade == Gravidade.GRAVE and not provado


@dataclass(frozen=True)
class Achados:
    itens: tuple[Achado, ...] = ()

    @classmethod
    def de_lista(cls, dados: list[dict]) -> "Achados":
        return cls(tuple(Achado.de_dict(item) for item in dados))

    def para_lista(self) -> list[dict]:
        return [achado.para_dict() for achado in self.itens]

    def para_verificacao(self, alvos: tuple[int, ...]) -> list[tuple[int, dict]]:
        return [(numero, self.itens[posicao].para_dict()) for numero, posicao in enumerate(alvos)]

    def __len__(self) -> int:
        return len(self.itens)

    def __iter__(self) -> Iterator[Achado]:
        return iter(self.itens)

    def de_gravidade(self, gravidade: Gravidade) -> "Achados":
        return Achados(tuple(achado for achado in self.itens if achado.gravidade == gravidade))

    def verificaveis(self) -> "Achados":
        return Achados(tuple(achado for achado in self.itens if achado.gravidade in GRAVIDADES_VERIFICADAS))

    def alvos_da_verificacao(self) -> tuple[int, ...]:
        return tuple(posicao for posicao, achado in enumerate(self.itens)
                     if achado.gravidade in GRAVIDADES_VERIFICADAS)

    def com_graves_rebaixados(self) -> "Achados":
        return Achados(tuple(_rebaixado(a) if a.gravidade == Gravidade.GRAVE else a for a in self.itens))

    def com_graves_sem_prova_rebaixados(self) -> "Achados":
        return Achados(tuple(_rebaixado(a) if _grave_sem_prova(a) else a for a in self.itens))

"""Texto que o cliente lê: o que mudou no sistema, sem nada do código."""
import unicodedata
from dataclasses import dataclass
from typing import Any

CATEGORIAS_INVISIVEIS = ("Cc", "Cf")


def _so_o_visivel(texto: str) -> str:
    return "".join(letra for letra in texto
                   if letra == "\n" or unicodedata.category(letra) not in CATEGORIAS_INVISIVEIS)


def _todos_visiveis(textos: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(_so_o_visivel(texto) for texto in textos)


@dataclass(frozen=True)
class TextoDoCliente:
    """Perde os caracteres invisíveis ao ser criado: o que se confere é o mesmo que o PDF mostra."""

    titulo: str
    mudancas: tuple[str, ...]
    onde_fica: str
    uso: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "titulo", _so_o_visivel(self.titulo))
        object.__setattr__(self, "mudancas", _todos_visiveis(self.mudancas))
        object.__setattr__(self, "onde_fica", _so_o_visivel(self.onde_fica))
        object.__setattr__(self, "uso", _todos_visiveis(self.uso))

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> "TextoDoCliente":
        return cls(dados["titulo"], tuple(dados["mudancas"]), dados["onde_fica"], tuple(dados["uso"]))

    def para_dict(self) -> dict[str, Any]:
        return {"titulo": self.titulo, "mudancas": list(self.mudancas), "onde_fica": self.onde_fica,
                "uso": list(self.uso)}

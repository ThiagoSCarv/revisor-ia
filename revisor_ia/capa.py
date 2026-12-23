"""O que identifica o PDF do cliente: nome do arquivo, topo e rodapé."""
from dataclasses import dataclass
from datetime import date

from .contexto import PREFIXO_SOMBRA


@dataclass(frozen=True)
class Capa:
    """A data é a da ida para produção: gerar o PDF de novo não a muda."""

    chave: str
    sombra: bool
    data: date

    def para_nome_do_arquivo(self) -> str:
        marca = "teste-" if self.sombra else ""
        return f"{marca}alteracoes-{self.chave}.pdf"

    def para_topo(self) -> str:
        return f"{PREFIXO_SOMBRA} {self.chave}" if self.sombra else self.chave

    def para_rodape(self) -> str:
        return f"{self.data:%d/%m/%Y}"

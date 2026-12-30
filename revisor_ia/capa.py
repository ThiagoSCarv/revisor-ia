"""O que identifica cada PDF: o topo, o rodapé e, no do cliente, o nome do arquivo."""
from dataclasses import dataclass
from datetime import date

from .contexto import MARCA_DE_TESTE, PREFIXO, PREFIXO_SOMBRA, Contexto
from .util import commit_curto


def _topo(chave: str, sombra: bool) -> str:
    return f"{PREFIXO_SOMBRA} {chave}" if sombra else chave


@dataclass(frozen=True)
class Capa:
    """A data é a da ida para produção: gerar o PDF de novo não a muda."""

    chave: str
    sombra: bool
    data: date

    def para_nome_do_arquivo(self) -> str:
        marca = MARCA_DE_TESTE if self.sombra else ""
        return f"{marca}alteracoes-{self.chave}.pdf"

    def para_topo(self) -> str:
        return _topo(self.chave, self.sombra)

    def para_rodape(self) -> str:
        return f"{self.data:%d/%m/%Y}"


@dataclass(frozen=True)
class CapaDaRevisao:
    contexto: Contexto

    def para_topo(self) -> str:
        return _topo(self.contexto.chave, self.contexto.sombra)

    def para_rodape(self) -> str:
        commit = self.contexto.commit
        return f"commit {commit_curto(commit)}" if commit else PREFIXO

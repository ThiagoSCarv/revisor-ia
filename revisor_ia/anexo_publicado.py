"""O anexo já gravado no Jira, do jeito que o comentário o mostra: o cartão ou, sem ele, o nome."""
from dataclasses import dataclass

from .adf import cartao_de_arquivo, link, negrito, paragrafo


@dataclass(frozen=True)
class AnexoPublicado:
    nome: str
    endereco: str = ""
    midia: str = ""

    def para_bloco(self) -> dict:
        return cartao_de_arquivo(self.midia) if self.midia else paragrafo(self.para_nome())

    def para_nome(self) -> dict:
        return link(self.nome, self.endereco) if self.endereco else negrito(self.nome)

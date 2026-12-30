"""O anexo já gravado no Jira, do jeito que o comentário o mostra: nome com link e cartão."""
from dataclasses import dataclass

from .adf import cartao_de_arquivo, link, negrito


@dataclass(frozen=True)
class AnexoPublicado:
    nome: str
    endereco: str = ""
    midia: str = ""

    def para_nome(self) -> dict:
        return link(self.nome, self.endereco) if self.endereco else negrito(self.nome)

    def para_cartao(self) -> list[dict]:
        return [cartao_de_arquivo(self.midia)] if self.midia else []

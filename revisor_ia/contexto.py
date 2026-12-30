"""O que se sabe da revisão na hora de publicar, com os nomes que o comentário e o anexo repetem."""
from dataclasses import dataclass, field
from typing import cast

from .constantes import Modo, SituacaoVerificacao
from .modelos import Metricas
from .util import commit_curto

PREFIXO = "Revisão IA"
PREFIXO_SOMBRA = "[revisão IA – teste]"
MARCA_DE_TESTE = "teste-"


def prefixo(sombra: bool) -> str:
    return PREFIXO_SOMBRA if sombra else PREFIXO


def _nome_da_revisao(chave: str, commit: str) -> str:
    return f"revisao-ia-{chave}" + (f"-{commit_curto(commit)}" if commit else "")


@dataclass(frozen=True)
class Contexto:
    chave: str
    sombra: bool
    modo: str = Modo.COMPLETA
    base_incremento: str | None = None
    commit: str = ""
    branch: str = ""
    ignoradas: list[str] = field(default_factory=list)
    metricas: Metricas = field(default_factory=Metricas)
    arquivos_fora: int = 0
    sem_mudanca: bool = False
    verificacao: str = SituacaoVerificacao.NAO_RODOU
    descartados: int = 0
    rebaixados: int = 0
    devolve: bool = False

    def para_titulo(self) -> str:
        if self.modo == Modo.INCREMENTAL:
            base = commit_curto(cast(str, self.base_incremento))
            return f"{prefixo(self.sombra)} · revisão incremental desde {base}"
        return f"{prefixo(self.sombra)} · revisão completa"

    def para_nome_do_anexo(self) -> str:
        return f"{_nome_da_revisao(self.chave, self.commit)}.md"

    def para_nome_do_pdf(self) -> str:
        marca = MARCA_DE_TESTE if self.sombra else ""
        return f"{marca}{_nome_da_revisao(self.chave, self.commit)}.pdf"

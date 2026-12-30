"""O que a revisão leva ao chamado: o anexo e o comentário que combina com ele."""
import logging
from dataclasses import dataclass
from typing import Protocol

from .anexo import AnexoMarkdown
from .anexo_da_revisao import AnexoDaRevisao
from .canal import CanalJira
from .comentario import ComentarioAdf
from .comentario_curto import ComentarioCurto
from .contexto import Contexto
from .dominio import SaidaRevisao

log = logging.getLogger("revisor_ia")


class Anexo(Protocol):
    def anexar_em(self, canal: CanalJira) -> None: ...


@dataclass(frozen=True)
class PdfDesenhado:
    nome: str
    conteudo: bytes

    def anexar_em(self, canal: CanalJira) -> None:
        canal.anexar(self.nome, self.conteudo)


@dataclass(frozen=True)
class Material:
    anexo: Anexo
    comentario: dict

    def publicar_em(self, canal: CanalJira) -> None:
        self.anexo.anexar_em(canal)
        canal.comentar(self.comentario)


def material_completo(contexto: Contexto, saida: SaidaRevisao) -> Material:
    return Material(AnexoMarkdown(contexto, saida.achados), ComentarioAdf(contexto, saida).documento())


def material_em_pdf(contexto: Contexto, saida: SaidaRevisao) -> Material:
    """O PDF é desenhado antes de ir ao Jira: se o desenho falhar, a revisão sai pelo caminho completo."""
    try:
        conteudo = AnexoDaRevisao(contexto, saida).conteudo()
    except Exception:
        log.exception("PDF da revisão de %s não desenhado: a revisão sai com o anexo .md", contexto.chave)
        return material_completo(contexto, saida)
    return Material(PdfDesenhado(contexto.para_nome_do_pdf(), conteudo), ComentarioCurto(contexto, saida).documento())

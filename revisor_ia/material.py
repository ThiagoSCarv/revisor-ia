"""O que a revisão leva ao chamado: o anexo e o comentário que combina com ele."""
import logging
from dataclasses import dataclass, replace
from typing import Protocol

from . import frases
from .anexo import AnexoMarkdown
from .anexo_da_revisao import AnexoDaRevisao
from .anexo_publicado import AnexoPublicado
from .canal import CanalJira
from .comentario import ComentarioAdf
from .comentario_curto import ComentarioCurto
from .contexto import Contexto
from .dominio import SaidaRevisao
from .erros import PedidoRecusado

log = logging.getLogger("revisor_ia")


class Material(Protocol):
    def publicar_em(self, canal: CanalJira) -> None: ...


@dataclass(frozen=True)
class PdfDesenhado:
    nome: str
    conteudo: bytes

    def anexar_em(self, canal: CanalJira) -> AnexoPublicado:
        return canal.anexar_para_mostrar(self.nome, self.conteudo)


@dataclass(frozen=True)
class MaterialCompleto:
    anexo: AnexoMarkdown
    comentario: dict

    def publicar_em(self, canal: CanalJira) -> None:
        self.anexo.anexar_em(canal)
        canal.comentar(self.comentario)


def _sem_cartao(anexo: AnexoPublicado, erro: PedidoRecusado) -> AnexoPublicado:
    if not anexo.midia:
        raise erro
    log.warning("Comentário com o cartão do PDF recusado; reenviado só com o link: %s", erro)
    return replace(anexo, midia="")


@dataclass(frozen=True)
class MaterialEmPdf:
    pdf: PdfDesenhado
    comentario: ComentarioCurto

    def publicar_em(self, canal: CanalJira) -> None:
        self.comentar_em(canal, self.anexar_em(canal))

    def anexar_em(self, canal: CanalJira) -> AnexoPublicado:
        return self.pdf.anexar_em(canal)

    def comentar_em(self, canal: CanalJira, anexo: AnexoPublicado) -> None:
        """Só a recusa clara do cartão gera um segundo envio: nos outros erros o comentário pode já ter sido gravado."""
        try:
            canal.comentar(self.comentario.documento(anexo))
        except PedidoRecusado as erro:
            canal.comentar(self.comentario.documento(_sem_cartao(anexo, erro)))


def material_completo(contexto: Contexto, saida: SaidaRevisao) -> Material:
    return MaterialCompleto(AnexoMarkdown(contexto, saida.achados), ComentarioAdf(contexto, saida).documento())


def material_em_pdf(contexto: Contexto, saida: SaidaRevisao) -> Material:
    """O PDF é desenhado antes de ir ao Jira: se o desenho falhar, a revisão sai pelo caminho completo."""
    try:
        conteudo = AnexoDaRevisao(contexto, saida).conteudo()
    except Exception:
        log.exception("PDF da revisão de %s não desenhado: a revisão sai com o anexo .md", contexto.chave)
        return material_completo(contexto, saida)
    comentario = ComentarioCurto(contexto, frases.resultado(saida.achados))
    return MaterialEmPdf(PdfDesenhado(contexto.para_nome_do_pdf(), conteudo), comentario)

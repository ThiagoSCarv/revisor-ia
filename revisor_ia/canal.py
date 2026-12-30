"""Canal de um chamado no Jira: comenta, anexa e devolve, traduzindo a recusa e barrando comentário público."""
import logging
from contextlib import contextmanager
from typing import Iterator

from .anexo_publicado import AnexoPublicado
from .config import STATUS_DEVOLUCAO
from .dominio import ChaveChamado
from .erros import (ComentarioPublico, ErroJira, FalhaComentario, JiraIndisponivel, PedidoRecusado,
                    TransicaoInexistente, recusa_clara)

log = logging.getLogger("revisor_ia")


@contextmanager
def _recusa_vira_falha_comentario() -> Iterator[None]:
    try:
        yield
    except JiraIndisponivel:
        raise
    except ErroJira as erro:
        falha = PedidoRecusado if recusa_clara(erro.status) else FalhaComentario
        raise falha(str(erro)) from erro


def _id_do_anexo(resposta: list[dict] | None) -> str:
    anexo = next(iter(resposta or []), {})
    return str(anexo.get("id") or "")


def _midia_do_anexo(jira, id_anexo: str) -> str:
    """O cartão é um extra: sem o identificador, o comentário sai só com o link."""
    motivo, midia = "endereço fora do esperado", ""
    try:
        midia = jira.midia_do_anexo(id_anexo)
    except ErroJira as erro:
        motivo = f"status {erro.status}"
    if not midia:
        log.warning("Anexo %s sem cartão no comentário, só com link (%s)", id_anexo, motivo)
    return midia


def _leva_a_devolucao(transicao: dict) -> bool:
    destino = transicao.get("to") or {}
    nome = destino.get("name") or ""
    return nome.casefold() == STATUS_DEVOLUCAO.casefold()


class CanalJira:
    def __init__(self, jira, chave: ChaveChamado):
        self._jira = jira
        self._chave = chave

    def visivel_ao_cliente(self) -> bool:
        """Num projeto service desk, o cliente vê os anexos no portal."""
        with _recusa_vira_falha_comentario():
            service_desk: bool = self._jira.service_desk(self._chave.projeto())
        return service_desk

    def comentar(self, adf: dict) -> None:
        interno = self.visivel_ao_cliente()
        with _recusa_vira_falha_comentario():
            resposta = self._jira.comentar(str(self._chave), adf, interno) or {}
        if interno and resposta.get("jsdPublic") is True:
            self._recolher(resposta["id"])

    def anexar(self, nome: str, conteudo: str | bytes) -> str:
        """Devolve o id do anexo, ou vazio se o Jira não o informar."""
        with _recusa_vira_falha_comentario():
            return _id_do_anexo(self._jira.anexar(str(self._chave), nome, conteudo))

    def anexar_para_mostrar(self, nome: str, conteudo: bytes) -> AnexoPublicado:
        id_anexo = self.anexar(nome, conteudo)
        if not id_anexo:
            return AnexoPublicado(nome)
        return AnexoPublicado(nome, self._jira.endereco_do_anexo(id_anexo), _midia_do_anexo(self._jira, id_anexo))

    def devolver(self) -> None:
        transicao = next(filter(_leva_a_devolucao, self._jira.transicoes(str(self._chave))), None)
        if transicao is None:
            raise TransicaoInexistente(f"{self._chave} não tem transição para {STATUS_DEVOLUCAO}")
        self._jira.transicionar(str(self._chave), transicao["id"])

    def _recolher(self, id_comentario: str) -> None:
        try:
            self._jira.excluir_comentario(str(self._chave), id_comentario)
        except ErroJira as erro:
            raise ComentarioPublico(f"o Jira gravou o comentário {id_comentario} como público e a exclusão falhou "
                                    f"({erro.status}): exclua à mão") from None
        raise ComentarioPublico("o Jira gravou o comentário como público; ele foi excluído")

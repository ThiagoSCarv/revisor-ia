"""Canal de um chamado no Jira: comenta, anexa e devolve, traduzindo a recusa e barrando comentário público."""
from contextlib import contextmanager
from typing import Iterator

from .config import STATUS_DEVOLUCAO
from .dominio import ChaveChamado
from .erros import ComentarioPublico, ErroJira, FalhaComentario, JiraIndisponivel, TransicaoInexistente


@contextmanager
def _recusa_vira_falha_comentario() -> Iterator[None]:
    try:
        yield
    except JiraIndisponivel:
        raise
    except ErroJira as erro:
        raise FalhaComentario(str(erro)) from erro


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

    def anexar(self, nome: str, conteudo: str | bytes) -> None:
        with _recusa_vira_falha_comentario():
            self._jira.anexar(str(self._chave), nome, conteudo)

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

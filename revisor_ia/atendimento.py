"""Atendimento da fila de chamados: a família do erro decide se ele para o ciclo ou só o chamado."""
import logging

from .avisos import Avisos
from .bloqueio import Bloqueio
from .config import TENTATIVAS_POR_CHAMADO
from .erros import FalhaComentario, InterrompeCiclo
from .passagem import Passagem
from .revisao_do_chamado import RevisaoDoChamado
from .tentativas import TentativasDoChamado

log = logging.getLogger("revisor_ia")

MSG_ERRO_REPETIDO = (f"Revisão não rodou: o mesmo erro se repetiu em {TENTATIVAS_POR_CHAMADO} ciclos; veja o log do "
                     "serviço.")


class FalhasLocais:
    """Conta as falhas de um chamado e, na última tentativa, desiste dele e avisa."""

    def __init__(self, tentativas: TentativasDoChamado, avisos: Avisos):
        self._tentativas = tentativas
        self._avisos = avisos

    def tratar(self, passagem: Passagem, erro: Exception) -> None:
        log.exception("revisão de %s falhou", passagem.chave)
        if passagem.contar_falha(self._tentativas, erro) < TENTATIVAS_POR_CHAMADO:
            return
        passagem.desistir()
        self._avisar(passagem.chave)

    def _avisar(self, chave: str) -> None:
        try:
            self._avisos.avisar(chave, MSG_ERRO_REPETIDO)
        except FalhaComentario:
            log.warning("aviso de erro repetido de %s não saiu", chave)


class Atendimento:
    def __init__(self, revisao: RevisaoDoChamado, falhas: FalhasLocais):
        self._revisao = revisao
        self._falhas = falhas

    def atender(self, passagem: Passagem) -> Exception | None:
        """Devolve a falha que é só do chamado; a que interrompe o ciclo propaga."""
        try:
            self._revisao.executar(passagem)
        except InterrompeCiclo:
            raise
        except Exception as erro:
            self._falhas.tratar(passagem, erro)
            return erro
        return None


class Fila:
    """Atende um chamado por vez; a falha de um não impede os outros, mas é relançada no fim."""

    def __init__(self, atendimento: Atendimento, bloqueio: Bloqueio):
        self._atendimento = atendimento
        self._bloqueio = bloqueio

    def atender(self, passagens: list[Passagem]) -> None:
        falhas = [self._atendida(passagem) for passagem in passagens]
        primeira = next(filter(None, falhas), None)
        if primeira:
            raise primeira

    def _atendida(self, passagem: Passagem) -> Exception | None:
        with self._bloqueio.se_sair_publico(passagem.chave):
            return self._atendimento.atender(passagem)

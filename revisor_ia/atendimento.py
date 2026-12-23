"""Atendimento da fila de chamados: a família do erro decide se ele para o ciclo ou só o chamado."""
import logging
from typing import Protocol

from .avisos import Avisos
from .bloqueio import Bloqueio
from .config import TENTATIVAS_POR_CHAMADO
from .erros import FalhaComentario, InterrompeCiclo
from .tentativas import TentativasDoChamado

log = logging.getLogger("revisor_ia")

MSG_ERRO_REPETIDO = "{trabalho}: o mesmo erro se repetiu em {ciclos} ciclos; veja o log do serviço."


class Atendida(Protocol):
    """O que a fila precisa saber da passagem de um chamado, seja a da revisão ou a do PDF."""

    @property
    def chave(self) -> str: ...

    @property
    def trabalho_perdido(self) -> str: ...

    def desistir(self) -> None: ...

    def contar_falha(self, tentativas: TentativasDoChamado, erro: Exception) -> int: ...


class Trabalho[P: Atendida](Protocol):
    def executar(self, passagem: P) -> None: ...


class TrabalhoVigiado[P: Atendida]:
    """Bloqueia o serviço se o trabalho comentar em público."""

    def __init__(self, trabalho: Trabalho[P], bloqueio: Bloqueio):
        self._trabalho = trabalho
        self._bloqueio = bloqueio

    def executar(self, passagem: P) -> None:
        with self._bloqueio.se_sair_publico(passagem.chave):
            self._trabalho.executar(passagem)


class AvisosVigiados:
    """Bloqueia o serviço se o aviso sair público."""

    def __init__(self, avisos: Avisos, bloqueio: Bloqueio):
        self._avisos = avisos
        self._bloqueio = bloqueio

    def avisar(self, chave: str, mensagem: str) -> None:
        with self._bloqueio.se_sair_publico(chave):
            self._avisos.avisar(chave, mensagem)


class FalhasLocais:
    """Conta as falhas de um chamado e, na última tentativa, desiste dele e avisa."""

    def __init__(self, tentativas: TentativasDoChamado, avisos: AvisosVigiados):
        self._tentativas = tentativas
        self._avisos = avisos

    def tratar(self, passagem: Atendida, erro: Exception) -> None:
        log.exception("%s: %s", passagem.chave, passagem.trabalho_perdido)
        if passagem.contar_falha(self._tentativas, erro) < TENTATIVAS_POR_CHAMADO:
            return
        passagem.desistir()
        self._avisar(passagem)

    def _avisar(self, passagem: Atendida) -> None:
        mensagem = MSG_ERRO_REPETIDO.format(trabalho=passagem.trabalho_perdido, ciclos=TENTATIVAS_POR_CHAMADO)
        try:
            self._avisos.avisar(passagem.chave, mensagem)
        except FalhaComentario:
            log.warning("aviso de erro repetido de %s não saiu", passagem.chave)


class Atendimento[P: Atendida]:
    def __init__(self, trabalho: TrabalhoVigiado[P], falhas: FalhasLocais):
        self._trabalho = trabalho
        self._falhas = falhas

    def atender(self, passagem: P) -> Exception | None:
        """Devolve a falha que é só do chamado; a que interrompe o ciclo propaga."""
        try:
            self._trabalho.executar(passagem)
        except InterrompeCiclo:
            raise
        except Exception as erro:
            self._falhas.tratar(passagem, erro)
            return erro
        return None


class Fila[P: Atendida]:
    """Atende um chamado por vez; a falha de um não impede os outros, mas é relançada no fim."""

    def __init__(self, atendimento: Atendimento[P]):
        self._atendimento = atendimento

    def atender(self, passagens: list[P]) -> None:
        falhas = [self._atendimento.atender(passagem) for passagem in passagens]
        primeira = next(filter(None, falhas), None)
        if primeira:
            raise primeira

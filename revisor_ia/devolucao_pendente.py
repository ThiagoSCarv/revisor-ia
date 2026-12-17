"""A devolução do banco do ERP que sobrevive a um crash.

`banco_preparado` anota no SQLite, logo depois do reset, para onde o banco volta, e apaga a anotação depois de
devolvê-lo. Se o processo morre no meio (Stop do PyCharm, crash), a anotação fica, e `devolver_pendentes`, no começo
do ciclo seguinte e sob a trava, faz a devolução com as mesmas regras (`preparar_banco.devolver_anotada`). Se ela
falhar, a anotação fica para o próximo ciclo e o log diz o que corrigir.
"""

import logging
from collections.abc import Callable
from functools import partial

from .banco import Banco
from .banco_erp import BancoErp, conectar_pymysql
from .config import Configuracao
from .modelos import DevolucaoPendente
from .preparar_banco import PreparoBanco, devolver_anotada
from .vigia import Pendente

log = logging.getLogger("revisor_ia")


class PendenciaDaRodada:
    """A `preparar_banco.Pendencia` de uma rodada, guardada no SQLite do serviço."""

    def __init__(self, banco: Banco, pendente: Pendente):
        self.banco = banco
        self.pendente = pendente

    def anotar(self, preparo: PreparoBanco) -> None:
        devolucao = preparo.devolucao(self.pendente.chave, self.pendente.data_transicao)
        if devolucao is None:
            return
        self.banco.anotar_devolucao(devolucao)

    def esquecer(self) -> None:
        self.banco.esquecer_devolucao(self.pendente.chave, self.pendente.data_transicao)


def devolver_pendentes(banco: Banco, banco_erp: BancoErp) -> None:
    for devolucao in banco.devolucoes_pendentes():
        _devolver(banco, banco_erp, devolucao)


def _devolver(banco: Banco, banco_erp: BancoErp, devolucao: DevolucaoPendente) -> None:
    aviso = devolver_anotada(devolucao, banco_erp)
    if aviso:
        log.error("a devolução pendente do banco do ERP (%s) não terminou: %s", devolucao.chave, aviso)
        return
    banco.esquecer_devolucao(devolucao.chave, devolucao.data_transicao)
    log.info("banco do ERP devolvido depois da rodada interrompida de %s", devolucao.chave)


def _nada() -> None:
    """Sem o teste de usuário não há banco do ERP a devolver."""


def devolucao_do_ciclo(config: Configuracao, banco: Banco) -> Callable[[], None]:
    """O que o ciclo roda antes de tudo, sob a trava. Sem o teste de usuário, nada: nem conecta ao MySQL."""
    if not config.teste_usuario:
        return _nada
    return partial(devolver_pendentes, banco, BancoErp(conectar_pymysql(config)))

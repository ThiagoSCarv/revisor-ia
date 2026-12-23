"""O serviço: lê a configuração, monta o ciclo e o repete até receber o sinal de parada."""
import logging
import signal
import sys
import threading
from collections.abc import Callable

from .composicao import adaptadores_de, montar_ciclo
from .config import (ARQUIVO_BANCO, ARQUIVO_TRAVA, CODIGO_CONFIGURACAO_INVALIDA, DIR_CLONE, INTERVALO_CICLO_S,
                     INTERVALO_INATIVO_S, Configuracao, ConfiguracaoInvalida, carregar, exigir_credenciais)
from .git import ambiente_git, garantir_clone
from .trava import trava

log = logging.getLogger("revisor_ia")


def laco(config: Configuracao, evento: threading.Event, executar_ciclo: Callable[[], None]) -> None:
    if not config.ativo:
        _ficar_parado(evento)
        return
    while not evento.is_set():
        _executar_sem_derrubar(executar_ciclo)
        evento.wait(INTERVALO_CICLO_S)


def _ficar_parado(evento: threading.Event) -> None:
    log.info("REVISOR_ATIVO não é true: o revisor fica parado")
    while not evento.is_set():
        evento.wait(INTERVALO_INATIVO_S)


def _executar_sem_derrubar(executar_ciclo: Callable[[], None]) -> None:
    try:
        executar_ciclo()
    except Exception:
        log.exception("ciclo falhou; a janela não avança")


def _configuracao() -> Configuracao:
    config = carregar()
    if config.ativo:
        exigir_credenciais(config)
    return config


def _evento_de_parada() -> threading.Event:
    evento = threading.Event()
    for sinal in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sinal, lambda *_: evento.set())
    return evento


def _nada() -> None:
    """O que roda quando o serviço está inativo ou a trava está ocupada."""


def _ciclo_travado(config: Configuracao) -> Callable[[], None]:
    ciclo = montar_ciclo(config, adaptadores_de(config, ARQUIVO_BANCO))
    log.info("revisor ativo; sombra=%s, devolver=%s, pdf=%s, software=%s, só as chaves=%s", config.sombra,
             config.devolver, config.pdf, config.software, ", ".join(config.so_chaves) or "todas")

    def executar() -> None:
        garantir_clone(DIR_CLONE, config.repo_url, ambiente_git(config.bitbucket_token))
        ciclo.executar()

    return lambda: _se_obtiver_a_trava(executar)


def _se_obtiver_a_trava(executar: Callable[[], None]) -> None:
    with trava(ARQUIVO_TRAVA) as obtida:
        permitido = executar if obtida else _nada
        permitido()


def _configurar_log() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Ao embutir as fontes no PDF, o fontTools registra dezenas de linhas INFO que escondem as do serviço.
    logging.getLogger("fontTools").setLevel(logging.WARNING)


def main() -> int:
    _configurar_log()
    try:
        config = _configuracao()
    except ConfiguracaoInvalida as erro:
        log.error("configuração inválida: %s", erro)
        return CODIGO_CONFIGURACAO_INVALIDA
    evento = _evento_de_parada()
    laco(config, evento, _ciclo_travado(config) if config.ativo else _nada)
    return 0


if __name__ == "__main__":
    sys.exit(main())

import logging
import signal
import sys
import threading

from . import preparador
from .banco import Banco
from .ciclo import Ciclo, trava
from .config import (ARQUIVO_BANCO, ARQUIVO_TRAVA, CODIGO_CONFIGURACAO_INVALIDA, DIR_CLONE, INTERVALO_CICLO_S,
                     INTERVALO_INATIVO_S, ConfiguracaoInvalida, carregar)
from .jira import ClienteJira

log = logging.getLogger("revisor_ia")


def laco(config, evento, executar_ciclo) -> None:
    if not config.ativo:
        log.info("REVISOR_ATIVO não é true: o revisor fica parado")
        while not evento.is_set():
            evento.wait(INTERVALO_INATIVO_S)
        return
    while not evento.is_set():
        try:
            executar_ciclo()
        except Exception:
            log.exception("ciclo falhou; a janela não avança")
        evento.wait(INTERVALO_CICLO_S)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        config = carregar()
        if config.ativo:
            config.exigir_credenciais()
            if config.teste_usuario:
                config.exigir_credenciais_teste()
    except ConfiguracaoInvalida as erro:
        log.error("configuração inválida: %s", erro)
        return CODIGO_CONFIGURACAO_INVALIDA
    evento = threading.Event()
    for sinal in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sinal, lambda *_: evento.set())
    if not config.ativo:
        laco(config, evento, lambda: None)
        return 0
    ambiente = preparador.ambiente_git(config.bitbucket_token)
    ciclo = Ciclo(config, Banco(ARQUIVO_BANCO), ClienteJira(config.jira_url, config.jira_email, config.jira_token),
                  preparador.Git(DIR_CLONE, ambiente))
    log.info("revisor ativo; sombra=%s, devolver=%s, só as chaves=%s", config.sombra, config.devolver,
             ", ".join(config.so_chaves) or "todas")

    def executar_ciclo() -> None:
        with trava(ARQUIVO_TRAVA) as obtida:
            if obtida:
                preparador.garantir_clone(DIR_CLONE, config.repo_url, ambiente)
                ciclo.executar()

    laco(config, evento, executar_ciclo)
    return 0


if __name__ == "__main__":
    sys.exit(main())

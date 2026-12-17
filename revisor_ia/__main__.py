import logging
import os
import signal
import sys
import threading
from functools import partial

from . import preparador
from .banco import Banco
from .ciclo import Ciclo, trava
from .config import (
    CODIGO_CONFIGURACAO_INVALIDA,
    INTERVALO_CICLO_S,
    INTERVALO_INATIVO_S,
    ConfiguracaoInvalida,
    aplicar_arquivo_env,
    carregar,
    criar_pastas,
    locais,
)
from .constantes import Etapa
from .devolucao_pendente import devolucao_do_ciclo
from .erp_qa import Docker
from .etapa_revisao import EtapaRevisao
from .etapa_teste_usuario import montar_etapa
from .garantir import exigir_ambiente
from .janela import executor_de
from .jira import ClienteJira
from .revisor import revisar
from .rodada import ExecutorDeEtapa
from .verificador import verificar

log = logging.getLogger("revisor_ia")


def executores(config, banco, jira, git) -> dict[Etapa, ExecutorDeEtapa]:
    """As etapas da rodada, com o executor do `claude -p` que a configuração pede (com ou sem janela)."""
    executar = executor_de(config)
    revisao = EtapaRevisao(config, banco, jira, git, revisar=partial(revisar, executar=executar),
                           verificar=partial(verificar, executar=executar))
    if not config.teste_usuario:
        return {Etapa.REVISAO: revisao}
    return {Etapa.REVISAO: revisao, Etapa.TESTE_USUARIO: montar_etapa(config, banco, jira, git)}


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
        aplicar_arquivo_env(os.environ, None)
        config = carregar()
        if config.ativo:
            config.exigir_credenciais()
            if config.teste_usuario:
                config.exigir_credenciais_teste()
                config.exigir_catalogos()
        lugar = locais()
        criar_pastas()
        if config.ativo:
            exigir_ambiente(config, lugar, Docker())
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
    jira = ClienteJira(config.jira_url, config.jira_email, config.jira_token)
    banco = Banco(lugar.arquivo_banco)
    git = preparador.Git(lugar.dir_clone, ambiente)
    ciclo = Ciclo(config, banco, jira, git, executores(config, banco, jira, git),
                  devolver_pendentes=devolucao_do_ciclo(config, banco))
    log.info("revisor ativo; sombra=%s, devolver=%s, só as chaves=%s", config.sombra, config.devolver,
             ", ".join(config.so_chaves) or "todas")

    def executar_ciclo() -> None:
        with trava(lugar.arquivo_trava) as obtida:
            if obtida:
                preparador.garantir_clone(lugar.dir_clone, config.repo_url, ambiente)
                ciclo.executar()

    laco(config, evento, executar_ciclo)
    return 0


if __name__ == "__main__":
    sys.exit(main())

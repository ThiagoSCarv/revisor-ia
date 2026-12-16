import logging
import os
import signal
import sys
import threading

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
from .etapa_revisao import EtapaRevisao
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
        aplicar_arquivo_env(os.environ, None)
        config = carregar()
        if config.ativo:
            config.exigir_credenciais()
            if config.teste_usuario:
                config.exigir_credenciais_teste()
                config.exigir_catalogos()
        lugar = locais()
        criar_pastas()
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
    ciclo = Ciclo(config, banco, jira, git, {Etapa.REVISAO: EtapaRevisao(config, banco, jira, git)})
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

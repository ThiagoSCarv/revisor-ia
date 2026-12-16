"""A tela do tester no host (REVISOR_JANELAS=true): o repasse do noVNC e o navegador.

O tester fica só na rede `--internal` da rodada, e o Docker não publica porta de container que está só numa rede
interna. O repasse `revisor-novnc-<rodada>` (imagem da saída, só o socat) fica na `bridge`, onde publica
`127.0.0.1:<REVISOR_PORTA_NOVNC>`, e na rede da rodada, de onde alcança `tester:6080`. Ele só repassa para o
tester: não é saída para fora. Quem cria a rede é `erp_qa.erp_no_ar` (daqui, `erp_qa` só para o tipo, sem ciclo).
"""

import contextlib
import logging
import threading
import webbrowser
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

from .config import APELIDO_TESTER, IMAGEM_SAIDA_QA, Configuracao

if TYPE_CHECKING:  # erp_qa importa este módulo: só o tipo vem de lá
    from .erp_qa import Docker, NomeDaRodada

log = logging.getLogger("revisor_ia")

PORTA_DO_NOVNC = 6080  # a do websockify no tester (tester/subir-tela.sh)
MEMORIA_NOVNC = "32m"
TETO_NOVNC_S = 120
CAMINHO_DA_TELA = "/vnc.html?autoconnect=1&view_only=1"
MSG_NOVNC_MUDO = "o noVNC do tester não respondeu em %s: o navegador do host não abriu"


def url_do_novnc(config: Configuracao) -> str:
    return f"http://127.0.0.1:{config.porta_novnc}{CAMINHO_DA_TELA}"


def comando_novnc(config: Configuracao, rodada: "NomeDaRodada") -> list[str]:
    """Na `bridge`, para publicar a porta; sem ambiente nenhum: o socat só repassa para o tester."""
    return [
        "docker", "run", "-d", "--name", rodada.novnc(), "--network", "bridge",
        "--publish", f"127.0.0.1:{config.porta_novnc}:{PORTA_DO_NOVNC}",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
        "--memory", MEMORIA_NOVNC, "--memory-swap", MEMORIA_NOVNC,
        "--entrypoint", "socat", IMAGEM_SAIDA_QA,
        f"TCP-LISTEN:{PORTA_DO_NOVNC},fork,reuseaddr", f"TCP:{APELIDO_TESTER}:{PORTA_DO_NOVNC}",
    ]


@contextlib.contextmanager
def novnc_no_ar(config: Configuracao, rodada: "NomeDaRodada", docker: "Docker") -> Iterator[None]:
    """O repasse no ar durante o `with`, só com janelas. Falha do Docker é `Infra`; o container sai no fim."""
    if not config.janelas:
        yield
        return
    docker.tentar(["docker", "rm", "-f", rodada.novnc()])
    try:
        docker.rodar(comando_novnc(config, rodada))
        docker.rodar(["docker", "network", "connect", rodada.rede(), rodada.novnc()])
        yield
    finally:
        docker.tentar(["docker", "rm", "-f", rodada.novnc()])


def mostrar_quando_pronto(url: str, esperar: Callable[[str, int], bool],
                          abrir: Callable[[str], object] = webbrowser.open) -> None:
    """Abre o navegador do host quando o noVNC responde: antes disso, o tester ainda não subiu a tela."""
    if esperar(url, TETO_NOVNC_S):
        abrir(url)
        return
    log.warning(MSG_NOVNC_MUDO, url)


def mostrar_em_segundo_plano(url: str, esperar: Callable[[str, int], bool],
                             abrir: Callable[[str], object] = webbrowser.open) -> threading.Thread:
    """A espera não prende a sessão do tester, que começa logo depois."""
    linha = threading.Thread(target=mostrar_quando_pronto, args=(url, esperar, abrir), name="novnc", daemon=True)
    linha.start()
    return linha

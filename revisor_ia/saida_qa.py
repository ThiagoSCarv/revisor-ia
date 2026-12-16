"""A única saída de rede da rodada do teste de usuário: o container `revisor-saida-<rodada>`.

A rede da rodada é `--internal`: o tester, que roda código Node com o token OAuth do Claude no ambiente, não tem
rota para fora. O container de saída (imagem `revisor-ia-saida-qa`, `saida-qa/`) fica na `bridge` e na rede da
rodada com o apelido `saida`: o tinyproxy só deixa passar `CONNECT api.anthropic.com:443`, e o socat encaminha
`saida:3306` para o MySQL do ERP. Quem cria e remove a rede é `erp_qa.erp_no_ar`, que sobe a saída logo depois e
passa para cá o seu `Docker` (daqui, `erp_qa` é importado só para o tipo, sem ciclo).
"""

import contextlib
from collections.abc import Iterator
from typing import TYPE_CHECKING

from .agente import ambiente_minimo
from .config import IMAGEM_SAIDA_QA, Configuracao

if TYPE_CHECKING:  # erp_qa importa este módulo: só o tipo vem de lá
    from .erp_qa import Docker, NomeDaRodada

APELIDO_SAIDA = "saida"
PORTA_PROXY_SAIDA = 8888
PORTA_BANCO_SAIDA = 3306
MEMORIA_SAIDA = "64m"
URL_DO_PROXY = f"http://{APELIDO_SAIDA}:{PORTA_PROXY_SAIDA}"
SEM_PROXY = "erp,localhost,127.0.0.1"  # o ERP e o navegador do próprio tester não passam pelo proxy


def ambiente_saida(config: Configuracao) -> dict[str, str]:
    """O ambiente do processo `docker run`: o `-e NOME` do comando lê daqui o host e a porta do banco."""
    return {**ambiente_minimo(), "BANCO_HOST": config.banco_host, "BANCO_PORTA": str(config.banco_porta)}


def ambiente_da_saida() -> dict[str, str]:
    """O que o tester recebe no ambiente para sair pela saída: o proxy HTTPS e o banco."""
    return {"HTTPS_PROXY": URL_DO_PROXY, "https_proxy": URL_DO_PROXY, "NO_PROXY": SEM_PROXY, "no_proxy": SEM_PROXY,
            "QA_BANCO_HOST": APELIDO_SAIDA, "QA_BANCO_PORTA": str(PORTA_BANCO_SAIDA)}


def comando_saida(config: Configuracao, rodada: "NomeDaRodada") -> list[str]:
    """`docker run -d` na `bridge`, sem porta publicada: só a rede da rodada chega ao proxy e ao banco por ele."""
    return [
        "docker", "run", "-d", "--name", rodada.saida(), "--network", "bridge",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
        "--memory", MEMORIA_SAIDA, "--memory-swap", MEMORIA_SAIDA,
        "-e", "BANCO_HOST", "-e", "BANCO_PORTA",
        IMAGEM_SAIDA_QA,
    ]


@contextlib.contextmanager
def saida_no_ar(config: Configuracao, rodada: "NomeDaRodada", docker: "Docker") -> Iterator[None]:
    """A saída no ar durante o `with`, ligada à rede da rodada (que já precisa existir) com o apelido `saida`.
    Falha do Docker é `Infra`; o container sai no fim, também com erro, e a sobra de uma rodada interrompida sai
    antes de subir."""
    docker.tentar(["docker", "rm", "-f", rodada.saida()])
    try:
        docker.rodar(comando_saida(config, rodada), ambiente_saida(config))
        docker.rodar(["docker", "network", "connect", "--alias", APELIDO_SAIDA, rodada.rede(), rodada.saida()])
        yield
    finally:
        docker.tentar(["docker", "rm", "-f", rodada.saida()])

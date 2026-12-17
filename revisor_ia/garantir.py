"""Na partida, o que a máquina precisa ter para as etapas ligadas: o Docker no ar, as imagens e, com o teste de
usuário, a pasta da máquina (`REVISOR_DIR_BASE`)."""

import subprocess

from .config import (
    IMAGEM_AGENTE,
    IMAGEM_ERP_QA,
    IMAGEM_SAIDA_QA,
    IMAGEM_TESTER,
    Configuracao,
    ConfiguracaoInvalida,
    Locais,
    na_maquina,
)
from .erp_qa import Docker

IMAGENS_DA_REVISAO = (IMAGEM_AGENTE,)
IMAGENS_DO_TESTE = (IMAGEM_TESTER, IMAGEM_ERP_QA, IMAGEM_SAIDA_QA)
COMO_PREPARAR = 'rode scripts/preparar-maquina.ps1 (no Linux, os comandos da seção "Rodar pelo PyCharm" do README)'
FALTA_DOCKER = "o Docker não respondeu a `docker version`: abra o Docker Desktop (no Linux, suba o serviço docker)"
FALTA_DIR_BASE = ("REVISOR_DIR_BASE está vazio e REVISOR_TESTE_USUARIO=true: o teste de usuário só roda direto "
                  "na máquina (PyCharm), não pelo docker compose")


def faltas_do_ambiente(config: Configuracao, lugar: Locais, docker: Docker) -> list[str]:
    """Uma frase por falta, com o que fazer; vazia se a máquina está pronta."""
    return _faltas_da_pasta(config, lugar) + _faltas_do_docker(config, docker)


def exigir_ambiente(config: Configuracao, lugar: Locais, docker: Docker) -> None:
    faltas = faltas_do_ambiente(config, lugar, docker)
    if faltas:
        raise ConfiguracaoInvalida("a máquina não está pronta: " + "; ".join(faltas))


def _faltas_da_pasta(config: Configuracao, lugar: Locais) -> list[str]:
    if config.teste_usuario and not na_maquina(lugar):
        return [FALTA_DIR_BASE]
    return []


def _faltas_do_docker(config: Configuracao, docker: Docker) -> list[str]:
    """Com o Docker parado, conferir imagem só repetiria a mesma falta."""
    if not _deu_certo(docker.tentar(["docker", "version", "--format", "{{.Server.Version}}"])):
        return [FALTA_DOCKER]
    return [f"falta a imagem {imagem}: {COMO_PREPARAR}" for imagem in _imagens(config) if not _existe(docker, imagem)]


def _imagens(config: Configuracao) -> tuple[str, ...]:
    if config.teste_usuario:
        return IMAGENS_DA_REVISAO + IMAGENS_DO_TESTE
    return IMAGENS_DA_REVISAO


def _existe(docker: Docker, imagem: str) -> bool:
    return _deu_certo(docker.tentar(["docker", "image", "inspect", "--format", "{{.Id}}", imagem]))


def _deu_certo(resultado: subprocess.CompletedProcess[str] | None) -> bool:
    return resultado is not None and resultado.returncode == 0

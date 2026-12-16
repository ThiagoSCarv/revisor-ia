"""O ERP da branch no ar para o teste de usuário: a rede da rodada, a worktree do ERP, o container e a espera do
pronto.

O container roda a imagem `revisor-ia-erp-qa` (`erp-qa/`): copia a fonte, montada só para leitura, compila e sobe
o Jetty. A senha de escrita do banco chega por `-e NOME`, com o valor no ambiente do `docker` e nunca na linha de
comando. O que `erp_no_ar` cria some no fim, mesmo com erro; o que sobrar de um crash, `agente.remover_orfaos`
(containers e rede) e `limpar_sobras` (worktrees em `qa/`) apagam no começo do ciclo seguinte.
"""

import contextlib
import http.client
import os
import re
import shutil
import subprocess
import time
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

from .agente import ErroDocker, ambiente_minimo
from .config import (
    IMAGEM_ERP_QA,
    PREFIXO_ERP,
    PREFIXO_NOVNC,
    PREFIXO_REDE,
    PREFIXO_SAIDA,
    PREFIXO_TESTER,
    Configuracao,
    locais,
)
from .constantes import LIMITE_MENSAGEM_ERRO
from .novnc_qa import novnc_no_ar
from .preparador import ErroGit, Git, limpar_worktree
from .saida_qa import saida_no_ar
from .vigia import Pendente

# Comparados sem diferenciar maiúsculas: Maven, npm, rede, disco e o banco do ERP, nada que a branch controle.
SINAIS_DE_INFRA = tuple(sinal.lower() for sinal in (
    "Could not resolve dependencies", "Could not transfer artifact", "Connection refused", "UnknownHostException",
    "No space left on device", "ENOTFOUND", "EAI_AGAIN", "ETIMEDOUT", "ECONNRESET", "ECONNREFUSED", "ENOSPC",
    "failed, reason:", "Communications link failure", "connect timed out", "NoRouteToHostException",
    "Access denied for user",
))
PADRAO_RODADA = re.compile(r"[a-z0-9][a-z0-9-]*")
PASTA_QA = "qa"  # <dir_trabalho>/qa/<rodada>/: as worktrees do teste de usuário de uma rodada
PASTA_DO_TESTE = "teste"
DIGITOS_DA_DATA = 14  # AAAAMMDDhhmmss
APELIDO_NA_REDE = "erp"
PORTA_INTERNA = 8080
TETO_BOOT_S = 600
INTERVALO_PRONTO_S = 5
TIMEOUT_PEDIDO_S = 5
CAMINHO_PRONTO = "/wicket"
DIR_FONTE = "/fonte"
SETTINGS_NO_CONTAINER = "/run/erp-qa/settings.xml"
VOLUME_MAVEN = "revisor-maven"
VOLUME_NODE = "revisor-node"
MEMORIA_ERP = "6g"
TIMEOUT_DOCKER_S = 120
LINHAS_DO_LOG = 200
FORMATO_ESTADO = "{{.State.Running}} {{.State.OOMKilled}} {{.State.ExitCode}}"
CAMPOS_DO_ESTADO = 3
CODIGO_MORTO_PELO_KERNEL = "137"  # SIGKILL: o OOM killer do kernel ou o limite de memória do container
MOTIVO_TETO = (f"o ERP não respondeu em {TETO_BOOT_S} s com o container no ar (cache frio, disco ou rede lentos), "
               "sem culpa da branch")
MOTIVO_SEM_MEMORIA = "o container do ERP foi morto por falta de memória"
MOTIVO_DOCKER_MUDO = "o Docker não informou o estado do container do ERP"
MSG_SEM_BASE = ("o ERP da branch só sobe com REVISOR_DIR_BASE (modo PyCharm): no modo container, a pasta de "
                "trabalho é um volume que o docker run do host não monta")
# Sem proxy: um HTTP_PROXY da máquina mandaria o pedido a 127.0.0.1 para o proxy.
ABRIR_SEM_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


class FalhaDoErp(Exception):
    """O ERP da branch não ficou pronto. `log` é o fim do log do container; a mensagem é só o finalzinho dele."""

    def __init__(self, log: str):
        super().__init__(log.strip()[-LIMITE_MENSAGEM_ERRO:])
        self.log = log
        self.aviso_banco: str | None = None  # a bancada preenche com o falha_ao_devolver do banco, se houver


class Infra(FalhaDoErp):
    """Artifactory, rede, disco ou Docker: a etapa sobe sem publicar, e o ciclo conta a tentativa."""


class ErpNaoSubiu(FalhaDoErp):
    """O container parou sem sinal de infra (a branch não compila ou o ERP caiu ao subir): vira achado bloqueante
    (`TESTE_REPROVADO`)."""


def classificar_falha(log: str) -> type[FalhaDoErp]:
    """`Infra` quando o log está vazio (o Docker não o entregou) ou tem sinal de rede, dependência ou disco; senão,
    a culpa é da branch."""
    minusculo = log.lower()
    if not minusculo.strip():
        return Infra
    if any(sinal in minusculo for sinal in SINAIS_DE_INFRA):
        return Infra
    return ErpNaoSubiu


@dataclass(frozen=True)
class EstadoDoContainer:
    """O `docker inspect -f FORMATO_ESTADO` do container do ERP quando a espera desistiu: "rodando oom código"."""
    saida: str

    def motivo_de_infra(self) -> str:
        """O que tira a culpa da branch (teto com o container no ar, falta de memória, Docker mudo); vazio se nada
        tirar."""
        partes = self.saida.split()
        if len(partes) != CAMPOS_DO_ESTADO:
            return MOTIVO_DOCKER_MUDO
        rodando, sem_memoria, codigo = partes
        if rodando == "true":
            return MOTIVO_TETO
        if sem_memoria == "true" or codigo == CODIGO_MORTO_PELO_KERNEL:
            return MOTIVO_SEM_MEMORIA
        return ""


def falha_do_erp(log: str, estado: EstadoDoContainer) -> FalhaDoErp:
    """`Infra` se o estado do container ou o log tirarem a culpa da branch; senão, `ErpNaoSubiu`."""
    motivo = estado.motivo_de_infra()
    if motivo:
        return Infra(f"{log}\n{motivo}")
    return classificar_falha(log)(log)


@dataclass(frozen=True)
class NomeDaRodada:
    """A rodada num nome que cabe em container, rede e pasta: `proj-1-20261214100000`."""
    valor: str

    def __post_init__(self) -> None:
        if not PADRAO_RODADA.fullmatch(self.valor):
            raise ValueError(f"nome de rodada fora do padrão {PADRAO_RODADA.pattern}: {self.valor!r}")

    @classmethod
    def da_pendente(cls, pendente: Pendente) -> "NomeDaRodada":
        digitos = re.sub(r"\D", "", pendente.data_transicao)[:DIGITOS_DA_DATA]
        return cls(f"{pendente.chave.lower()}-{digitos}")

    def container(self) -> str:
        return f"{PREFIXO_ERP}{self.valor}"

    def rede(self) -> str:
        return f"{PREFIXO_REDE}{self.valor}"

    def saida(self) -> str:
        return f"{PREFIXO_SAIDA}{self.valor}"

    def tester(self, papel: str) -> str:
        return f"{PREFIXO_TESTER}{self.valor}-{papel}"

    def novnc(self) -> str:
        return f"{PREFIXO_NOVNC}{self.valor}"

    def pasta_do_teste(self, dir_trabalho: str) -> str:
        """A pasta que o tester monta em /rodada: plano, specs, evidências e relatórios."""
        return os.path.join(dir_trabalho, PASTA_QA, self.valor, PASTA_DO_TESTE)

    def pasta_do_erp(self, dir_trabalho: str) -> str:
        return os.path.join(dir_trabalho, PASTA_QA, self.valor, "erp")


@dataclass(frozen=True)
class UrlsDoErp:
    interna: str  # a do tester, dentro da rede da rodada
    externa: str  # a do host: checagem do pronto e depuração


def urls_do_erp(config: Configuracao) -> UrlsDoErp:
    return UrlsDoErp(interna=f"http://{APELIDO_NA_REDE}:{PORTA_INTERNA}",
                     externa=f"http://127.0.0.1:{config.porta_erp_qa}")


@dataclass(frozen=True)
class Relogio:
    """O tempo da espera; os testes trocam por um que não espera de verdade."""
    agora: Callable[[], float] = time.monotonic
    dormir: Callable[[float], None] = time.sleep


RELOGIO_REAL = Relogio()


def _status(url: str, abrir: Callable[..., Any]) -> int:
    resposta = abrir(url, timeout=TIMEOUT_PEDIDO_S)
    resposta.close()
    return int(resposta.status)


def responde_200(url: str, abrir: Callable[..., Any] = ABRIR_SEM_PROXY) -> bool:
    """Só 200 conta: 404, 503 do Jetty subindo, conexão recusada ou fechada e timeout são "ainda não"."""
    try:
        return _status(url, abrir) == HTTPStatus.OK
    except (OSError, http.client.HTTPException):
        return False


def _tentativas(limite: float, vivo: Callable[[], bool], relogio: Relogio) -> Iterator[None]:
    """Uma vez por tentativa, enquanto há tempo e o container vive; dorme entre uma tentativa e a seguinte."""
    while relogio.agora() < limite and vivo():
        yield
        relogio.dormir(INTERVALO_PRONTO_S)


def aguardar_pronto(url: str, teto_s: int, vivo: Callable[[], bool] = lambda: True,
                    abrir: Callable[..., Any] = ABRIR_SEM_PROXY, relogio: Relogio = RELOGIO_REAL) -> bool:
    """Espera `url` responder 200 por até `teto_s` segundos. Para na hora se `vivo()` ficar falso: um build que
    quebrou não espera o teto."""
    limite = relogio.agora() + teto_s
    return any(responde_200(url, abrir) for _ in _tentativas(limite, vivo, relogio))


def url_jdbc(config: Configuracao) -> str:
    """A mesma conexão de `banco_erp.conectar_pymysql`: TLS obrigatório, sem conferir o certificado."""
    return (f"jdbc:mysql://{config.banco_host}:{config.banco_porta}/{config.banco_schema}"
            "?sslMode=REQUIRED&characterEncoding=UTF-8")


def ambiente_erp(config: Configuracao) -> dict[str, str]:
    """O ambiente do processo `docker run`: o `-e NOME` do comando lê daqui o valor, que não aparece na linha."""
    return {**ambiente_minimo(), "DB_URL": url_jdbc(config), "DB_USER": config.banco_usuario,
            "DB_PASS": config.banco_senha}


def comando_erp(config: Configuracao, rodada: NomeDaRodada, pasta_do_erp: str) -> list[str]:
    """`docker run -d` sem `--rm`: o log continua legível depois que o container morre; quem remove é `erp_no_ar`.
    Sobe na `bridge`, que tem saída (Artifactory, npm, banco) e publica a porta; a rede da rodada, `--internal`,
    não faz nenhuma das duas, e o ERP entra nela depois, pelo `docker network connect`."""
    return [
        "docker", "run", "-d", "--name", rodada.container(), "--network", "bridge",
        "--publish", f"127.0.0.1:{config.porta_erp_qa}:{PORTA_INTERNA}",
        "--memory", MEMORIA_ERP, "--memory-swap", MEMORIA_ERP, "--security-opt", "no-new-privileges",
        "-v", f"{pasta_do_erp}:{DIR_FONTE}:ro",
        # --mount, e não -v: se o arquivo sumir, o docker run falha em vez de criar uma pasta no lugar
        "--mount", f"type=bind,src={config.maven_settings},dst={SETTINGS_NO_CONTAINER},readonly",
        "-v", f"{VOLUME_MAVEN}:/root/.m2", "-v", f"{VOLUME_NODE}:/root/.npm",
        "-e", "DB_URL", "-e", "DB_USER", "-e", "DB_PASS",
        IMAGEM_ERP_QA,
    ]


class Docker:
    """Os comandos `docker` do ERP, com o ambiente mínimo e timeout. Um `docker` que não executa (ausente ou
    travado) é `ErroDocker`, erro global; um comando que devolve código diferente de zero é `Infra`."""

    def __init__(self, executar: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run):
        self.executar = executar

    def rodar(self, linha: list[str], ambiente: dict[str, str] | None = None) -> str:
        resultado = self._executar(linha, ambiente or ambiente_minimo())
        if resultado.returncode != 0:
            raise Infra(f"{' '.join(linha[:3])}: {resultado.stderr}")
        return resultado.stdout

    def tentar(self, linha: list[str]) -> subprocess.CompletedProcess[str] | None:
        """Para limpeza e consulta: nunca levanta."""
        with contextlib.suppress(ErroDocker):
            return self._executar(linha, ambiente_minimo())
        return None

    def inspecionar(self, nome: str, formato: str) -> str:
        """A saída do `docker inspect -f`; vazia se o Docker não respondeu ou não achou o container."""
        return self._saida(["docker", "inspect", "-f", formato, nome]).strip()

    def vivo(self, nome: str) -> bool:
        """Só um "false" do Docker para a espera: um `inspect` que falhou não é container morto."""
        return self.inspecionar(nome, "{{.State.Running}}") != "false"

    def fim_do_log(self, nome: str) -> str:
        """O fim do log (saída e erro do container); vazio se o `docker logs` falhou."""
        return self._saida(["docker", "logs", "--tail", str(LINHAS_DO_LOG), nome], com_erro=True)

    def _saida(self, linha: list[str], com_erro: bool = False) -> str:
        resultado = self.tentar(linha)
        if resultado is None or resultado.returncode != 0:
            return ""
        return resultado.stdout + (resultado.stderr if com_erro else "")

    def _executar(self, linha: list[str], ambiente: dict[str, str]) -> subprocess.CompletedProcess[str]:
        try:
            return self.executar(linha, capture_output=True, encoding="utf-8", errors="replace", env=ambiente,
                                 timeout=TIMEOUT_DOCKER_S)
        except (subprocess.TimeoutExpired, OSError) as erro:
            raise ErroDocker(f"{' '.join(linha[:3])}: {erro}") from erro


def _pasta_no_host(rodada: NomeDaRodada) -> str:
    """Só no modo PyCharm a pasta de trabalho é um caminho do host, que o `docker run -v` consegue montar."""
    lugar = locais()
    if lugar.origem_trabalho != lugar.dir_trabalho:
        raise Infra(MSG_SEM_BASE)
    return rodada.pasta_do_erp(lugar.dir_trabalho)


def _criar_worktree(git: Git, head: str, pasta: str) -> None:
    """A árvore inteira da branch, com `CLAUDE.md` e arquivos de segredo: quem a lê é o build, não um agente. Sem
    conversão de fim de linha: os scripts chegam com LF ao container Linux, mesmo de um git do Windows."""
    os.makedirs(os.path.dirname(pasta), exist_ok=True)
    git("-c", "core.autocrlf=false", "worktree", "add", "--detach", pasta, head)


def _limpar(docker: Docker, git: Git, rodada: NomeDaRodada, pasta: str) -> None:
    """Containers (ERP e saída), worktree e rede, nessa ordem (a rede só sai sem container ligado). Nunca levanta,
    para não esconder o erro de quem chamou."""
    docker.tentar(["docker", "rm", "-f", rodada.container(), rodada.saida()])
    _remover_worktree(git, pasta)
    with contextlib.suppress(OSError):  # a pasta da rodada, se ficou vazia
        os.rmdir(os.path.dirname(pasta))
    docker.tentar(["docker", "network", "rm", rodada.rede()])


def _remover_worktree(git: Git, pasta: str) -> None:
    with contextlib.suppress(ErroGit):
        limpar_worktree(git, pasta)


def _subpastas(pasta: str) -> list[str]:
    if not os.path.isdir(pasta):
        return []
    return [os.path.join(pasta, nome) for nome in sorted(os.listdir(pasta))]


def _limpar_pasta_da_rodada(git: Git, pasta: str) -> None:
    for worktree in _subpastas(pasta):
        _remover_worktree(git, worktree)
    shutil.rmtree(pasta, ignore_errors=True)


def limpar_sobras(git: Git) -> None:
    """Apaga as worktrees e as pastas que rodadas interrompidas deixaram em `<dir_trabalho>/qa/`. Roda no começo
    do ciclo, sob a trava e depois de `agente.remover_orfaos`: não há rodada no ar nem container montando a pasta.
    Nunca levanta."""
    for pasta in _subpastas(os.path.join(locais().dir_trabalho, PASTA_QA)):
        _limpar_pasta_da_rodada(git, pasta)


def _esperar_pronto(config: Configuracao, rodada: NomeDaRodada, docker: Docker, esperar) -> UrlsDoErp:
    """As URLs, se o `/wicket` responder 200 no teto; senão, o estado e o fim do log do container decidem a
    exceção."""
    urls = urls_do_erp(config)
    if esperar(f"{urls.externa}{CAMINHO_PRONTO}", TETO_BOOT_S, lambda: docker.vivo(rodada.container())):
        return urls
    estado = EstadoDoContainer(docker.inspecionar(rodada.container(), FORMATO_ESTADO))
    raise falha_do_erp(docker.fim_do_log(rodada.container()), estado)


@contextlib.contextmanager
def _rede_da_rodada(docker: Docker, git: Git, rodada: NomeDaRodada, pasta: str) -> Iterator[None]:
    """A rede `--internal` da rodada, sem saída. Ela, os containers e a worktree saem no fim, também com erro; a
    sobra de uma rodada interrompida sai antes de criar."""
    _limpar(docker, git, rodada, pasta)
    try:
        docker.rodar(["docker", "network", "create", "--internal", rodada.rede()])
        yield
    finally:
        _limpar(docker, git, rodada, pasta)


def _subir_erp(config: Configuracao, git: Git, head: str, rodada: NomeDaRodada, docker: Docker, pasta: str,
               esperar) -> UrlsDoErp:
    _criar_worktree(git, head, pasta)
    docker.rodar(comando_erp(config, rodada, pasta), ambiente_erp(config))
    docker.rodar(["docker", "network", "connect", "--alias", APELIDO_NA_REDE, rodada.rede(), rodada.container()])
    return _esperar_pronto(config, rodada, docker, esperar)


@contextlib.contextmanager
def erp_no_ar(config: Configuracao, git: Git, head: str, rodada: NomeDaRodada, executar=subprocess.run,
              esperar=aguardar_pronto) -> Iterator[UrlsDoErp]:
    """A rodada no ar durante o `with`: a rede `revisor-qa-<rodada>` (`--internal`), a saída restrita
    (`saida_qa`), o repasse do noVNC (`novnc_qa`, só com janelas) e o ERP do commit `head`, que roda na `bridge` e
    entra na rede com o apelido `erp`. Sobe `Infra` ou `ErpNaoSubiu` se não ficar pronto. Tudo sai no fim, também
    com erro."""
    docker = Docker(executar)
    pasta = _pasta_no_host(rodada)
    with (_rede_da_rodada(docker, git, rodada, pasta), saida_no_ar(config, rodada, docker),
          novnc_no_ar(config, rodada, docker)):
        yield _subir_erp(config, git, head, rodada, docker, pasta, esperar)

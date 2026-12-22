"""O agente em container: o `docker` do serviço e as tentativas do `claude -p`."""
import os
import subprocess
from collections.abc import Callable
from typing import Any

from .config import (DIR_WORKTREE, IMAGEM_AGENTE, PREFIXO_AGENTE, SETTINGS_AGENTE, TENTATIVAS_AGENTE, TIMEOUT_AGENTE_S,
                     VOLUME_TRABALHO, Configuracao)
from .erros import ErroDocker, FalhaRevisao, TetoPassos
from .modelos import Metricas
from .resposta import RespostaClaude, SchemaDaResposta
from .util import truncar

Executar = Callable[[list[str], str, dict[str, str]], tuple[int | None, str, str]]

TIMEOUT_REMOCAO_S = 60
FERRAMENTAS = "Read,Grep,Glob"
CODIGOS_ERRO_DOCKER = (125, 126, 127)
VARIAVEIS_DO_DOCKER = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONFIG")
ISOLAMENTO_DO_CONTAINER = (
    "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "256", "--user", "10001:10001",
    "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
    "--tmpfs", "/home/agente:rw,uid=10001,gid=10001,size=256m",
    "-v", f"{VOLUME_TRABALHO}:/trabalho:ro", "-w", DIR_WORKTREE,
    "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "LANG=C.UTF-8",
)
RESTRICOES_DO_CLAUDE = (
    "--tools", FERRAMENTAS, "--disallowedTools", "mcp__*",
    "--setting-sources", "project", "--strict-mcp-config", "--settings", SETTINGS_AGENTE,
    "--permission-mode", "dontAsk",
)


class ContainerDocker:
    """Roda o `docker` do serviço: o container do agente, com prazo, e a limpeza dos que sobraram."""

    def __init__(self, executar_comando: Callable[..., Any] = subprocess.run):
        self._executar_comando = executar_comando

    def executar(self, comando: list[str], prompt: str, ambiente: dict[str, str]) -> tuple[int | None, str, str]:
        try:
            resultado = self._executar_comando(comando, input=prompt, capture_output=True, encoding="utf-8",
                                               errors="replace", env=ambiente, timeout=TIMEOUT_AGENTE_S)
        except subprocess.TimeoutExpired:
            self._remover_apos_o_prazo(comando[comando.index("--name") + 1], ambiente)
            return None, "", f"agente passou de {TIMEOUT_AGENTE_S} s"
        return resultado.returncode, resultado.stdout, resultado.stderr

    def remover_orfaos(self) -> None:
        opcoes = _opcoes_de_remocao(_ambiente_minimo())
        try:
            listagem = self._executar_comando(["docker", "ps", "-aq", "--filter", f"name={PREFIXO_AGENTE}"], **opcoes)
            self._remover_todos((listagem.stdout or "").split(), opcoes)
        except (subprocess.SubprocessError, OSError):
            pass

    def _remover_todos(self, identificadores: list[str], opcoes: dict[str, Any]) -> None:
        for identificador in identificadores:
            self._executar_comando(["docker", "rm", "-f", identificador], **opcoes)

    def _remover_apos_o_prazo(self, nome: str, ambiente: dict[str, str]) -> None:
        try:
            self._executar_comando(["docker", "rm", "-f", nome], **_opcoes_de_remocao(ambiente))
        except (subprocess.TimeoutExpired, OSError):
            pass


remover_orfaos = ContainerDocker().remover_orfaos


class Tentativas:
    """As tentativas que falharam numa execução do agente: a soma das métricas e o motivo da última."""

    def __init__(self) -> None:
        self._metricas = Metricas()
        self._motivo = ""

    def falhou(self, erro: FalhaRevisao, codigo: int | None, saida_padrao: str, saida_erro: str) -> None:
        motivo = str(erro) if saida_padrao.strip() else truncar(saida_erro) or str(erro)
        self._metricas = self._metricas + erro.metricas
        self._motivo = f"código {codigo}: {motivo}"

    def estourou(self, erro: TetoPassos) -> TetoPassos:
        return TetoPassos(self._metricas + erro.metricas)

    def concluiu(self, metricas: Metricas) -> Metricas:
        return self._metricas + metricas

    def desistir(self) -> FalhaRevisao:
        return FalhaRevisao(self._motivo, self._metricas)


class AgenteDocker:
    """Roda o `claude -p` num container isolado, com até `TENTATIVAS_AGENTE` tentativas."""

    def __init__(self, config: Configuracao, executar: Executar | None = None):
        self._config = config
        self._executar = executar or ContainerDocker().executar

    def rodar(self, prompt: str, nome: str, schema: SchemaDaResposta) -> tuple[dict, Metricas]:
        tentativas = Tentativas()
        numeros = range(1, TENTATIVAS_AGENTE + 1)
        respostas = (self._tentar(f"{nome}-t{numero}", prompt, schema, tentativas) for numero in numeros)
        resposta = next((resposta for resposta in respostas if resposta is not None), None)
        if resposta is None:
            raise tentativas.desistir()
        return resposta

    def _tentar(self, nome: str, prompt: str, schema: SchemaDaResposta,
                tentativas: Tentativas) -> tuple[dict, Metricas] | None:
        """Devolve a resposta válida, ou `None` quando a falha ficou registrada em `tentativas`."""
        ambiente = {**_ambiente_minimo(), "CLAUDE_CODE_OAUTH_TOKEN": self._config.oauth_claude}
        codigo, saida_padrao, saida_erro = self._executar(_comando(self._config, nome, schema), prompt, ambiente)
        if codigo in CODIGOS_ERRO_DOCKER:
            raise ErroDocker(truncar(saida_erro))
        try:
            estruturada, metricas = _interpretada(saida_padrao, schema)
        except TetoPassos as erro:
            raise tentativas.estourou(erro) from None
        except FalhaRevisao as erro:
            tentativas.falhou(erro, codigo, saida_padrao, saida_erro)
            return None
        return estruturada, tentativas.concluiu(metricas)


def _interpretada(saida_padrao: str, schema: SchemaDaResposta) -> tuple[dict, Metricas]:
    resposta = RespostaClaude.de_texto(saida_padrao)
    return resposta.interpretada(schema)


def _comando(config: Configuracao, nome: str, schema: SchemaDaResposta) -> list[str]:
    return [
        "docker", "run", "--rm", "-i", "--name", nome, *ISOLAMENTO_DO_CONTAINER, IMAGEM_AGENTE,
        "claude", "-p", "--model", config.modelo, "--effort", config.effort,
        "--max-turns", str(config.max_turns), "--output-format", "json", *schema.opcoes_do_claude(),
        *RESTRICOES_DO_CLAUDE,
    ]


def _ambiente_minimo() -> dict[str, str]:
    return {nome: valor for nome, valor in os.environ.items() if nome in VARIAVEIS_DO_DOCKER}


def _opcoes_de_remocao(ambiente: dict[str, str]) -> dict[str, Any]:
    return {"capture_output": True, "encoding": "utf-8", "env": ambiente, "timeout": TIMEOUT_REMOCAO_S}

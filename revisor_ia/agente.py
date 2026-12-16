"""Execução de um `claude -p` em container só de leitura, comum a todas as etapas (revisão, verificação, migração,
teste de usuário): monta o comando, roda com o prompt no stdin, interpreta o JSON final e tenta de novo."""

import contextlib
import json
import os
import re
import subprocess
from pathlib import Path

from jsonschema import Draft202012Validator

from .config import (
    DIR_CATALOGOS_AGENTE,
    DIR_TRABALHO_AGENTE,
    DIR_WORKTREE_AGENTE,
    IMAGEM_AGENTE,
    PREFIXO_AGENTE,
    PREFIXO_ERP,
    PREFIXO_NOVNC,
    PREFIXO_REDE,
    PREFIXO_SAIDA,
    PREFIXO_TESTER,
    SETTINGS_AGENTE,
    TENTATIVAS_AGENTE,
    TIMEOUT_AGENTE_S,
    Configuracao,
    locais,
)
from .constantes import STATUS_HTTP_AUTENTICACAO, STATUS_HTTP_LIMITE
from .modelos import Metricas
from .util import truncar

PADRAO_LIMITE = re.compile(r"usage limit|limit reached|rate limit|limite de uso|hit your .*limit|· resets",
                           re.IGNORECASE)
PADRAO_AUTENTICACAO = re.compile(r"invalid api key|oauth token|please run /login|authentication", re.IGNORECASE)
MOTIVO_AUTENTICACAO = "autenticação do Claude recusada"
TIMEOUT_REMOCAO_S = 60
FERRAMENTAS = "Read,Grep,Glob"
CODIGOS_ERRO_DOCKER = (125, 126, 127)
VARIAVEIS_DO_DOCKER = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONFIG",
                       "SYSTEMROOT", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "TEMP", "TMP")
PREFIXOS_DE_CONTAINER = (PREFIXO_AGENTE, PREFIXO_TESTER, PREFIXO_ERP, PREFIXO_SAIDA, PREFIXO_NOVNC)


def _ids(saida: str) -> list[str]:
    return saida.split()


def _redes_da_rodada(saida: str) -> list[str]:
    """Das linhas "ID NOME" do `docker network ls`, só os IDs das redes cujo nome começa com `PREFIXO_REDE`: o
    filtro `name=` do Docker casa em qualquer ponto do nome."""
    pares = (linha.split() for linha in saida.splitlines())
    return [par[0] for par in pares if len(par) == 2 and par[1].startswith(PREFIXO_REDE)]


# (listagem, remoção, filtro) de cada órfão; as redes por último, porque `docker network rm` falha com container
# ligado. O `^` ancora o filtro de nome no começo: `meu-revisor-erp-x` não é nosso.
ORFAOS = (
    *((("docker", "ps", "-aq", "--filter", f"name=^{prefixo}"), ("docker", "rm", "-f"), _ids)
      for prefixo in PREFIXOS_DE_CONTAINER),
    (("docker", "network", "ls", "--format", "{{.ID}} {{.Name}}"), ("docker", "network", "rm"), _redes_da_rodada),
)


class LimiteUso(Exception):
    pass


class ErroDocker(Exception):
    pass


class TetoPassos(Exception):
    def __init__(self, metricas: Metricas):
        super().__init__("teto de passos atingido")
        self.metricas = metricas


class FalhaAgente(Exception):
    def __init__(self, motivo: str, metricas: Metricas):
        super().__init__(motivo)
        self.metricas = metricas


def carregar_schema(nome: str) -> tuple[str, Draft202012Validator]:
    schema = json.loads(Path(__file__).with_name(nome).read_text(encoding="utf-8"))
    return json.dumps(schema, separators=(",", ":")), Draft202012Validator(schema)


def _catalogos(catalogos: str | None) -> list[str]:
    """Os catálogos do teste de usuário, só para leitura; o revisor e o verificador não os recebem."""
    if not catalogos:
        return []
    return ["-v", f"{catalogos}:{DIR_CATALOGOS_AGENTE}:ro"]


def comando_docker(config: Configuracao, nome: str, schema_compacto: str, catalogos: str | None = None) -> list[str]:
    return [
        "docker", "run", "--rm", "-i", "--name", nome,
        "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "256", "--user", "10001:10001",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/home/agente:rw,uid=10001,gid=10001,size=256m",
        "-v", f"{locais().origem_trabalho}:{DIR_TRABALHO_AGENTE}:ro", *_catalogos(catalogos), "-w", DIR_WORKTREE_AGENTE,
        "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "LANG=C.UTF-8",
        IMAGEM_AGENTE,
        "claude", "-p", "--model", config.modelo, "--effort", config.effort,
        "--max-turns", str(config.max_turns), "--output-format", "json", "--json-schema", schema_compacto,
        "--tools", FERRAMENTAS, "--disallowedTools", "mcp__*",
        "--setting-sources", "project", "--strict-mcp-config", "--settings", SETTINGS_AGENTE,
        "--permission-mode", "dontAsk",
    ]


def para_stream_json(comando: list[str]) -> list[str]:
    """O mesmo comando com o fluxo de eventos no lugar do JSON único; o CLI só aceita `stream-json` com `--verbose`."""
    posicao = comando.index("--output-format")
    return [*comando[:posicao], "--output-format", "stream-json", "--verbose", *comando[posicao + 2:]]


def nome_do_container(comando: list[str]) -> str:
    return comando[comando.index("--name") + 1]


def mensagem_de_timeout(segundos: int) -> str:
    return f"agente passou de {segundos} s"


def remover_container(nome: str, ambiente: dict[str, str]) -> None:
    with contextlib.suppress(subprocess.TimeoutExpired, OSError):
        subprocess.run(["docker", "rm", "-f", nome], capture_output=True, encoding="utf-8", env=ambiente,
                       timeout=TIMEOUT_REMOCAO_S)


def ambiente_minimo() -> dict[str, str]:
    """Só o que o `docker` precisa para achar o daemon (e rodar no Windows); nenhum token nem senha."""
    return {nome: valor for nome, valor in os.environ.items() if nome in VARIAVEIS_DO_DOCKER}


def ambiente_docker(config: Configuracao) -> dict[str, str]:
    return {**ambiente_minimo(), "CLAUDE_CODE_OAUTH_TOKEN": config.oauth_claude}


def executar_docker(comando: list[str], prompt: str, ambiente: dict[str, str], timeout_s: int = TIMEOUT_AGENTE_S):
    nome = nome_do_container(comando)
    try:
        resultado = subprocess.run(comando, input=prompt, capture_output=True, encoding="utf-8", errors="replace",
                                   env=ambiente, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        remover_container(nome, ambiente)
        return None, "", mensagem_de_timeout(timeout_s)
    return resultado.returncode, resultado.stdout, resultado.stderr


def _remover_listados(executar_comando, orfao, opcoes) -> None:
    listagem, remocao, filtrar = orfao
    saida = executar_comando([*listagem], **opcoes)
    for identificador in filtrar(saida.stdout or ""):
        executar_comando([*remocao, identificador], **opcoes)


def _tentar_remover(executar_comando, orfao, opcoes) -> None:
    """Uma etapa da limpeza; o erro ou timeout dela não impede as outras."""
    with contextlib.suppress(subprocess.SubprocessError, OSError):
        _remover_listados(executar_comando, orfao, opcoes)


def remover_orfaos(executar_comando=subprocess.run) -> None:
    """Apaga o que uma rodada interrompida deixou: containers do agente (também o de uma janela fechada à mão), do
    tester, do ERP, de saída e do repasse do noVNC, e depois as redes da rodada. Roda no começo de cada ciclo, sob
    a trava: não há rodada no ar."""
    opcoes = {"capture_output": True, "encoding": "utf-8", "env": ambiente_minimo(), "timeout": TIMEOUT_REMOCAO_S}
    for orfao in ORFAOS:
        _tentar_remover(executar_comando, orfao, opcoes)


def metricas_de(resultado: dict) -> Metricas:
    uso = resultado.get("usage") or {}
    return Metricas(
        custo_usd=float(resultado.get("total_cost_usd") or 0),
        tokens_entrada=int(uso.get("input_tokens") or 0),
        tokens_saida=int(uso.get("output_tokens") or 0),
        cache_leitura=int(uso.get("cache_read_input_tokens") or 0),
        cache_gravacao=int(uso.get("cache_creation_input_tokens") or 0),
        passos=int(resultado.get("num_turns") or 0),
        duracao_ms=int(resultado.get("duration_ms") or 0),
    )


def _resultado_final(saida_padrao: str) -> dict:
    try:
        resultado = json.loads(saida_padrao)
    except json.JSONDecodeError:
        raise FalhaAgente("a saída do claude -p não é JSON", Metricas()) from None
    if isinstance(resultado, list):
        resultado = next((m for m in reversed(resultado) if isinstance(m, dict) and m.get("type") == "result"), {})
    if not isinstance(resultado, dict):
        raise FalhaAgente("a saída do claude -p não é um objeto", Metricas())
    return resultado


def interpretar(saida_padrao: str, validador: Draft202012Validator) -> tuple[dict, Metricas]:
    resultado = _resultado_final(saida_padrao)
    metricas = metricas_de(resultado)
    if resultado.get("subtype") == "error_max_turns":
        raise TetoPassos(metricas)
    texto = " ".join([str(resultado.get("result") or ""), *(str(e) for e in resultado.get("errors") or [])])
    if resultado.get("is_error"):
        status = resultado.get("api_error_status")
        if status == STATUS_HTTP_LIMITE or PADRAO_LIMITE.search(texto):
            raise LimiteUso(truncar(texto))
        if status in STATUS_HTTP_AUTENTICACAO or PADRAO_AUTENTICACAO.search(texto):
            raise ErroDocker(MOTIVO_AUTENTICACAO)
    estruturada = resultado.get("structured_output")
    if resultado.get("subtype") != "success" or resultado.get("is_error") or estruturada is None:
        raise FalhaAgente(truncar(texto) or truncar(str(resultado.get("subtype"))), metricas)
    erros = [erro.message for erro in validador.iter_errors(estruturada)]
    if erros:
        raise FalhaAgente(truncar("JSON fora do schema: " + "; ".join(erros)), metricas)
    return estruturada, metricas


def executar_uma_vez(executar, comando: list[str], prompt: str, ambiente: dict[str, str],
                     validador: Draft202012Validator) -> tuple[dict, Metricas]:
    """Uma tentativa só, para a sessão que muda o mundo: o tester cria dados no banco e leva até uma hora."""
    codigo, saida_padrao, saida_erro = executar(comando, prompt, ambiente)
    if codigo in CODIGOS_ERRO_DOCKER:
        raise ErroDocker(truncar(saida_erro))
    if not saida_padrao.strip():
        raise FalhaAgente(f"código {codigo}: {truncar(saida_erro) or 'sem saída'}", Metricas())
    return interpretar(saida_padrao, validador)


def executar_agente(config: Configuracao, prompt: str, nome: str, schema_compacto: str,
                    validador: Draft202012Validator, executar=executar_docker,
                    catalogos: str | None = None) -> tuple[dict, Metricas]:
    ambiente = ambiente_docker(config)
    total = Metricas()
    motivo = ""
    for tentativa in range(1, TENTATIVAS_AGENTE + 1):
        comando = comando_docker(config, f"{nome}-t{tentativa}", schema_compacto, catalogos)
        codigo, saida_padrao, saida_erro = executar(comando, prompt, ambiente)
        if codigo in CODIGOS_ERRO_DOCKER:
            raise ErroDocker(truncar(saida_erro))
        try:
            estruturada, metricas = interpretar(saida_padrao, validador)
        except TetoPassos as erro:
            total.somar(erro.metricas)
            raise TetoPassos(total) from None
        except FalhaAgente as erro:
            total.somar(erro.metricas)
            motivo = str(erro)
            if not saida_padrao.strip():
                motivo = truncar(saida_erro) or motivo
            motivo = f"código {codigo}: {motivo}"
            continue
        total.somar(metricas)
        return estruturada, total
    raise FalhaAgente(motivo, total)

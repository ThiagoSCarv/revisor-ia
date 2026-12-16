import copy
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from jsonschema import Draft202012Validator

from .config import (DIR_TRABALHO_AGENTE, DIR_WORKTREE_AGENTE, IMAGEM_AGENTE, PREFIXO_AGENTE, SETTINGS_AGENTE,
                     TENTATIVAS_AGENTE, TIMEOUT_AGENTE_S, Configuracao, locais)
from .modelos import Metricas
from .util import rebaixado, truncar
from .constantes import STATUS_HTTP_AUTENTICACAO, STATUS_HTTP_LIMITE, Gravidade


def carregar_schema(nome: str) -> tuple[str, Draft202012Validator]:
    schema = json.loads(Path(__file__).with_name(nome).read_text(encoding="utf-8"))
    return json.dumps(schema, separators=(",", ":")), Draft202012Validator(schema)


SCHEMA_COMPACTO, VALIDADOR = carregar_schema("schema_saida.json")
PADRAO_LIMITE = re.compile(r"usage limit|limit reached|rate limit|limite de uso|hit your .*limit|· resets",
                           re.IGNORECASE)
PADRAO_AUTENTICACAO = re.compile(r"invalid api key|oauth token|please run /login|authentication", re.IGNORECASE)
MOTIVO_AUTENTICACAO = "autenticação do Claude recusada"
TIMEOUT_REMOCAO_S = 60
FERRAMENTAS = "Read,Grep,Glob"
CODIGOS_ERRO_DOCKER = (125, 126, 127)
VARIAVEIS_DO_DOCKER = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONFIG",
                       "SYSTEMROOT", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "TEMP", "TMP")


class LimiteUso(Exception):
    pass


class ErroDocker(Exception):
    pass


class TetoPassos(Exception):
    def __init__(self, metricas: Metricas):
        super().__init__("teto de passos atingido")
        self.metricas = metricas


class FalhaRevisao(Exception):
    def __init__(self, motivo: str, metricas: Metricas):
        super().__init__(motivo)
        self.metricas = metricas


@dataclass
class ResultadoRevisao:
    saida: dict
    metricas: Metricas


def comando_docker(config: Configuracao, nome: str, schema_compacto: str = SCHEMA_COMPACTO) -> list[str]:
    return [
        "docker", "run", "--rm", "-i", "--name", nome,
        "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "256", "--user", "10001:10001",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/home/agente:rw,uid=10001,gid=10001,size=256m",
        "-v", f"{locais().origem_trabalho}:{DIR_TRABALHO_AGENTE}:ro", "-w", DIR_WORKTREE_AGENTE,
        "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "LANG=C.UTF-8",
        IMAGEM_AGENTE,
        "claude", "-p", "--model", config.modelo, "--effort", config.effort,
        "--max-turns", str(config.max_turns), "--output-format", "json", "--json-schema", schema_compacto,
        "--tools", FERRAMENTAS, "--disallowedTools", "mcp__*",
        "--setting-sources", "project", "--strict-mcp-config", "--settings", SETTINGS_AGENTE,
        "--permission-mode", "dontAsk",
    ]


def _ambiente_minimo() -> dict[str, str]:
    return {nome: valor for nome, valor in os.environ.items() if nome in VARIAVEIS_DO_DOCKER}


def ambiente_docker(config: Configuracao) -> dict[str, str]:
    return {**_ambiente_minimo(), "CLAUDE_CODE_OAUTH_TOKEN": config.oauth_claude}


def executar_docker(comando: list[str], prompt: str, ambiente: dict[str, str]):
    nome = comando[comando.index("--name") + 1]
    try:
        resultado = subprocess.run(comando, input=prompt, capture_output=True, encoding="utf-8", errors="replace",
                                   env=ambiente, timeout=TIMEOUT_AGENTE_S)
    except subprocess.TimeoutExpired:
        try:
            subprocess.run(["docker", "rm", "-f", nome], capture_output=True, encoding="utf-8", env=ambiente,
                           timeout=TIMEOUT_REMOCAO_S)
        except (subprocess.TimeoutExpired, OSError):
            pass
        return None, "", f"agente passou de {TIMEOUT_AGENTE_S} s"
    return resultado.returncode, resultado.stdout, resultado.stderr


def remover_orfaos(executar_comando=subprocess.run) -> None:
    ambiente = _ambiente_minimo()
    opcoes = {"capture_output": True, "encoding": "utf-8", "env": ambiente, "timeout": TIMEOUT_REMOCAO_S}
    try:
        listagem = executar_comando(["docker", "ps", "-aq", "--filter", f"name={PREFIXO_AGENTE}"], **opcoes)
        for identificador in (listagem.stdout or "").split():
            executar_comando(["docker", "rm", "-f", identificador], **opcoes)
    except (subprocess.SubprocessError, OSError):
        pass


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
        raise FalhaRevisao("a saída do claude -p não é JSON", Metricas()) from None
    if isinstance(resultado, list):
        resultado = next((m for m in reversed(resultado) if isinstance(m, dict) and m.get("type") == "result"), {})
    if not isinstance(resultado, dict):
        raise FalhaRevisao("a saída do claude -p não é um objeto", Metricas())
    return resultado


def interpretar(saida_padrao: str, validador: Draft202012Validator = VALIDADOR) -> tuple[dict, Metricas]:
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
        raise FalhaRevisao(truncar(texto) or truncar(str(resultado.get("subtype"))), metricas)
    erros = [erro.message for erro in validador.iter_errors(estruturada)]
    if erros:
        raise FalhaRevisao(truncar("JSON fora do schema: " + "; ".join(erros)), metricas)
    return estruturada, metricas


def rebaixar_graves_sem_prova(saida: dict) -> dict:
    copia = copy.deepcopy(saida)
    copia["achados"] = [rebaixado(a) if a["gravidade"] == Gravidade.GRAVE and not _provado(a) else a
                        for a in copia["achados"]]
    return copia


def _provado(achado: dict) -> bool:
    return bool(achado["arquivo"].strip() and achado["linha"] > 0 and achado["cenario"].strip())


def executar_agente(config: Configuracao, prompt: str, nome: str, schema_compacto: str,
                    validador: Draft202012Validator, executar=executar_docker) -> tuple[dict, Metricas]:
    ambiente = ambiente_docker(config)
    total = Metricas()
    motivo = ""
    for tentativa in range(1, TENTATIVAS_AGENTE + 1):
        comando = comando_docker(config, f"{nome}-t{tentativa}", schema_compacto)
        codigo, saida_padrao, saida_erro = executar(comando, prompt, ambiente)
        if codigo in CODIGOS_ERRO_DOCKER:
            raise ErroDocker(truncar(saida_erro))
        try:
            estruturada, metricas = interpretar(saida_padrao, validador)
        except TetoPassos as erro:
            total.somar(erro.metricas)
            raise TetoPassos(total) from None
        except FalhaRevisao as erro:
            total.somar(erro.metricas)
            motivo = str(erro)
            if not saida_padrao.strip():
                motivo = truncar(saida_erro) or motivo
            motivo = f"código {codigo}: {motivo}"
            continue
        total.somar(metricas)
        return estruturada, total
    raise FalhaRevisao(motivo, total)


def revisar(config: Configuracao, prompt: str, nome: str, executar=executar_docker) -> ResultadoRevisao:
    estruturada, metricas = executar_agente(config, prompt, nome, SCHEMA_COMPACTO, VALIDADOR, executar)
    return ResultadoRevisao(rebaixar_graves_sem_prova(estruturada), metricas)

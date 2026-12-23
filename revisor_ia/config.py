import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

PADRAO_CHAVE = re.compile(r"[A-Z][A-Z0-9]+-\d+")
PADRAO_PROJETO = re.compile(r"[A-Z][A-Z0-9]+")
PADRAO_SOFTWARE = re.compile(r"[\w .-]+")
STATUS_TESTE = "Para Lançar em Teste"
STATUS_DEVOLUCAO = "Em Desenvolvimento"
STATUS_PRODUCAO = "Para Lançar em Produção"
STATUS_ANTES_DA_PRODUCAO = ("Em Teste", "VALIDAÇÃO")
TIPO_SERVICE_DESK = "service_desk"
MODELO_PADRAO = "claude-opus-5-5"
EFFORT_PADRAO = "high"
EFFORTS_VALIDOS = ("low", "medium", "high", "xhigh", "max")
MAX_TURNS_PADRAO = 40
INTERVALO_CICLO_S = 180
INTERVALO_INATIVO_S = 3600
CODIGO_CONFIGURACAO_INVALIDA = 2
CODIGO_LOTE_COM_FALHA = 4
FORMATO_CARIMBO = "%Y%m%dT%H%M%SZ"
FOLGA_JANELA_MIN = 5
JANELA_INICIAL_MIN = 15
LIMITE_DIFF_CARACTERES = 300_000
LIMITE_COMENTARIO_JSON = 30_000
TENTATIVAS_AGENTE = 3
TENTATIVAS_POR_CHAMADO = 3
PREFIXO_AGENTE = "revisor-agente-"
TIMEOUT_AGENTE_S = 1800
IMAGEM_AGENTE = "revisor-ia-agente:fase1"
VOLUME_TRABALHO = "revisor-trabalho"
DIR_CLONE = "/repo"
DIR_WORKTREE = "/trabalho/wt"
ARQUIVO_BANCO = "/dados/revisor.sqlite"
ARQUIVO_TRAVA = "/dados/revisor.lock"
ARQUIVO_BLOQUEIO = "/dados/BLOQUEADO"
DIR_CALIBRAGEM = "/dados/calibragem"
SETTINGS_AGENTE = "/opt/revisor/settings-agente.json"


class ConfiguracaoInvalida(Exception):
    pass


@dataclass(frozen=True)
class Configuracao:
    ativo: bool
    devolver: bool
    sombra: bool
    oauth_claude: str = field(repr=False)
    jira_url: str
    jira_email: str
    jira_token: str = field(repr=False)
    bitbucket_token: str = field(repr=False)
    repo_url: str
    modelo: str
    effort: str
    max_turns: int
    so_chaves: tuple[str, ...] = ()
    projeto: str = ""
    software: str = ""
    arquivos_segredo: tuple[str, ...] = ()
    pdf: bool = False

    def para_credenciais(self) -> dict[str, str]:
        return {
            "token OAuth do Claude": self.oauth_claude,
            "token do Jira": self.jira_token,
            "token do Bitbucket": self.bitbucket_token,
        }


class Ambiente:
    """Lê as variáveis de ambiente; valor ausente ou inválido cai no mais seguro."""

    def __init__(self, variaveis: Mapping[str, str]):
        self._variaveis = variaveis

    def texto(self, nome: str) -> str:
        return (self._variaveis.get(nome) or "").strip()

    def so_true_liga(self, nome: str) -> bool:
        return self.texto(nome).lower() == "true"

    def so_false_desliga(self, nome: str) -> bool:
        return self.texto(nome).lower() != "false"

    def inteiro_positivo(self, nome: str, padrao: int) -> int:
        try:
            valor = int(self.texto(nome))
        except ValueError:
            return padrao
        return valor if valor > 0 else padrao

    def lista(self, nome: str) -> tuple[str, ...]:
        partes = (parte.strip() for parte in self.texto(nome).split(","))
        return tuple(parte for parte in partes if parte)


def _recusar_chave_da_api(ambiente: Ambiente) -> None:
    if ambiente.texto("ANTHROPIC_API_KEY"):
        raise ConfiguracaoInvalida("ANTHROPIC_API_KEY não pode estar definida: o revisor usa só a assinatura")


def _chaves(ambiente: Ambiente) -> tuple[str, ...]:
    chaves = tuple(parte.upper() for parte in ambiente.lista("REVISOR_SO_CHAVES"))
    invalidas = [chave for chave in chaves if not PADRAO_CHAVE.fullmatch(chave)]
    if invalidas:
        raise ConfiguracaoInvalida("REVISOR_SO_CHAVES só aceita chaves de chamado separadas por vírgula: "
                                   + ", ".join(invalidas))
    return chaves


def _projeto(ambiente: Ambiente) -> str:
    projeto = ambiente.texto("REVISOR_PROJETO").upper()
    if projeto and not PADRAO_PROJETO.fullmatch(projeto):
        raise ConfiguracaoInvalida("REVISOR_PROJETO só aceita a chave de um projeto do Jira")
    return projeto


def _software(ambiente: Ambiente) -> str:
    software = ambiente.texto("REVISOR_SOFTWARE")
    if software and not PADRAO_SOFTWARE.fullmatch(software):
        raise ConfiguracaoInvalida("REVISOR_SOFTWARE só aceita um valor do campo Software do Jira")
    return software


def _effort(ambiente: Ambiente) -> str:
    effort = ambiente.texto("REVISOR_EFFORT").lower()
    return effort if effort in EFFORTS_VALIDOS else EFFORT_PADRAO


def _interruptores(ambiente: Ambiente) -> dict[str, Any]:
    return {"ativo": ambiente.so_true_liga("REVISOR_ATIVO"),
            "devolver": ambiente.so_true_liga("REVISOR_DEVOLVER"),
            "sombra": ambiente.so_false_desliga("REVISOR_SOMBRA"),
            "pdf": ambiente.so_true_liga("REVISOR_PDF")}


def _acessos(ambiente: Ambiente) -> dict[str, Any]:
    return {"oauth_claude": ambiente.texto("CLAUDE_CODE_OAUTH_TOKEN"),
            "jira_url": ambiente.texto("REVISOR_JIRA_URL").rstrip("/"),
            "jira_email": ambiente.texto("REVISOR_JIRA_EMAIL"),
            "jira_token": ambiente.texto("REVISOR_JIRA_TOKEN"),
            "bitbucket_token": ambiente.texto("REVISOR_BITBUCKET_TOKEN"),
            "repo_url": ambiente.texto("REVISOR_REPO_URL")}


def _agente(ambiente: Ambiente) -> dict[str, Any]:
    return {"modelo": ambiente.texto("REVISOR_MODELO") or MODELO_PADRAO,
            "effort": _effort(ambiente),
            "max_turns": ambiente.inteiro_positivo("REVISOR_MAX_TURNS", MAX_TURNS_PADRAO)}


def _escopo(ambiente: Ambiente) -> dict[str, Any]:
    return {"so_chaves": _chaves(ambiente),
            "projeto": _projeto(ambiente),
            "software": _software(ambiente),
            "arquivos_segredo": ambiente.lista("REVISOR_ARQUIVOS_SEGREDO")}


def carregar(variaveis: Mapping[str, str] | None = None) -> Configuracao:
    ambiente = Ambiente(os.environ if variaveis is None else variaveis)
    _recusar_chave_da_api(ambiente)
    return Configuracao(**_interruptores(ambiente), **_acessos(ambiente), **_agente(ambiente), **_escopo(ambiente))


def exigir_credenciais(config: Configuracao) -> None:
    obrigatorias = (
        ("CLAUDE_CODE_OAUTH_TOKEN", config.oauth_claude),
        ("REVISOR_JIRA_URL", config.jira_url),
        ("REVISOR_JIRA_EMAIL", config.jira_email),
        ("REVISOR_JIRA_TOKEN", config.jira_token),
        ("REVISOR_BITBUCKET_TOKEN", config.bitbucket_token),
        ("REVISOR_REPO_URL", config.repo_url),
        ("REVISOR_PROJETO", config.projeto),
        ("REVISOR_SOFTWARE", config.software),
    )
    faltando = [nome for nome, valor in obrigatorias if not valor]
    if faltando:
        raise ConfiguracaoInvalida("Falta no arquivo de ambiente: " + ", ".join(faltando))

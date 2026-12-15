import os
import re
from dataclasses import dataclass, field

PADRAO_CHAVE = re.compile(r"[A-Z][A-Z0-9]+-\d+")
PADRAO_PROJETO = re.compile(r"[A-Z][A-Z0-9]+")
STATUS_TESTE = "Para Lançar em Teste"
STATUS_DEVOLUCAO = "Em Desenvolvimento"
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
    arquivos_segredo: tuple[str, ...] = ()

    def credenciais(self) -> dict[str, str]:
        return {
            "token OAuth do Claude": self.oauth_claude,
            "token do Jira": self.jira_token,
            "token do Bitbucket": self.bitbucket_token,
        }

    def exigir_credenciais(self) -> None:
        obrigatorias = (
            ("CLAUDE_CODE_OAUTH_TOKEN", self.oauth_claude),
            ("REVISOR_JIRA_URL", self.jira_url),
            ("REVISOR_JIRA_EMAIL", self.jira_email),
            ("REVISOR_JIRA_TOKEN", self.jira_token),
            ("REVISOR_BITBUCKET_TOKEN", self.bitbucket_token),
            ("REVISOR_REPO_URL", self.repo_url),
            ("REVISOR_PROJETO", self.projeto),
        )
        faltando = [nome for nome, valor in obrigatorias if not valor]
        if faltando:
            raise ConfiguracaoInvalida("Falta no arquivo de ambiente: " + ", ".join(faltando))


def _valor(ambiente, nome: str) -> str:
    return (ambiente.get(nome) or "").strip()


def _so_true_liga(ambiente, nome: str) -> bool:
    return _valor(ambiente, nome).lower() == "true"


def _so_false_desliga(ambiente, nome: str) -> bool:
    return _valor(ambiente, nome).lower() != "false"


def _inteiro_positivo(ambiente, nome: str, padrao: int) -> int:
    try:
        valor = int(_valor(ambiente, nome))
    except ValueError:
        return padrao
    return valor if valor > 0 else padrao


def _chaves(ambiente, nome: str) -> tuple[str, ...]:
    chaves = tuple(parte.strip().upper() for parte in _valor(ambiente, nome).split(",") if parte.strip())
    invalidas = [chave for chave in chaves if not PADRAO_CHAVE.fullmatch(chave)]
    if invalidas:
        raise ConfiguracaoInvalida(f"{nome} só aceita chaves de chamado separadas por vírgula: " + ", ".join(invalidas))
    return chaves


def _projeto(ambiente) -> str:
    projeto = _valor(ambiente, "REVISOR_PROJETO").upper()
    if projeto and not PADRAO_PROJETO.fullmatch(projeto):
        raise ConfiguracaoInvalida("REVISOR_PROJETO só aceita a chave de um projeto do Jira")
    return projeto


def _arquivos_segredo(ambiente) -> tuple[str, ...]:
    return tuple(p.strip() for p in _valor(ambiente, "REVISOR_ARQUIVOS_SEGREDO").split(",") if p.strip())


def carregar(ambiente=None) -> Configuracao:
    amb = os.environ if ambiente is None else ambiente
    if _valor(amb, "ANTHROPIC_API_KEY"):
        raise ConfiguracaoInvalida("ANTHROPIC_API_KEY não pode estar definida: o revisor usa só a assinatura")
    effort = _valor(amb, "REVISOR_EFFORT").lower()
    return Configuracao(
        ativo=_so_true_liga(amb, "REVISOR_ATIVO"),
        devolver=_so_true_liga(amb, "REVISOR_DEVOLVER"),
        sombra=_so_false_desliga(amb, "REVISOR_SOMBRA"),
        oauth_claude=_valor(amb, "CLAUDE_CODE_OAUTH_TOKEN"),
        jira_url=_valor(amb, "REVISOR_JIRA_URL").rstrip("/"),
        jira_email=_valor(amb, "REVISOR_JIRA_EMAIL"),
        jira_token=_valor(amb, "REVISOR_JIRA_TOKEN"),
        bitbucket_token=_valor(amb, "REVISOR_BITBUCKET_TOKEN"),
        repo_url=_valor(amb, "REVISOR_REPO_URL"),
        modelo=_valor(amb, "REVISOR_MODELO") or MODELO_PADRAO,
        effort=effort if effort in EFFORTS_VALIDOS else EFFORT_PADRAO,
        max_turns=_inteiro_positivo(amb, "REVISOR_MAX_TURNS", MAX_TURNS_PADRAO),
        so_chaves=_chaves(amb, "REVISOR_SO_CHAVES"),
        projeto=_projeto(amb),
        arquivos_segredo=_arquivos_segredo(amb),
    )

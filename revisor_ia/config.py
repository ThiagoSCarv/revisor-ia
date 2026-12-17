import os
import re
from collections.abc import MutableMapping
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
BANCO_PORTA_PADRAO = 3306
TIMEOUT_TESTE_S_PADRAO = 3600
MAX_TURNS_TESTE_PADRAO = 200
TAMANHO_MINIMO_SENHA_TESTE = 6  # senha de teste vai inteira na busca de vazamento: curta demais casa com qualquer texto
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
PREFIXO_ERP = "revisor-erp-"
PREFIXO_TESTER = "revisor-tester-"
PREFIXO_REDE = "revisor-qa-"
PREFIXO_SAIDA = "revisor-saida-"
PREFIXO_NOVNC = "revisor-novnc-"
APELIDO_TESTER = "tester"  # o tester na rede da rodada: o repasse do noVNC o alcança por este nome
TIMEOUT_AGENTE_S = 1800
IMAGEM_AGENTE = "revisor-ia-agente:fase1"
IMAGEM_ERP_QA = "revisor-ia-erp-qa:fase1"
IMAGEM_SAIDA_QA = "revisor-ia-saida-qa:fase1"
PORTA_ERP_QA_PADRAO = 8090
PORTA_MAXIMA = 65535
IMAGEM_TESTER = "revisor-ia-tester:fase1"
PORTA_NOVNC_PADRAO = 6080
DIR_CATALOGOS_AGENTE = "/catalogos"
DIR_RODADA_TESTER = "/rodada"
VOLUME_TRABALHO = "revisor-trabalho"
DIR_CLONE = "/repo"
DIR_WORKTREE = "/trabalho/wt"
ARQUIVO_BANCO = "/dados/revisor.sqlite"
ARQUIVO_TRAVA = "/dados/revisor.lock"
ARQUIVO_BLOQUEIO = "/dados/BLOQUEADO"
DIR_CALIBRAGEM = "/dados/calibragem"
SETTINGS_AGENTE = "/opt/revisor/settings-agente.json"
DIR_TRABALHO_AGENTE = "/trabalho"
DIR_WORKTREE_AGENTE = "/trabalho/wt"
ARQUIVO_ENV_PADRAO = "revisor.env"


class ConfiguracaoInvalida(Exception):
    pass


@dataclass(frozen=True)
class Locais:
    dir_clone: str
    dir_trabalho: str
    dir_worktree: str
    dir_dados: str
    arquivo_banco: str
    arquivo_trava: str
    arquivo_bloqueio: str
    dir_calibragem: str
    origem_trabalho: str


def locais(ambiente=None) -> Locais:
    amb = os.environ if ambiente is None else ambiente
    base = _valor(amb, "REVISOR_DIR_BASE")
    if not base:
        return Locais(dir_clone=DIR_CLONE, dir_trabalho=DIR_TRABALHO_AGENTE, dir_worktree=DIR_WORKTREE,
                      dir_dados="/dados", arquivo_banco=ARQUIVO_BANCO, arquivo_trava=ARQUIVO_TRAVA,
                      arquivo_bloqueio=ARQUIVO_BLOQUEIO, dir_calibragem=DIR_CALIBRAGEM,
                      origem_trabalho=VOLUME_TRABALHO)
    if not os.path.isabs(base):
        raise ConfiguracaoInvalida(f"REVISOR_DIR_BASE precisa ser um caminho absoluto (ex.: C:\\revisor-ia-dados): "
                                   f"{base}")
    trabalho = os.path.join(base, "trabalho")
    dados = os.path.join(base, "dados")
    return Locais(dir_clone=os.path.join(base, "repo"), dir_trabalho=trabalho,
                  dir_worktree=os.path.join(trabalho, "wt"), dir_dados=dados,
                  arquivo_banco=os.path.join(dados, "revisor.sqlite"),
                  arquivo_trava=os.path.join(dados, "revisor.lock"),
                  arquivo_bloqueio=os.path.join(dados, "BLOQUEADO"),
                  dir_calibragem=os.path.join(dados, "calibragem"),
                  origem_trabalho=trabalho)


def na_maquina(lugar: Locais) -> bool:
    """Com `REVISOR_DIR_BASE`, a pasta de trabalho é um caminho do host, que o `docker run -v` consegue montar; no
    modo container, ela é o volume `revisor-trabalho`."""
    return lugar.origem_trabalho == lugar.dir_trabalho


def criar_pastas(ambiente=None) -> None:
    amb = os.environ if ambiente is None else ambiente
    if not _valor(amb, "REVISOR_DIR_BASE"):
        return
    lugar = locais(amb)
    for pasta in (lugar.dir_dados, lugar.dir_trabalho, os.path.dirname(lugar.dir_clone)):
        try:
            os.makedirs(pasta, exist_ok=True)
        except OSError as erro:
            raise ConfiguracaoInvalida(f"não foi possível criar a pasta {pasta} (REVISOR_DIR_BASE): "
                                       f"{erro.strerror or erro}") from erro


def carregar_arquivo_env(caminho: str) -> dict[str, str]:
    try:
        with open(caminho, encoding="utf-8-sig") as arquivo:
            linhas = arquivo.read().splitlines()
    except UnicodeDecodeError as erro:
        raise ConfiguracaoInvalida(f"{caminho} não está em UTF-8: salve o revisor.env em UTF-8") from erro
    valores = {}
    for linha in linhas:
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        nome, valor = linha.split("=", 1)
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        valores[nome.strip()] = valor
    return valores


def aplicar_arquivo_env(ambiente: MutableMapping, caminho: str | None) -> None:
    indicado = caminho or _valor(ambiente, "REVISOR_ENV_ARQUIVO")
    if indicado and not os.path.isfile(indicado):
        raise ConfiguracaoInvalida(f"REVISOR_ENV_ARQUIVO aponta para um arquivo que não existe: {indicado}")
    if not indicado:
        if not os.path.isfile(ARQUIVO_ENV_PADRAO):
            return
        indicado = ARQUIVO_ENV_PADRAO
    for nome, valor in carregar_arquivo_env(indicado).items():
        ambiente.setdefault(nome, valor)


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
    teste_usuario: bool = False
    banco_host: str = ""
    banco_porta: int = BANCO_PORTA_PADRAO
    banco_schema: str = ""
    banco_usuario: str = ""
    banco_senha: str = field(default="", repr=False)
    banco_leitura_usuario: str = ""
    banco_leitura_senha: str = field(default="", repr=False)
    qa_admin_login: str = ""
    qa_admin_senha: str = field(default="", repr=False)
    qa_persona_login: str = ""
    qa_persona_senha: str = field(default="", repr=False)
    maven_settings: str = ""
    timeout_teste_s: int = TIMEOUT_TESTE_S_PADRAO
    max_turns_teste: int = MAX_TURNS_TESTE_PADRAO
    janelas: bool = False
    porta_erp_qa: int = PORTA_ERP_QA_PADRAO
    porta_novnc: int = PORTA_NOVNC_PADRAO
    dir_catalogos: str = ""

    def credenciais_teste(self) -> dict[str, str]:
        return {
            "senha do banco": self.banco_senha,
            "senha do banco de leitura": self.banco_leitura_senha,
            "senha do admin de teste": self.qa_admin_senha,
            "senha da persona de teste": self.qa_persona_senha,
        }

    def exigir_credenciais_teste(self) -> None:
        obrigatorias = (
            ("REVISOR_BANCO_HOST", self.banco_host),
            ("REVISOR_BANCO_SCHEMA", self.banco_schema),
            ("REVISOR_BANCO_USUARIO", self.banco_usuario),
            ("REVISOR_BANCO_SENHA", self.banco_senha),
            ("REVISOR_BANCO_LEITURA_USUARIO", self.banco_leitura_usuario),
            ("REVISOR_BANCO_LEITURA_SENHA", self.banco_leitura_senha),
            ("REVISOR_QA_ADMIN_LOGIN", self.qa_admin_login),
            ("REVISOR_QA_ADMIN_SENHA", self.qa_admin_senha),
            ("REVISOR_QA_PERSONA_LOGIN", self.qa_persona_login),
            ("REVISOR_QA_PERSONA_SENHA", self.qa_persona_senha),
            ("REVISOR_MAVEN_SETTINGS", self.maven_settings),
        )
        faltando = [nome for nome, valor in obrigatorias if not valor]
        if faltando:
            raise ConfiguracaoInvalida("Falta no arquivo de ambiente para o teste de usuário: " + ", ".join(faltando))
        senhas = ("REVISOR_BANCO_SENHA", "REVISOR_BANCO_LEITURA_SENHA", "REVISOR_QA_ADMIN_SENHA",
                  "REVISOR_QA_PERSONA_SENHA")
        curtas = [nome for nome, valor in obrigatorias if nome in senhas and len(valor) < TAMANHO_MINIMO_SENHA_TESTE]
        if curtas:  # só o nome da variável, nunca o valor
            raise ConfiguracaoInvalida(f"Senha de teste com menos de {TAMANHO_MINIMO_SENHA_TESTE} caracteres: "
                                       + ", ".join(curtas))
        self.exigir_settings_do_maven()

    def exigir_settings_do_maven(self) -> None:
        """O `docker run` do ERP monta o arquivo por `--mount type=bind`: caminho absoluto do host, sem vírgula, de
        um arquivo que existe."""
        caminho = self.maven_settings
        if not os.path.isabs(caminho):
            raise ConfiguracaoInvalida(f"REVISOR_MAVEN_SETTINGS precisa ser um caminho absoluto: {caminho}")
        if "," in caminho:
            raise ConfiguracaoInvalida(f"REVISOR_MAVEN_SETTINGS não pode ter vírgula no caminho: {caminho}")
        if not os.path.isfile(caminho):
            raise ConfiguracaoInvalida(f"REVISOR_MAVEN_SETTINGS não aponta para um arquivo que existe: {caminho}")

    def exigir_catalogos(self) -> None:
        """Os catálogos ficam fora do repo (público): com o teste ligado, a pasta tem de existir na partida."""
        if not self.dir_catalogos:
            raise ConfiguracaoInvalida("Falta no arquivo de ambiente para o teste de usuário: REVISOR_DIR_CATALOGOS")
        if not os.path.isabs(self.dir_catalogos):
            raise ConfiguracaoInvalida(f"REVISOR_DIR_CATALOGOS precisa ser um caminho absoluto: {self.dir_catalogos}")
        if not os.path.isdir(self.dir_catalogos):
            raise ConfiguracaoInvalida(f"REVISOR_DIR_CATALOGOS aponta para uma pasta que não existe: "
                                       f"{self.dir_catalogos}")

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


def _porta(ambiente, nome: str, padrao: int) -> int:
    """Uma porta TCP de 1 a 65535; fora disso, ou ausente, o padrão."""
    valor = _inteiro_positivo(ambiente, nome, padrao)
    return valor if valor <= PORTA_MAXIMA else padrao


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
        teste_usuario=_so_true_liga(amb, "REVISOR_TESTE_USUARIO"),
        banco_host=_valor(amb, "REVISOR_BANCO_HOST"),
        banco_porta=_porta(amb, "REVISOR_BANCO_PORTA", BANCO_PORTA_PADRAO),
        banco_schema=_valor(amb, "REVISOR_BANCO_SCHEMA"),
        banco_usuario=_valor(amb, "REVISOR_BANCO_USUARIO"),
        banco_senha=_valor(amb, "REVISOR_BANCO_SENHA"),
        banco_leitura_usuario=_valor(amb, "REVISOR_BANCO_LEITURA_USUARIO"),
        banco_leitura_senha=_valor(amb, "REVISOR_BANCO_LEITURA_SENHA"),
        qa_admin_login=_valor(amb, "REVISOR_QA_ADMIN_LOGIN"),
        qa_admin_senha=_valor(amb, "REVISOR_QA_ADMIN_SENHA"),
        qa_persona_login=_valor(amb, "REVISOR_QA_PERSONA_LOGIN"),
        qa_persona_senha=_valor(amb, "REVISOR_QA_PERSONA_SENHA"),
        maven_settings=_valor(amb, "REVISOR_MAVEN_SETTINGS"),
        timeout_teste_s=_inteiro_positivo(amb, "REVISOR_TIMEOUT_TESTE_S", TIMEOUT_TESTE_S_PADRAO),
        max_turns_teste=_inteiro_positivo(amb, "REVISOR_MAX_TURNS_TESTE", MAX_TURNS_TESTE_PADRAO),
        janelas=_so_true_liga(amb, "REVISOR_JANELAS"),
        porta_erp_qa=_porta(amb, "REVISOR_PORTA_ERP_QA", PORTA_ERP_QA_PADRAO),
        porta_novnc=_porta(amb, "REVISOR_PORTA_NOVNC", PORTA_NOVNC_PADRAO),
        dir_catalogos=_valor(amb, "REVISOR_DIR_CATALOGOS"),
    )

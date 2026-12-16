"""A sessão do tester: o `docker run` da imagem `revisor-ia-tester` e o ambiente do processo `docker`.

O tester roda só na rede da rodada (`--internal`): chega ao ERP por `erp:8080` e sai só pela saída restrita
(`saida_qa`). Ele monta só a worktree do agente (nunca a do ERP, que traz os segredos da branch), os catálogos e a
pasta da rodada. Os valores vão por `-e NOME`, no ambiente do processo `docker`; cada sessão recebe só o login do
próprio papel, e nunca a senha de escrita do banco nem os tokens do Jira e do Bitbucket.
"""

from .agente import ambiente_minimo, carregar_schema
from .config import (
    APELIDO_TESTER,
    DIR_CATALOGOS_AGENTE,
    DIR_RODADA_TESTER,
    DIR_WORKTREE_AGENTE,
    IMAGEM_TESTER,
    Configuracao,
    locais,
)
from .constantes import PapelDoTester
from .erp_qa import NomeDaRodada
from .saida_qa import ambiente_da_saida

SCHEMA_TESTER_COMPACTO, VALIDADOR_TESTER = carregar_schema("schema_tester.json")
MCP_DO_TESTER = "/opt/tester/mcp-playwright.json"
SETTINGS_DO_TESTER = "/opt/tester/settings-tester.json"
FERRAMENTAS_DO_TESTER = "Bash,Read,Write,Edit,Glob,Grep"  # o MCP do Playwright vem do --mcp-config
MEMORIA_TESTER = "4g"
VARIAVEIS_DO_TESTER = ("CLAUDE_CODE_OAUTH_TOKEN", "QA_LOGIN", "QA_SENHA", "QA_BANCO_USUARIO", "QA_BANCO_SENHA",
                       "QA_BANCO_SCHEMA", "QA_ERP_URL", "QA_PASTA_RODADA", *ambiente_da_saida())


def _login(config: Configuracao, papel: PapelDoTester) -> tuple[str, str]:
    logins = {PapelDoTester.ADMIN: (config.qa_admin_login, config.qa_admin_senha),
              PapelDoTester.PERMISSOES: (config.qa_persona_login, config.qa_persona_senha)}
    return logins[papel]


def ambiente_do_tester(config: Configuracao, papel: PapelDoTester, url_do_erp: str) -> dict[str, str]:
    """O ambiente do processo `docker run`: o `-e NOME` do comando lê daqui o valor."""
    login, senha = _login(config, papel)
    return {**ambiente_minimo(), **ambiente_da_saida(), "CLAUDE_CODE_OAUTH_TOKEN": config.oauth_claude,
            "QA_LOGIN": login, "QA_SENHA": senha, "QA_BANCO_USUARIO": config.banco_leitura_usuario,
            "QA_BANCO_SENHA": config.banco_leitura_senha, "QA_BANCO_SCHEMA": config.banco_schema,
            "QA_ERP_URL": url_do_erp, "QA_PASTA_RODADA": DIR_RODADA_TESTER}


def _variaveis() -> list[str]:
    return [parte for nome in VARIAVEIS_DO_TESTER for parte in ("-e", nome)]


def comando_tester(config: Configuracao, rodada: NomeDaRodada, papel: PapelDoTester, pasta: str) -> list[str]:
    """O entrypoint da imagem sobe a tela e roda `claude` com o que vem depois da imagem."""
    return [
        "docker", "run", "--rm", "-i", "--name", rodada.tester(papel),
        "--network", rodada.rede(), "--network-alias", APELIDO_TESTER,
        "--memory", MEMORIA_TESTER, "--memory-swap", MEMORIA_TESTER, "--shm-size", "1g", "--pids-limit", "512",
        "--user", "10001:10001", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "-v", f"{locais().dir_worktree}:{DIR_WORKTREE_AGENTE}:ro",
        "-v", f"{config.dir_catalogos}:{DIR_CATALOGOS_AGENTE}:ro",
        "-v", f"{pasta}:{DIR_RODADA_TESTER}",
        *_variaveis(), "-e", "LANG=C.UTF-8",
        IMAGEM_TESTER,
        "-p", "--model", config.modelo, "--effort", config.effort, "--max-turns", str(config.max_turns_teste),
        "--output-format", "json", "--json-schema", SCHEMA_TESTER_COMPACTO,
        "--tools", FERRAMENTAS_DO_TESTER, "--mcp-config", MCP_DO_TESTER, "--strict-mcp-config",
        "--setting-sources", "project", "--settings", SETTINGS_DO_TESTER, "--permission-mode", "dontAsk",
    ]

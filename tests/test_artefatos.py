import codecs
import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from revisor_ia.config import DIR_RODADA_TESTER, IMAGEM_AGENTE, IMAGEM_ERP_QA, IMAGEM_SAIDA_QA, IMAGEM_TESTER
from revisor_ia.erp_qa import VOLUME_MAVEN, VOLUME_NODE
from revisor_ia.garantir import IMAGENS_DA_REVISAO, IMAGENS_DO_TESTE
from revisor_ia.prompts_qa import ARQUIVO_DA_SESSAO

RAIZ = Path(__file__).resolve().parents[1]
CREDENCIAIS = {"CLAUDE_CODE_OAUTH_TOKEN", "REVISOR_JIRA_TOKEN", "REVISOR_BITBUCKET_TOKEN"}
TESTER = RAIZ / "tester"
VERSAO_EXATA = re.compile(r"\d+\.\d+\.\d+")
SENHA_COM_VALOR = re.compile(r"\b[A-Z_]*(SENHA|PASSWORD|TOKEN)[A-Z_]*\s*=\s*['\"]?[^\s'\"$]"
                             r"|(?i:\b(senha|password|token)['\"]?\s*:\s*['\"][^'\"\s])")
NODE = shutil.which("node")
precisa_do_node = pytest.mark.skipif(NODE is None, reason="node não está instalado nesta máquina")


def test_compose_fixa_o_nome_dos_volumes_e_nao_monta_disco_do_host():
    texto = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
    for volume in ("revisor-repo", "revisor-trabalho", "revisor-dados"):
        assert f"name: {volume}" in texto
    linhas_de_volume = [l.strip() for l in texto.splitlines() if l.strip().startswith("- ") and ":/" in l]
    assert all(l.startswith(("- revisor-", "- /var/run/docker.sock:")) for l in linhas_de_volume)


def test_settings_do_agente_desliga_hooks_e_nega_leitura_fora_da_worktree():
    dados = json.loads((RAIZ / "agente/settings-agente.json").read_text(encoding="utf-8"))
    assert dados["disableAllHooks"] is True
    negados = dados["permissions"]["deny"]
    for pasta in ("proc", "sys", "etc", "home", "tmp", "opt", "root"):
        assert f"Read(//{pasta}/**)" in negados
    assert not any("trabalho" in regra for regra in negados)


def test_exemplo_de_ambiente_nao_tem_valor_de_credencial_e_vem_seguro():
    valores = dict(linha.split("=", 1) for linha in
                   (RAIZ / "revisor.env.exemplo").read_text(encoding="utf-8").splitlines() if "=" in linha)
    assert all(valores[nome] == "" for nome in CREDENCIAIS)
    assert (valores["REVISOR_ATIVO"], valores["REVISOR_SOMBRA"], valores["REVISOR_DEVOLVER"]) == \
           ("false", "true", "false")
    assert "ANTHROPIC_API_KEY" not in valores


def test_imagem_do_agente_roda_sem_root_e_fixa_a_versao():
    texto = (RAIZ / "agente/Dockerfile").read_text(encoding="utf-8")
    assert "USER 10001" in texto and "ARG CLAUDE_CODE_VERSAO" in texto
    assert "COPY settings-agente.json /opt/revisor/settings-agente.json" in texto
    assert "codebase-memory-mcp" not in texto


def test_orquestrador_sem_indexador_de_codigo():
    texto = (RAIZ / "orquestrador/Dockerfile").read_text(encoding="utf-8")
    assert "codebase-memory-mcp" not in texto and "CBM_" not in texto
    assert "CBM_SHA256" not in (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")


def test_contexto_de_build_do_orquestrador_so_leva_o_codigo():
    linhas = [l.strip() for l in (RAIZ / ".dockerignore").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert linhas[0] == "*"
    assert {l for l in linhas if l.startswith("!")} == {"!requirements.txt", "!revisor_ia/"}


def test_orquestrador_restringe_o_safe_directory():
    texto = (RAIZ / "orquestrador/Dockerfile").read_text(encoding="utf-8")
    assert "safe.directory '*'" not in texto
    assert "git config --system --add safe.directory /repo" in texto
    assert "git config --system --add safe.directory /trabalho/wt" in texto
    assert "git config --system safe.bareRepository explicit" in texto


VARIAVEIS_TESTE = {
    "REVISOR_TESTE_USUARIO", "REVISOR_BANCO_HOST", "REVISOR_BANCO_PORTA", "REVISOR_BANCO_SCHEMA",
    "REVISOR_BANCO_USUARIO", "REVISOR_BANCO_SENHA", "REVISOR_BANCO_LEITURA_USUARIO", "REVISOR_BANCO_LEITURA_SENHA",
    "REVISOR_QA_ADMIN_LOGIN", "REVISOR_QA_ADMIN_SENHA", "REVISOR_QA_PERSONA_LOGIN", "REVISOR_QA_PERSONA_SENHA",
    "REVISOR_MAVEN_SETTINGS", "REVISOR_TIMEOUT_TESTE_S", "REVISOR_MAX_TURNS_TESTE",
}


def test_exemplo_de_ambiente_traz_o_teste_de_usuario_desligado_e_sem_senha():
    valores = dict(linha.strip().split("=", 1) for linha in
                   (RAIZ / "revisor.env.exemplo").read_text(encoding="utf-8").splitlines() if "=" in linha)
    assert valores.keys() >= VARIAVEIS_TESTE
    senhas = [nome for nome in valores if nome.endswith("_SENHA")]
    assert len(senhas) == 4 and all(valores[nome] == "" for nome in senhas)
    assert valores["REVISOR_TESTE_USUARIO"] == "false"


def test_run_config_do_pycharm_nao_tem_credencial():
    arvore = ET.parse(RAIZ / ".run/revisor-ia.run.xml")
    configuracao = arvore.getroot().find("configuration")
    assert configuracao.get("name") == "revisor-ia" and configuracao.get("type") == "PythonConfigurationType"
    opcoes = {o.get("name"): o.get("value") for o in configuracao.findall("option")}
    assert (opcoes["MODULE_MODE"], opcoes["SCRIPT_NAME"], opcoes["WORKING_DIRECTORY"]) == \
           ("true", "revisor_ia", "$PROJECT_DIR$")
    variaveis = {e.get("name"): e.get("value") for e in configuracao.iter("env")}
    assert variaveis["REVISOR_ENV_ARQUIVO"] == "$PROJECT_DIR$/revisor.env"
    assert variaveis["PYTHONUNBUFFERED"] == "1"
    for nome, valor in variaveis.items():
        if any(parte in nome.upper() for parte in ("TOKEN", "SENHA", "PASS")):
            assert not valor, nome


def test_exemplo_de_ambiente_traz_a_base_vazia_para_o_modo_container():
    valores = dict(linha.strip().split("=", 1) for linha in
                   (RAIZ / "revisor.env.exemplo").read_text(encoding="utf-8").splitlines()
                   if "=" in linha and not linha.lstrip().startswith("#"))
    assert valores["REVISOR_DIR_BASE"] == ""


def test_compose_ignora_a_base_do_host():
    texto = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
    linhas = [l.rstrip() for l in texto.splitlines()]
    inicio = linhas.index("    environment:")
    assert 'REVISOR_DIR_BASE: ""' in [l.strip() for l in linhas[inicio + 1:inicio + 5]]
    assert linhas.index("    environment:") > linhas.index("    env_file:")


def test_exemplo_de_ambiente_traz_a_porta_do_erp_qa():
    valores = dict(linha.strip().split("=", 1) for linha in
                   (RAIZ / "revisor.env.exemplo").read_text(encoding="utf-8").splitlines()
                   if "=" in linha and not linha.lstrip().startswith("#"))
    assert valores["REVISOR_PORTA_ERP_QA"] == "8090"


def test_imagem_do_erp_fixa_maven_e_node_e_nao_leva_credencial():
    texto = (RAIZ / "erp-qa/Dockerfile").read_text(encoding="utf-8")
    assert "FROM maven:3.9.4-eclipse-temurin-17" in texto
    assert re.search(r"^FROM node:18\.\d+\.\d+-bookworm-slim AS node$", texto, re.MULTILINE)
    assert "settings.xml" not in texto and "TOKEN" not in texto.upper()
    assert 'ENTRYPOINT ["/opt/erp-qa/subir.sh"]' in texto


def test_subir_do_erp_monta_os_d_dentro_do_container_sem_imprimir_o_ambiente():
    texto = (RAIZ / "erp-qa/subir.sh").read_text(encoding="utf-8")
    for trecho in ("set -euo pipefail", "-Dfile.encoding=UTF-8", "RODAR_SCHEDULE=false",
                   "AMBIENTE_DESENVOLVIMENTO=true", "br.com.controlese.jetty.StartApp", "--exclude=.git"):
        assert trecho in texto, trecho
    assert "set -x" not in texto and "echo" not in texto and "printenv" not in texto


def test_senha_do_banco_vai_ao_java_por_argfile_e_nunca_na_linha_de_comando():
    texto = (RAIZ / "erp-qa/subir.sh").read_text(encoding="utf-8")
    comando_java = texto[texto.index("exec java"):]
    assert re.search(r'exec java @"?\$ARGFILE"?', comando_java)
    assert "DB_PASS" not in comando_java and "DB_USER" not in comando_java and "DB_URL" not in comando_java
    assert "umask 077" in texto and "mktemp /tmp/" in texto
    assert "JAVA_TOOL_OPTIONS" not in texto and "JDK_JAVA_OPTIONS" not in texto
    assert "-DDB_PASS=%s" in texto  # gravado no argfile pelo printf, um builtin que não vira processo


def test_settings_xml_nunca_vai_para_a_fonte_do_erp():
    linhas = [l for l in (RAIZ / "erp-qa/subir.sh").read_text(encoding="utf-8").splitlines() if "settings.xml" in l]
    assert linhas and all("-s /run/erp-qa/settings.xml" in l for l in linhas)


def test_imagem_de_saida_fixa_a_versao_e_roda_sem_root():
    texto = (RAIZ / "saida-qa/Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^FROM alpine:\d+\.\d+(\.\d+)?$", texto, re.MULTILINE)
    assert "apk add --no-cache tinyproxy socat" in texto
    usuarios = re.findall(r"^USER (\S+)$", texto, re.MULTILINE)
    assert usuarios and usuarios[-1] not in ("root", "0")
    assert "TOKEN" not in texto.upper() and "SENHA" not in texto.upper()


def _diretivas(texto):
    linhas = (linha.strip() for linha in texto.splitlines())
    return [linha for linha in linhas if linha and not linha.startswith("#")]


def test_proxy_de_saida_so_libera_connect_443_para_a_api_da_anthropic():
    diretivas = _diretivas((RAIZ / "saida-qa/tinyproxy.conf").read_text(encoding="utf-8"))
    assert "Port 8888" in diretivas and "FilterDefaultDeny Yes" in diretivas and "FilterType ere" in diretivas
    assert [d for d in diretivas if d.startswith("ConnectPort")] == ["ConnectPort 443"]
    assert not any(d.startswith(("FilterURLs", "Allow ", "XTinyproxy", "LogFile", "Syslog", "Upstream")) for d in diretivas)
    assert [d for d in diretivas if d.startswith("LogLevel")] == ["LogLevel Warning"]  # sem cabeçalho nem URL no log
    filtro = re.search(r'^Filter "([^"]+)"$', "\n".join(diretivas), re.MULTILINE)
    assert filtro and filtro.group(1) == "/etc/saida-qa/filtro"
    assert _diretivas((RAIZ / "saida-qa/filtro").read_text(encoding="utf-8")) == [r"^api\.anthropic\.com$"]


def test_saida_encaminha_o_banco_e_morre_se_o_proxy_ou_o_socat_morrer():
    texto = (RAIZ / "saida-qa/iniciar.sh").read_text(encoding="utf-8")
    for trecho in ("set -eu", ': "${BANCO_HOST:?}"', ': "${BANCO_PORTA:?}"', "tinyproxy -d -c",
                   'TCP-LISTEN:3306,fork,reuseaddr "TCP:${BANCO_HOST}:${BANCO_PORTA}"',
                   'while kill -0 "$proxy" 2>/dev/null && kill -0 "$banco" 2>/dev/null; do', "exit 1"):
        assert trecho in texto, trecho
    assert "set -x" not in texto and "printenv" not in texto


def test_rede_da_rodada_sem_saida_e_container_de_saida_sem_porta_publicada():
    assert '"network", "create", "--internal"' in (RAIZ / "revisor_ia/erp_qa.py").read_text(encoding="utf-8")
    assert "--publish" not in (RAIZ / "revisor_ia/saida_qa.py").read_text(encoding="utf-8")


def test_novnc_do_host_e_so_de_olhar():
    assert "view_only=1" in (RAIZ / "revisor_ia/novnc_qa.py").read_text(encoding="utf-8")


def test_porta_publicada_so_em_127_e_senha_so_pelo_nome_no_codigo():
    fontes = "\n".join(p.read_text(encoding="utf-8") for p in sorted((RAIZ / "revisor_ia").glob("*.py")))
    publicadas = re.findall(r'"--publish",\s*f?"([^"]*)"', fontes)
    assert publicadas and all(p.startswith("127.0.0.1:") for p in publicadas)
    assert not re.search(r'"-p",\s*f"', fontes)
    assert not re.search(r'"-e",\s*f?"[^"]*(?:PASS|SENHA|TOKEN)[^"]*=', fontes)


def test_exemplo_de_ambiente_traz_os_catalogos_vazios_e_a_porta_do_novnc():
    valores = dict(linha.strip().split("=", 1) for linha in
                   (RAIZ / "revisor.env.exemplo").read_text(encoding="utf-8").splitlines()
                   if "=" in linha and not linha.lstrip().startswith("#"))
    assert valores["REVISOR_DIR_CATALOGOS"] == "" and valores["REVISOR_PORTA_NOVNC"] == "6080"


def texto_do_tester(nome):
    return (TESTER / nome).read_text(encoding="utf-8")


def json_do_tester(nome):
    return json.loads(texto_do_tester(nome))


def test_kit_do_tester_fixa_versoes_exatas():
    dependencias = json_do_tester("package.json")["dependencies"]
    assert set(dependencias) == {"@playwright/test", "@playwright/mcp", "mysql2"}
    assert all(VERSAO_EXATA.fullmatch(versao) for versao in dependencias.values())


def test_lock_do_tester_casa_com_o_package_json():
    lock = json_do_tester("package-lock.json")["packages"]
    dependencias = json_do_tester("package.json")["dependencies"]
    assert lock[""]["dependencies"] == dependencias
    assert {nome: lock[f"node_modules/{nome}"]["version"] for nome in dependencias} == dependencias


def test_playwright_do_tester_roda_visivel_e_guarda_as_evidencias():
    texto = texto_do_tester("playwright.config.ts")
    for trecho in ("headless: false", "video: 'retain-on-failure'", "screenshot: 'on'", "trace: 'retain-on-failure'",
                   "baseURL: process.env.QA_ERP_URL", "process.env.QA_PASTA_RODADA", "workers: 1", "open: 'never'"):
        assert trecho in texto
    assert "headless: true" not in texto


def projeto_do_playwright(nome):
    texto = texto_do_tester("playwright.config.ts")
    return texto.split(f"name: '{nome}'", 1)[1].split("name: '", 1)[0]


def test_playwright_do_tester_faz_o_login_num_projeto_sem_trace_video_nem_print():
    setup = projeto_do_playwright("setup")
    assert r"testMatch: /entrar\.spec\.ts/" in setup
    assert "use: { trace: 'off', video: 'off', screenshot: 'off' }" in setup


def test_casos_do_tester_dependem_do_login_e_comecam_com_a_sessao_gravada():
    casos = projeto_do_playwright("casos")
    assert "dependencies: ['setup']" in casos and r"testIgnore: /entrar\.spec\.ts/" in casos
    assert f"storageState: '{ARQUIVO_DA_SESSAO}'" in casos


def test_mcp_do_playwright_abre_o_navegador_visivel_e_grava_na_rodada():
    servidor = json_do_tester("mcp-playwright.json")["mcpServers"]["playwright"]
    argumentos = servidor["args"]
    assert "--headless" not in argumentos and "PLAYWRIGHT_MCP_HEADLESS" not in servidor.get("env", {})
    assert servidor["command"] == "/opt/tester/node_modules/.bin/playwright-mcp"
    assert argumentos[argumentos.index("--output-dir") + 1].startswith(f"{DIR_RODADA_TESTER}/")
    assert argumentos[argumentos.index("--storage-state") + 1] == ARQUIVO_DA_SESSAO


def test_settings_do_tester_libera_so_os_comandos_do_kit_e_nega_leitura_do_sistema_e_codigo_livre_no_mcp():
    dados = json_do_tester("settings-tester.json")
    assert dados["disableAllHooks"] is True
    permitidos = dados["permissions"]["allow"]
    assert {"Bash(npx playwright test:*)", "Bash(node consultar.mjs:*)", "mcp__playwright__*", "Read",
            f"Edit(/{DIR_RODADA_TESTER}/**)"} <= set(permitidos)
    assert [regra for regra in permitidos if regra in ("Bash", "Bash(*)", "Edit", "Write")] == []
    assert "Bash(*)" not in texto_do_tester("settings-tester.json")
    negados = set(dados["permissions"]["deny"])
    assert {"Read(//proc/**)", "Read(//home/**)", "Read(//tmp/**)"} <= negados
    # O @playwright/mcp 0.0.87 não tem opção para desligar esta ferramenta (é da capacidade "core", sempre ligada).
    assert "mcp__playwright__browser_run_code_unsafe" in negados


def rodar_node(*argumentos):
    return subprocess.run([NODE, *argumentos], capture_output=True, encoding="utf-8", timeout=60,
                          env={"PATH": os.environ.get("PATH", "")})


@precisa_do_node
def test_consultar_aceita_so_leitura_depois_de_espacos_e_comentarios():
    consultas = ["  select 1", "-- c\n/* x */\n# y\nWITH a AS (SELECT 1) SELECT * FROM a", "show tables",
                 "EXPLAIN SELECT 1", "DELETE FROM CF_PERMISSAO_ATRIBUICAO", "/*!50000 DELETE FROM CF_X */ SELECT 1",
                 "/* sem fim SELECT 1", "-- SELECT 1", "", "selected"]
    script = (f"import {{ permitida }} from '{(TESTER / 'consultar.mjs').as_uri()}';"
              "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(permitida)));")
    resultado = rodar_node("--input-type=module", "-e", script, "--", json.dumps(consultas))
    assert json.loads(resultado.stdout) == [True] * 4 + [False] * 6


@precisa_do_node
def test_consultar_recusa_trava_de_linha_em_qualquer_lugar_da_consulta():
    consultas = ["SELECT * FROM t FOR UPDATE", "select 1 for share", "SELECT 1 Lock In Share Mode",
                 "WITH a AS (SELECT * FROM t FOR UPDATE) SELECT * FROM a", "SELECT 1 FOR/* x */UPDATE",
                 "SELECT 1 FOR\n  UPDATE NOWAIT", "SELECT FORMA, UPDATED FROM t"]
    script = (f"import {{ permitida }} from '{(TESTER / 'consultar.mjs').as_uri()}';"
              "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(permitida)));")
    resultado = rodar_node("--input-type=module", "-e", script, "--", json.dumps(consultas))
    assert json.loads(resultado.stdout) == [False] * 6 + [True]


@precisa_do_node
def test_consultar_para_de_ler_o_resultado_na_linha_201():
    script = (f"import {{ primeirasLinhas }} from '{(TESTER / 'consultar.mjs').as_uri()}';"
              "let lidas = 0;"
              "async function* semFim() { while (true) { lidas += 1; yield { i: lidas }; } }"
              "const linhas = await primeirasLinhas(semFim());"
              "console.log(JSON.stringify([linhas.length, lidas]));")
    assert json.loads(rodar_node("--input-type=module", "-e", script).stdout) == [201, 201]


@precisa_do_node
def test_consultar_devolve_no_maximo_200_linhas():
    script = (f"import {{ formatar }} from '{(TESTER / 'consultar.mjs').as_uri()}';"
              "console.log(formatar(Array.from({ length: 201 }, (_, i) => ({ i }))));")
    linhas = rodar_node("--input-type=module", "-e", script).stdout.strip().rsplit("\n", 1)
    assert len(json.loads(linhas[0])) == 200
    assert linhas[1] == "(a consulta tem mais de 200 linhas: só as 200 primeiras foram mostradas)"


@precisa_do_node
def test_consultar_recusa_trava_de_linha_sem_abrir_conexao():
    resultado = rodar_node(str(TESTER / "consultar.mjs"), "SELECT * FROM CF_PERMISSAO_ATRIBUICAO FOR UPDATE")
    assert resultado.returncode == 2 and resultado.stdout == ""
    assert "sem FOR UPDATE, FOR SHARE ou LOCK IN SHARE MODE" in resultado.stderr


@precisa_do_node
def test_consultar_recusa_escrita_sem_abrir_conexao():
    resultado = rodar_node(str(TESTER / "consultar.mjs"), "DELETE FROM CF_PERMISSAO_ATRIBUICAO")
    assert resultado.returncode == 2 and resultado.stdout == ""
    assert "consulta recusada: só SELECT, WITH, SHOW, EXPLAIN" in resultado.stderr


def test_imagem_do_tester_usa_a_base_do_playwright_da_mesma_versao():
    base = re.search(r"^FROM mcr\.microsoft\.com/playwright:v(\d+\.\d+\.\d+)-noble$", texto_do_tester("Dockerfile"),
                     re.MULTILINE)
    assert base is not None
    assert base.group(1) == json_do_tester("package.json")["dependencies"]["@playwright/test"]


def test_imagem_do_tester_fixa_o_claude_e_roda_sem_root():
    texto = texto_do_tester("Dockerfile")
    assert "ARG CLAUDE_CODE_VERSAO" in texto and 'test -n "$CLAUDE_CODE_VERSAO"' in texto
    assert '"@anthropic-ai/claude-code@${CLAUDE_CODE_VERSAO}"' in texto
    assert "useradd --uid 10001" in texto and "USER 10001" in texto
    assert "npm ci --ignore-scripts" in texto


def test_imagem_do_tester_tem_o_tini_como_pid_1():
    texto = texto_do_tester("Dockerfile")
    [instalacao] = [linha for linha in texto.splitlines() if "apt-get install" in linha]
    assert "tini" in instalacao.split()
    assert 'ENTRYPOINT ["/usr/bin/tini", "--", "/opt/tester/entrypoint.sh"]' in texto


def test_imagem_do_tester_tira_o_trafego_do_claude_que_nao_e_a_api():
    texto = texto_do_tester("Dockerfile")
    assert "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1" in texto and "DISABLE_AUTOUPDATER=1" in texto


def test_tela_do_tester_sai_com_erro_se_o_xvfb_nao_subir():
    linhas = texto_do_tester("subir-tela.sh").splitlines()
    [falha] = [linha for linha in linhas if linha.startswith("[ -e /tmp/.X11-unix/X99 ] ||")]
    assert ">&2" in falha and "exit 1" in falha and "/tmp/xvfb.log" in falha
    assert linhas.index(falha) < next(i for i, linha in enumerate(linhas) if linha.startswith("x11vnc "))


def test_vnc_do_tester_e_so_de_olhar_e_so_no_localhost_do_container():
    texto = texto_do_tester("subir-tela.sh")
    [linha] = [linha for linha in texto.splitlines() if linha.startswith("x11vnc ")]
    assert {"-viewonly", "-localhost"} <= set(linha.split())
    assert "Xvfb :99 " in texto and "websockify --web /usr/share/novnc 6080 localhost:5900" in texto
    assert texto.rstrip().endswith('exec "$@"')
    assert texto_do_tester("entrypoint.sh").rstrip().endswith('exec /opt/tester/subir-tela.sh claude "$@"')


def test_entrypoint_cria_a_sessao_vazia_que_o_mcp_carrega():
    texto = texto_do_tester("entrypoint.sh")
    assert f"printf '{{\"cookies\":[],\"origins\":[]}}' >{ARQUIVO_DA_SESSAO}" in texto


def test_entrypoint_deixa_o_host_apagar_o_que_o_tester_grava_na_rodada():
    linhas = texto_do_tester("entrypoint.sh").splitlines()
    assert "umask 0000" in linhas
    assert linhas.index("umask 0000") < next(i for i, linha in enumerate(linhas) if linha.startswith("exec "))


def test_tester_sem_porta_publicada_e_fora_da_bridge():
    fonte = (RAIZ / "revisor_ia/tester_qa.py").read_text(encoding="utf-8")
    assert "--publish" not in fonte and '"bridge"' not in fonte


def test_scripts_do_tester_saem_com_fim_de_linha_lf():
    assert "*.sh text eol=lf" in texto_do_tester(".gitattributes").splitlines()
    assert [nome for nome in ("subir-tela.sh", "entrypoint.sh") if b"\r" in (TESTER / nome).read_bytes()] == []


@pytest.mark.parametrize("texto", ["QA_SENHA=abc123", "password: 'abc123'", 'senha: "abc123"',
                                   '{"password": "abc123"}', "Token : 'x'"])
def test_regex_de_senha_pega_atribuicao_e_objeto_com_valor(texto):
    assert SENHA_COM_VALOR.search(texto)


@pytest.mark.parametrize("texto", ["password: process.env.QA_SENHA", "senha: process.env.QA_BANCO_SENHA",
                                   '"js-tokens": "4.0.0"', "QA_SENHA=$REVISOR_QA_ADMIN_SENHA"])
def test_regex_de_senha_nao_acusa_leitura_de_variavel(texto):
    assert not SENHA_COM_VALOR.search(texto)


def test_versoes_do_playwright_core_no_lock_casam_com_a_base_da_imagem():
    base = re.search(r"playwright:v(\d+\.\d+\.\d+)-", texto_do_tester("Dockerfile")).group(1)
    lock = json_do_tester("package-lock.json")["packages"]
    versoes = {caminho: dados["version"] for caminho, dados in lock.items() if caminho.endswith("/playwright-core")}
    assert len(versoes) == 2
    assert [caminho for caminho, versao in versoes.items() if not versao.startswith(base)] == []


def revisao_do_chromium(arquivo):
    navegadores = json.loads(arquivo.read_text(encoding="utf-8"))["browsers"]
    return next(navegador["revision"] for navegador in navegadores if navegador["name"] == "chromium")


@pytest.mark.skipif(not (TESTER / "node_modules").is_dir(),
                    reason="sem tester/node_modules: rode npm ci --ignore-scripts em tester/ para conferir")
def test_as_duas_copias_do_playwright_usam_o_mesmo_chromium():
    copias = sorted((TESTER / "node_modules").glob("**/playwright-core/browsers.json"))
    assert len(copias) == 2
    assert len({revisao_do_chromium(copia) for copia in copias}) == 1


def test_kit_do_tester_nao_tem_senha_com_valor():
    arquivos = [arquivo for arquivo in TESTER.iterdir() if arquivo.is_file()]
    assert [arquivo.name for arquivo in arquivos if SENHA_COM_VALOR.search(arquivo.read_text(encoding="utf-8"))] == []
    assert "password: process.env.QA_BANCO_SENHA" in texto_do_tester("consultar.mjs")


PREPARO = RAIZ / "scripts/preparar-maquina.ps1"
PASTA_DA_IMAGEM = {IMAGEM_AGENTE: "agente", IMAGEM_TESTER: "tester", IMAGEM_ERP_QA: "erp-qa",
                   IMAGEM_SAIDA_QA: "saida-qa"}


def _versao_do_claude_no_ci():
    texto = (RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    return re.search(r"CLAUDE_CODE_VERSAO: .*'(\d+\.\d+\.\d+)'", texto).group(1)


def test_preparo_monta_cada_imagem_que_a_partida_confere():
    texto = PREPARO.read_text(encoding="utf-8-sig")
    assert set(PASTA_DA_IMAGEM) == set(IMAGENS_DA_REVISAO + IMAGENS_DO_TESTE)
    for imagem, pasta in PASTA_DA_IMAGEM.items():
        assert f"'{imagem}'" in texto and f"'{pasta}'" in texto
        assert (RAIZ / pasta / "Dockerfile").is_file()


def test_preparo_cria_os_volumes_do_erp_e_usa_a_versao_do_claude_do_ci():
    texto = PREPARO.read_text(encoding="utf-8-sig")
    assert f"'{VOLUME_MAVEN}'" in texto and f"'{VOLUME_NODE}'" in texto
    assert f"$ClaudeCodeVersao = '{_versao_do_claude_no_ci()}'" in texto


def test_preparo_nunca_pede_nem_grava_credencial():
    texto = PREPARO.read_text(encoding="utf-8-sig")
    assert not SENHA_COM_VALOR.search(texto)
    for comando in ("Read-Host", "Get-Credential", "Get-Content", "Set-Content", "Out-File", "Add-Content"):
        assert comando not in texto


def test_preparo_para_no_primeiro_erro_e_tem_bom_para_o_windows_powershell():
    """O Windows PowerShell 5.1 lê .ps1 sem BOM como ANSI: os acentos das mensagens virariam lixo."""
    assert PREPARO.read_bytes().startswith(codecs.BOM_UTF8)
    texto = PREPARO.read_text(encoding="utf-8-sig")
    assert "$ErrorActionPreference = 'Stop'" in texto
    assert texto.count("$LASTEXITCODE -ne 0") >= 2  # o `docker version` e o `docker` de cada passo


def test_readme_lista_para_o_linux_os_mesmos_passos_do_preparo():
    texto = (RAIZ / "README.md").read_text(encoding="utf-8")
    for imagem, pasta in PASTA_DA_IMAGEM.items():
        assert re.search(rf"^\s*docker build -t {re.escape(imagem)} .*\b{pasta}$", texto, re.MULTILINE), imagem
    assert f"CLAUDE_CODE_VERSAO={_versao_do_claude_no_ci()}" in texto
    for volume in (VOLUME_MAVEN, VOLUME_NODE):
        assert f"docker volume create {volume}" in texto
    assert "Deixe-a em `false` até a B6" not in texto

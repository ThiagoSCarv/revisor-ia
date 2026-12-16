import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CREDENCIAIS = {"CLAUDE_CODE_OAUTH_TOKEN", "REVISOR_JIRA_TOKEN", "REVISOR_BITBUCKET_TOKEN"}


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


def test_porta_publicada_so_em_127_e_senha_so_pelo_nome_no_codigo():
    fontes = "\n".join(p.read_text(encoding="utf-8") for p in sorted((RAIZ / "revisor_ia").glob("*.py")))
    publicadas = re.findall(r'"--publish",\s*f?"([^"]*)"', fontes)
    assert publicadas and all(p.startswith("127.0.0.1:") for p in publicadas)
    assert not re.search(r'"-p",\s*f"', fontes)
    assert not re.search(r'"-e",\s*f?"[^"]*(?:PASS|SENHA|TOKEN)[^"]*=', fontes)

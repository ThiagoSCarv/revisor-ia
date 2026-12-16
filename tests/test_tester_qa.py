import json

import pytest
from conftest import config_qa

from revisor_ia import agente, erp_qa, tester_qa
from revisor_ia.constantes import PapelDoTester
from revisor_ia.vigia import Pendente

RODADA = erp_qa.NomeDaRodada.da_pendente(Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300"))
REDE = "revisor-qa-proj-1-20261214100000"
SEGREDOS = ("oauth-segredo-123", "admin-segredo-1", "persona-segredo-1", "leitura-segredo-1", "escrita-segredo-1",
            "jira-segredo-456", "bb-segredo-789")


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    return tmp_path / "base"


def comando(papel=PapelDoTester.ADMIN, **campos):
    return tester_qa.comando_tester(config_qa(**campos), RODADA, papel, "/host/rodada")


def test_tester_fica_so_na_rede_da_rodada_sem_porta_publicada(base):
    linha = comando()
    assert linha[linha.index("--network") + 1] == REDE
    assert linha[linha.index("--network-alias") + 1] == "tester"
    assert "bridge" not in linha and "--publish" not in linha
    assert "-p" not in linha[:linha.index("revisor-ia-tester:fase1")]


def test_tester_roda_com_as_travas_e_a_memoria_do_chromium(base):
    texto = " ".join(comando())
    for trecho in ("--rm -i", "--user 10001:10001", "--cap-drop ALL", "--security-opt no-new-privileges",
                   "--memory 4g", "--memory-swap 4g", "--shm-size 1g", "--pids-limit 512"):
        assert trecho in texto, trecho
    assert "docker.sock" not in texto


def test_tester_monta_so_a_worktree_do_agente_e_os_catalogos_para_leitura_e_a_rodada_para_escrita(base):
    linha = comando()
    montagens = [linha[i + 1] for i, parte in enumerate(linha) if parte == "-v"]
    assert montagens == [f"{base / 'trabalho' / 'wt'}:/trabalho/wt:ro", "/srv/catalogos:/catalogos:ro",
                         "/host/rodada:/rodada"]


def test_tester_recebe_os_valores_so_pelo_ambiente_do_docker(base):
    linha = comando()
    texto = " ".join(linha)
    assert all(segredo not in texto for segredo in SEGREDOS)
    nomes = [linha[i + 1] for i, parte in enumerate(linha) if parte == "-e"]
    assert set(nomes) >= {"CLAUDE_CODE_OAUTH_TOKEN", "QA_LOGIN", "QA_SENHA", "QA_BANCO_USUARIO", "QA_BANCO_SENHA",
                          "QA_BANCO_SCHEMA", "QA_BANCO_HOST", "QA_BANCO_PORTA", "QA_ERP_URL", "QA_PASTA_RODADA",
                          "HTTPS_PROXY", "NO_PROXY"}
    assert all("=" not in nome for nome in nomes if nome != "LANG=C.UTF-8")


def test_tester_roda_o_claude_com_o_kit_e_o_schema_do_tester(base):
    linha = comando(max_turns_teste=150)
    texto = " ".join(linha)
    assert linha[linha.index("revisor-ia-tester:fase1") + 1] == "-p"
    for trecho in ("--max-turns 150", "--output-format json", "--mcp-config /opt/tester/mcp-playwright.json",
                   "--strict-mcp-config", "--settings /opt/tester/settings-tester.json",
                   "--permission-mode dontAsk", "--tools Bash,Read,Write,Edit,Glob,Grep"):
        assert trecho in texto, trecho
    assert json.loads(linha[linha.index("--json-schema") + 1])["required"][0] == "incompleto"


def test_comando_do_tester_serve_a_janela(base):
    linha = comando(papel=PapelDoTester.PERMISSOES)
    assert agente.nome_do_container(linha) == "revisor-tester-proj-1-20261214100000-permissoes"
    assert "--output-format stream-json --verbose" in " ".join(agente.para_stream_json(linha))


def test_admin_recebe_so_o_login_do_admin():
    ambiente = tester_qa.ambiente_do_tester(config_qa(), PapelDoTester.ADMIN, "http://erp:8080")
    assert (ambiente["QA_LOGIN"], ambiente["QA_SENHA"]) == ("admin.qa", "admin-segredo-1")
    assert "persona-segredo-1" not in ambiente.values()


def test_permissoes_recebe_so_o_login_da_persona():
    ambiente = tester_qa.ambiente_do_tester(config_qa(), PapelDoTester.PERMISSOES, "http://erp:8080")
    assert (ambiente["QA_LOGIN"], ambiente["QA_SENHA"]) == ("persona.qa", "persona-segredo-1")
    assert "admin-segredo-1" not in ambiente.values()


def test_ambiente_do_tester_leva_o_banco_de_leitura_a_saida_e_o_erp_e_nada_do_jira():
    ambiente = tester_qa.ambiente_do_tester(config_qa(), PapelDoTester.ADMIN, "http://erp:8080")
    assert (ambiente["QA_BANCO_USUARIO"], ambiente["QA_BANCO_SENHA"]) == ("leitor", "leitura-segredo-1")
    assert (ambiente["QA_BANCO_HOST"], ambiente["HTTPS_PROXY"]) == ("saida", "http://saida:8888")
    assert (ambiente["QA_ERP_URL"], ambiente["QA_PASTA_RODADA"], ambiente["QA_BANCO_SCHEMA"]) == (
        "http://erp:8080", "/rodada", "erp")
    assert ambiente["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth-segredo-123"
    proibidos = ("escrita-segredo-1", "jira-segredo-456", "bb-segredo-789")
    assert all(segredo not in ambiente.values() for segredo in proibidos)


def test_cada_variavel_do_comando_tem_valor_no_ambiente(base):
    nomes = {nome for nome in tester_qa.VARIAVEIS_DO_TESTER}
    assert nomes <= set(tester_qa.ambiente_do_tester(config_qa(), PapelDoTester.ADMIN, "http://erp:8080"))

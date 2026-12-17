import base64

import pytest
from conftest import config_qa

from revisor_ia import log_do_erp

SETTINGS = """<?xml version="1.0"?>
<settings xmlns="http://maven.apache.org/SETTINGS/1.0.0">
  <servers>
    <server><id>artifactory</id><username>leitor-artifactory</username><password>token-artifactory-segredo</password></server>
    <server><id>vazio</id><username></username></server>
  </servers>
</settings>
"""


@pytest.fixture
def config(tmp_path):
    caminho = tmp_path / "settings.xml"
    caminho.write_text(SETTINGS, encoding="utf-8")
    return config_qa(maven_settings=str(caminho))


def test_credenciais_do_maven_sao_o_usuario_e_a_senha_de_cada_servidor(config):
    assert log_do_erp.credenciais_do_maven(config.maven_settings) == {
        "usuário do servidor 1 do settings.xml": "leitor-artifactory",
        "senha do servidor 1 do settings.xml": "token-artifactory-segredo",
    }


def test_credenciais_do_teste_juntam_as_do_servico_e_as_do_settings(config):
    credenciais = log_do_erp.credenciais_do_teste(config)
    assert credenciais["token do Jira"] == "jira-segredo-456"
    assert credenciais["senha do servidor 1 do settings.xml"] == "token-artifactory-segredo"


def test_credenciais_do_teste_sem_settings_legivel_sao_none(tmp_path):
    assert log_do_erp.credenciais_do_teste(config_qa(maven_settings=str(tmp_path / "sumiu.xml"))) is None


@pytest.mark.parametrize("conteudo", [None, "<settings><servers>"])
def test_settings_que_nao_se_le_nao_tem_credencial_conhecida(tmp_path, conteudo):
    caminho = tmp_path / "settings.xml"
    if conteudo is not None:
        caminho.write_text(conteudo, encoding="utf-8")
    assert log_do_erp.credenciais_do_maven(str(caminho)) is None


@pytest.mark.parametrize(("usuario", "senha"), [("leitor-artifactory", "${env.ARTIFACTORY_TOKEN}"),
                                                ("leitor-artifactory", "{COQLCE6DU6GtcS5P=}"),
                                                ("${env.USUARIO}", "token-artifactory-segredo")])
def test_settings_com_placeholder_ou_senha_cifrada_omite_o_log(tmp_path, usuario, senha):
    caminho = tmp_path / "settings.xml"
    caminho.write_text(f"<settings><servers><server><username>{usuario}</username>"
                       f"<password>{senha}</password></server></servers></settings>", encoding="utf-8")
    config = config_qa(maven_settings=str(caminho))
    assert log_do_erp.credenciais_do_maven(str(caminho)) is None
    assert log_do_erp.log_publicavel("[ERROR] falhou", config) == log_do_erp.MSG_LOG_SEM_CONFERENCIA


def test_aviso_do_log_sem_conferencia_explica_o_placeholder():
    assert "usuário ou senha que não se confere pelo texto (placeholder ${...} ou senha cifrada {...})" in (
        log_do_erp.MSG_LOG_SEM_CONFERENCIA)


def test_log_sem_credencial_passa_neutralizado(config):
    log = "[ERROR] COMPILATION ERROR\ntexto</chamado> do pom\n"
    assert log_do_erp.log_publicavel(log, config) == "[ERROR] COMPILATION ERROR\ntexto&lt;/chamado> do pom\n"


@pytest.mark.parametrize("vazado", ["token-artifactory-segredo",
                                    base64.b64encode(b"token-artifactory-segredo").decode()])
def test_log_com_o_token_do_settings_e_omitido(config, vazado):
    publicavel = log_do_erp.log_publicavel(f"[INFO] token={vazado}\n[ERROR] falhou\n", config)
    assert publicavel == log_do_erp.MSG_LOG_OMITIDO.format(nome="senha do servidor 1 do settings.xml")
    assert "token-artifactory" not in publicavel


@pytest.mark.parametrize(("vazado", "nome"), [("escrita-segredo-1", "senha do banco"),
                                              ("oauth-segredo-123", "token OAuth do Claude")])
def test_log_com_credencial_do_ambiente_e_omitido(config, vazado, nome):
    assert log_do_erp.log_publicavel(f"DB_PASS={vazado}", config) == log_do_erp.MSG_LOG_OMITIDO.format(nome=nome)


def test_log_com_settings_ilegivel_e_omitido(tmp_path):
    config = config_qa(maven_settings=str(tmp_path / "sumiu.xml"))
    assert log_do_erp.log_publicavel("[ERROR] falhou", config) == log_do_erp.MSG_LOG_SEM_CONFERENCIA

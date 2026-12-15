import pytest

from revisor_ia.config import ConfiguracaoInvalida, carregar


def test_ausente_vale_o_mais_seguro():
    config = carregar({})
    assert (config.ativo, config.devolver, config.sombra) == (False, False, True)


@pytest.mark.parametrize("valor", ["sim", "1", "yes", "on", ""])
def test_valor_invalido_vale_o_mais_seguro(valor):
    config = carregar({"REVISOR_ATIVO": valor, "REVISOR_DEVOLVER": valor, "REVISOR_SOMBRA": valor})
    assert (config.ativo, config.devolver, config.sombra) == (False, False, True)


def test_so_true_liga_e_so_false_desliga_a_sombra():
    config = carregar({"REVISOR_ATIVO": "true", "REVISOR_DEVOLVER": "true", "REVISOR_SOMBRA": "false"})
    assert (config.ativo, config.devolver, config.sombra) == (True, True, False)


def test_chave_da_api_definida_e_recusada():
    with pytest.raises(ConfiguracaoInvalida, match="ANTHROPIC_API_KEY"):
        carregar({"ANTHROPIC_API_KEY": "sk-qualquer"})


def test_exigir_credenciais_lista_o_que_falta():
    with pytest.raises(ConfiguracaoInvalida, match="CLAUDE_CODE_OAUTH_TOKEN"):
        carregar({"REVISOR_ATIVO": "true"}).exigir_credenciais()


def test_effort_e_max_turns_invalidos_usam_o_padrao():
    config = carregar({"REVISOR_EFFORT": "turbo", "REVISOR_MAX_TURNS": "abc"})
    assert (config.effort, config.max_turns, config.modelo) == ("high", 40, "claude-opus-5-5")


def test_credenciais_tem_os_tres_tokens():
    config = carregar({"CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_TOKEN": "b", "REVISOR_BITBUCKET_TOKEN": "c"})
    assert config.credenciais() == {
        "token OAuth do Claude": "a",
        "token do Jira": "b",
        "token do Bitbucket": "c",
    }


def test_repr_nao_vaza_tokens():
    config = carregar({
        "CLAUDE_CODE_OAUTH_TOKEN": "oauth-segredo-1",
        "REVISOR_JIRA_TOKEN": "jira-segredo-2",
        "REVISOR_BITBUCKET_TOKEN": "bb-segredo-3",
    })
    texto = repr(config)
    for token in ("oauth-segredo-1", "jira-segredo-2", "bb-segredo-3"):
        assert token not in texto


def test_sem_filtro_de_chaves_vale_o_projeto_inteiro():
    assert carregar({}).so_chaves == ()
    assert carregar({"REVISOR_SO_CHAVES": " "}).so_chaves == ()


def test_filtro_de_chaves_aceita_lista_separada_por_virgula():
    assert carregar({"REVISOR_SO_CHAVES": "proj-12, PROJ-3 ,"}).so_chaves == ("PROJ-12", "PROJ-3")


def test_filtro_de_chaves_recusa_o_que_nao_e_chave():
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_SO_CHAVES"):
        carregar({"REVISOR_SO_CHAVES": "PROJ-1) OR project = X"})


def test_exigir_credenciais_pede_o_projeto():
    base = {"CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_URL": "u", "REVISOR_JIRA_EMAIL": "e",
            "REVISOR_JIRA_TOKEN": "b", "REVISOR_BITBUCKET_TOKEN": "c", "REVISOR_REPO_URL": "r"}
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_PROJETO"):
        carregar({"REVISOR_ATIVO": "true", **base}).exigir_credenciais()
    carregar({"REVISOR_ATIVO": "true", "REVISOR_PROJETO": "proj", **base}).exigir_credenciais()


def test_projeto_vira_maiusculo_e_recusa_o_que_nao_e_chave_de_projeto():
    assert carregar({"REVISOR_PROJETO": " proj "}).projeto == "PROJ"
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_PROJETO"):
        carregar({"REVISOR_PROJETO": "a b"})


def test_arquivos_de_segredo_vem_da_lista_separada_por_virgula():
    assert carregar({"REVISOR_ARQUIVOS_SEGREDO": "a.txt, deploy/*/x.yaml ,"}).arquivos_segredo == (
        "a.txt", "deploy/*/x.yaml")
    assert carregar({}).arquivos_segredo == ()


CREDENCIAIS_TESTE = {
    "REVISOR_BANCO_HOST": "192.0.2.10", "REVISOR_BANCO_SCHEMA": "erp", "REVISOR_BANCO_USUARIO": "orq",
    "REVISOR_BANCO_SENHA": "senha-banco-1", "REVISOR_BANCO_LEITURA_USUARIO": "leitor",
    "REVISOR_BANCO_LEITURA_SENHA": "senha-leitura-2", "REVISOR_QA_ADMIN_LOGIN": "qa.admin",
    "REVISOR_QA_ADMIN_SENHA": "senha-admin-3", "REVISOR_QA_PERSONA_LOGIN": "qa.persona",
    "REVISOR_QA_PERSONA_SENHA": "senha-persona-4", "REVISOR_MAVEN_SETTINGS": "/opt/revisor/settings.xml",
}


@pytest.mark.parametrize(("valor", "esperado"), [("TRUE", True), ("true", True), ("sim", False), (None, False)])
def test_teste_usuario_so_liga_com_true(valor, esperado):
    ambiente = {} if valor is None else {"REVISOR_TESTE_USUARIO": valor}
    assert carregar(ambiente).teste_usuario is esperado


def test_exigir_credenciais_teste_lista_as_que_faltam():
    ambiente = {nome: valor for nome, valor in CREDENCIAIS_TESTE.items()
                if nome not in ("REVISOR_QA_PERSONA_SENHA", "REVISOR_BANCO_SENHA")}
    with pytest.raises(ConfiguracaoInvalida) as erro:
        carregar(ambiente).exigir_credenciais_teste()
    mensagem = str(erro.value)
    assert "REVISOR_QA_PERSONA_SENHA" in mensagem and "REVISOR_BANCO_SENHA" in mensagem
    assert "REVISOR_QA_ADMIN_SENHA" not in mensagem


def test_exigir_credenciais_teste_completas_nao_levanta():
    carregar(CREDENCIAIS_TESTE).exigir_credenciais_teste()


def test_campos_do_teste_vem_do_ambiente():
    config = carregar({**CREDENCIAIS_TESTE, "REVISOR_BANCO_PORTA": "3307", "REVISOR_TIMEOUT_TESTE_S": "120",
                       "REVISOR_MAX_TURNS_TESTE": "50"})
    assert (config.banco_host, config.banco_porta, config.banco_schema, config.banco_usuario,
            config.banco_leitura_usuario, config.qa_admin_login, config.qa_persona_login, config.maven_settings) == (
        "192.0.2.10", 3307, "erp", "orq", "leitor", "qa.admin", "qa.persona", "/opt/revisor/settings.xml")
    assert (config.timeout_teste_s, config.max_turns_teste) == (120, 50)


def test_numeros_do_teste_invalidos_usam_o_padrao():
    config = carregar({"REVISOR_BANCO_PORTA": "abc", "REVISOR_TIMEOUT_TESTE_S": "-1", "REVISOR_MAX_TURNS_TESTE": "0"})
    assert (config.banco_porta, config.timeout_teste_s, config.max_turns_teste) == (3306, 3600, 200)


def test_credenciais_teste_tem_as_senhas_do_banco_e_das_contas():
    assert carregar(CREDENCIAIS_TESTE).credenciais_teste() == {
        "senha do banco": "senha-banco-1",
        "senha do banco de leitura": "senha-leitura-2",
        "senha do admin de teste": "senha-admin-3",
        "senha da persona de teste": "senha-persona-4",
    }


def test_repr_nao_vaza_senhas_de_teste():
    texto = repr(carregar(CREDENCIAIS_TESTE))
    for senha in ("senha-banco-1", "senha-leitura-2", "senha-admin-3", "senha-persona-4"):
        assert senha not in texto

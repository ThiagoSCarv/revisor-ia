import pytest

from revisor_ia.config import Configuracao, ConfiguracaoInvalida, carregar, exigir_credenciais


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


@pytest.mark.parametrize("variavel, esperado", [
    ("REVISOR_ATIVO", (True, False, True)), ("REVISOR_DEVOLVER", (False, True, True))])
def test_ligar_uma_variavel_nao_liga_a_outra(variavel, esperado):
    config = carregar({variavel: "true"})
    assert (config.ativo, config.devolver, config.sombra) == esperado


@pytest.mark.parametrize("valor, ligado", [(None, False), ("sim", False), ("1", False), ("", False), ("true", True)])
def test_so_true_liga_o_pdf(valor, ligado):
    assert carregar({} if valor is None else {"REVISOR_PDF": valor}).pdf is ligado


def test_chave_da_api_definida_e_recusada():
    with pytest.raises(ConfiguracaoInvalida, match="ANTHROPIC_API_KEY"):
        carregar({"ANTHROPIC_API_KEY": "sk-qualquer"})


def test_exigir_credenciais_lista_o_que_falta():
    with pytest.raises(ConfiguracaoInvalida, match="CLAUDE_CODE_OAUTH_TOKEN"):
        exigir_credenciais(carregar({"REVISOR_ATIVO": "true"}))


def test_effort_e_max_turns_invalidos_usam_o_padrao():
    config = carregar({"REVISOR_EFFORT": "turbo", "REVISOR_MAX_TURNS": "abc"})
    assert (config.effort, config.max_turns, config.modelo) == ("high", 40, "claude-opus-5-5")


def test_credenciais_tem_os_tres_tokens():
    config = carregar({"CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_TOKEN": "b", "REVISOR_BITBUCKET_TOKEN": "c"})
    assert config.para_credenciais() == {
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
            "REVISOR_JIRA_TOKEN": "b", "REVISOR_BITBUCKET_TOKEN": "c", "REVISOR_REPO_URL": "r",
            "REVISOR_SOFTWARE": "SafeERP"}
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_PROJETO"):
        exigir_credenciais(carregar({"REVISOR_ATIVO": "true", **base}))
    exigir_credenciais(carregar({"REVISOR_ATIVO": "true", "REVISOR_PROJETO": "proj", **base}))


def test_software_aceita_nome_com_espaco_e_acento():
    assert carregar({"REVISOR_SOFTWARE": " SafePDV Desktop "}).software == "SafePDV Desktop"
    assert carregar({"REVISOR_SOFTWARE": "QueCardápio"}).software == "QueCardápio"


@pytest.mark.parametrize("valor", ['SafeERP" OR project = "X', "SafeERP\\", "SafeERP, SafePDV Desktop"])
def test_software_recusa_o_que_mudaria_a_jql(valor):
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_SOFTWARE"):
        carregar({"REVISOR_SOFTWARE": valor})


def test_projeto_vira_maiusculo_e_recusa_o_que_nao_e_chave_de_projeto():
    assert carregar({"REVISOR_PROJETO": " proj "}).projeto == "PROJ"
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_PROJETO"):
        carregar({"REVISOR_PROJETO": "a b"})


def test_projeto_recusa_jql_depois_da_chave():
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_PROJETO"):
        carregar({"REVISOR_PROJETO": "PROJ OR project = X"})


def test_arquivos_de_segredo_vem_da_lista_separada_por_virgula():
    assert carregar({"REVISOR_ARQUIVOS_SEGREDO": "a.txt, deploy/*/x.yaml ,"}).arquivos_segredo == (
        "a.txt", "deploy/*/x.yaml")
    assert carregar({}).arquivos_segredo == ()


def test_ambiente_completo_preenche_cada_campo():
    assert carregar({
        "REVISOR_ATIVO": " TRUE ", "REVISOR_DEVOLVER": "true", "REVISOR_SOMBRA": " False ",
        "CLAUDE_CODE_OAUTH_TOKEN": " oauth ", "REVISOR_JIRA_URL": "https://jira.teste//",
        "REVISOR_JIRA_EMAIL": "servico@teste", "REVISOR_JIRA_TOKEN": "jira", "REVISOR_BITBUCKET_TOKEN": "bitbucket",
        "REVISOR_REPO_URL": "https://bitbucket.teste/app.git/", "REVISOR_MODELO": "outro-modelo",
        "REVISOR_EFFORT": " XHIGH ", "REVISOR_MAX_TURNS": " 12 ", "REVISOR_SO_CHAVES": "PROJ-1",
        "REVISOR_PROJETO": "PROJ", "REVISOR_SOFTWARE": "SafeERP", "REVISOR_ARQUIVOS_SEGREDO": "a.txt",
    }) == Configuracao(
        ativo=True, devolver=True, sombra=False, oauth_claude="oauth", jira_url="https://jira.teste",
        jira_email="servico@teste", jira_token="jira", bitbucket_token="bitbucket",
        repo_url="https://bitbucket.teste/app.git/", modelo="outro-modelo", effort="xhigh", max_turns=12,
        so_chaves=("PROJ-1",), projeto="PROJ", software="SafeERP", arquivos_segredo=("a.txt",))


@pytest.mark.parametrize("valor", ["0", "-3", "1.5", ""])
def test_max_turns_que_nao_e_inteiro_positivo_usa_o_padrao(valor):
    assert carregar({"REVISOR_MAX_TURNS": valor}).max_turns == 40


def test_erros_da_configuracao_saem_em_ordem():
    invalidas = {"REVISOR_SO_CHAVES": "x, PROJ-1, y", "REVISOR_PROJETO": "a b"}
    with pytest.raises(ConfiguracaoInvalida, match="ANTHROPIC_API_KEY"):
        carregar({"ANTHROPIC_API_KEY": "sk-qualquer", **invalidas})
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_SO_CHAVES .*: X, Y$"):
        carregar(invalidas)


def test_sem_argumento_le_as_variaveis_do_processo(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("REVISOR_MODELO", "modelo-do-processo")
    assert carregar().modelo == "modelo-do-processo"


def test_exigir_credenciais_lista_todas_na_ordem():
    with pytest.raises(ConfiguracaoInvalida) as erro:
        exigir_credenciais(carregar({}))
    assert str(erro.value) == (
        "Falta no arquivo de ambiente: CLAUDE_CODE_OAUTH_TOKEN, REVISOR_JIRA_URL, REVISOR_JIRA_EMAIL, "
        "REVISOR_JIRA_TOKEN, REVISOR_BITBUCKET_TOKEN, REVISOR_REPO_URL, REVISOR_PROJETO, "
        "REVISOR_SOFTWARE")

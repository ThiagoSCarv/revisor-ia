import os

import pytest

from revisor_ia.config import (
    IMAGEM_TESTER,
    ConfiguracaoInvalida,
    Locais,
    aplicar_arquivo_env,
    carregar,
    carregar_arquivo_env,
    criar_pastas,
    locais,
    na_maquina,
)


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


@pytest.fixture
def credenciais_teste(tmp_path):
    """As credenciais do teste com um `settings.xml` que existe de verdade."""
    settings = tmp_path / "settings.xml"
    settings.write_text("<settings/>\n", encoding="utf-8")
    return {**CREDENCIAIS_TESTE, "REVISOR_MAVEN_SETTINGS": str(settings)}


@pytest.mark.parametrize(("valor", "esperado"), [("TRUE", True), ("true", True), ("sim", False), (None, False)])
def test_teste_usuario_so_liga_com_true(valor, esperado):
    ambiente = {} if valor is None else {"REVISOR_TESTE_USUARIO": valor}
    assert carregar(ambiente).teste_usuario is esperado


@pytest.mark.parametrize(("valor", "esperado"), [("true", True), ("TRUE", True), ("1", False), (None, False)])
def test_janelas_so_liga_com_true(valor, esperado):
    ambiente = {} if valor is None else {"REVISOR_JANELAS": valor}
    assert carregar(ambiente).janelas is esperado


def test_exigir_credenciais_teste_lista_as_que_faltam(credenciais_teste):
    ambiente = {nome: valor for nome, valor in credenciais_teste.items()
                if nome not in ("REVISOR_QA_PERSONA_SENHA", "REVISOR_BANCO_SENHA")}
    with pytest.raises(ConfiguracaoInvalida) as erro:
        carregar(ambiente).exigir_credenciais_teste()
    mensagem = str(erro.value)
    assert "REVISOR_QA_PERSONA_SENHA" in mensagem and "REVISOR_BANCO_SENHA" in mensagem
    assert "REVISOR_QA_ADMIN_SENHA" not in mensagem


def test_exigir_credenciais_teste_completas_nao_levanta(credenciais_teste):
    carregar(credenciais_teste).exigir_credenciais_teste()


@pytest.mark.parametrize("nome", ["REVISOR_QA_ADMIN_SENHA", "REVISOR_QA_PERSONA_SENHA", "REVISOR_BANCO_LEITURA_SENHA",
                                  "REVISOR_BANCO_SENHA"])
def test_senha_de_teste_curta_e_recusada_sem_mostrar_o_valor(credenciais_teste, nome):
    with pytest.raises(ConfiguracaoInvalida) as erro:
        carregar({**credenciais_teste, nome: "ab#12"}).exigir_credenciais_teste()
    mensagem = str(erro.value)
    assert nome in mensagem and "6" in mensagem
    assert "ab#12" not in mensagem
    assert sum(outra in mensagem for outra in CREDENCIAIS_TESTE if outra.endswith("_SENHA")) == 1


def test_senha_de_teste_com_6_caracteres_passa(credenciais_teste):
    carregar({**credenciais_teste, "REVISOR_QA_PERSONA_SENHA": "ab#123"}).exigir_credenciais_teste()


def test_settings_do_maven_relativo_e_recusado(credenciais_teste, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # o relativo existe a partir daqui, e mesmo assim é recusado
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_MAVEN_SETTINGS.*absoluto"):
        carregar({**credenciais_teste, "REVISOR_MAVEN_SETTINGS": "settings.xml"}).exigir_credenciais_teste()


def test_settings_do_maven_com_virgula_no_caminho_e_recusado(credenciais_teste, tmp_path):
    settings = tmp_path / "a,b.xml"  # a vírgula quebraria o --mount type=bind,src=...
    settings.write_text("<settings/>\n", encoding="utf-8")
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_MAVEN_SETTINGS.*vírgula"):
        carregar({**credenciais_teste, "REVISOR_MAVEN_SETTINGS": str(settings)}).exigir_credenciais_teste()


@pytest.mark.parametrize("nome", ["nao-existe.xml", ""])
def test_settings_do_maven_que_nao_e_arquivo_e_recusado(credenciais_teste, tmp_path, nome):
    caminho = str(tmp_path / nome)  # "" é a própria pasta
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_MAVEN_SETTINGS.*arquivo"):
        carregar({**credenciais_teste, "REVISOR_MAVEN_SETTINGS": caminho}).exigir_credenciais_teste()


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


def test_porta_do_erp_qa_vem_do_ambiente():
    assert carregar({"REVISOR_PORTA_ERP_QA": "8191"}).porta_erp_qa == 8191


@pytest.mark.parametrize("valor", [None, "", "abc", "0", "-1", "65536", "99999"])
def test_porta_do_erp_qa_ausente_ou_invalida_vale_8090(valor):
    ambiente = {} if valor is None else {"REVISOR_PORTA_ERP_QA": valor}
    assert carregar(ambiente).porta_erp_qa == 8090


@pytest.mark.parametrize(("valor", "esperado"), [("1", 1), ("65535", 65535), ("65536", 3306), ("70000", 3306)])
def test_porta_do_banco_fora_de_1_a_65535_vale_o_padrao(valor, esperado):
    assert carregar({"REVISOR_BANCO_PORTA": valor}).banco_porta == esperado


def test_porta_do_erp_qa_no_limite_vale():
    assert carregar({"REVISOR_PORTA_ERP_QA": "65535"}).porta_erp_qa == 65535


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


def test_locais_sem_base_mantem_os_caminhos_do_container():
    assert locais({}) == Locais(
        dir_clone="/repo", dir_trabalho="/trabalho", dir_worktree="/trabalho/wt", dir_dados="/dados",
        arquivo_banco="/dados/revisor.sqlite", arquivo_trava="/dados/revisor.lock",
        arquivo_bloqueio="/dados/BLOQUEADO", dir_calibragem="/dados/calibragem", origem_trabalho="revisor-trabalho")
    assert locais({"REVISOR_DIR_BASE": "  "}) == locais({})


def test_locais_com_base():
    lugar = locais({"REVISOR_DIR_BASE": "/b"})
    assert lugar.arquivo_banco == os.path.join("/b", "dados", "revisor.sqlite")
    assert lugar.origem_trabalho == os.path.join("/b", "trabalho")
    assert (lugar.dir_clone, lugar.dir_worktree, lugar.arquivo_trava, lugar.arquivo_bloqueio, lugar.dir_calibragem) == (
        os.path.join("/b", "repo"), os.path.join("/b", "trabalho", "wt"), os.path.join("/b", "dados", "revisor.lock"),
        os.path.join("/b", "dados", "BLOQUEADO"), os.path.join("/b", "dados", "calibragem"))


def test_locais_le_o_ambiente_do_processo(monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", "/base-do-processo")
    assert locais().dir_dados.startswith("/base-do-processo")


def test_criar_pastas_so_com_base(tmp_path):
    criar_pastas({})
    assert not (tmp_path / "dados").exists()
    criar_pastas({"REVISOR_DIR_BASE": str(tmp_path)})
    assert (tmp_path / "dados").is_dir() and (tmp_path / "trabalho").is_dir()


def test_arquivo_env_nao_sobrescreve_o_ambiente(tmp_path):
    arquivo = tmp_path / "revisor.env"
    arquivo.write_text("A=1\nB=2\n", encoding="utf-8")
    ambiente = {"A": "9"}
    aplicar_arquivo_env(ambiente, str(arquivo))
    assert ambiente == {"A": "9", "B": "2"}


def test_arquivo_env_ignora_comentario_e_linha_vazia(tmp_path):
    arquivo = tmp_path / "revisor.env"
    arquivo.write_text("# comentário=x\n\n   \nA=1\n  # outro\nB = valor com = dentro \nC=\nsem_igual\n"
                       'D="entre aspas"\n', encoding="utf-8")
    assert carregar_arquivo_env(str(arquivo)) == {"A": "1", "B": "valor com = dentro", "C": "", "D": "entre aspas"}


def test_arquivo_env_vem_de_revisor_env_arquivo(tmp_path):
    arquivo = tmp_path / "outro.env"
    arquivo.write_text("REVISOR_DIR_BASE=/b\n", encoding="utf-8")
    ambiente = {"REVISOR_ENV_ARQUIVO": str(arquivo)}
    aplicar_arquivo_env(ambiente, None)
    assert ambiente["REVISOR_DIR_BASE"] == "/b"


def test_arquivo_env_padrao_ausente_nao_faz_nada(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ambiente = {}
    aplicar_arquivo_env(ambiente, None)
    assert ambiente == {}
    (tmp_path / "revisor.env").write_text("A=1\n", encoding="utf-8")
    aplicar_arquivo_env(ambiente, None)
    assert ambiente == {"A": "1"}


def test_arquivo_env_indicado_e_ausente_e_configuracao_invalida(tmp_path):
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_ENV_ARQUIVO"):
        aplicar_arquivo_env({"REVISOR_ENV_ARQUIVO": str(tmp_path / "nao-existe.env")}, None)


@pytest.mark.parametrize("base", ["dados", "C:", r".\revisor-ia-dados"])
def test_locais_com_base_relativa_e_configuracao_invalida(base):
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_DIR_BASE precisa ser um caminho absoluto"):
        locais({"REVISOR_DIR_BASE": base})


@pytest.mark.skipif(os.name == "nt", reason="no Windows esse caminho é absoluto")
def test_base_do_windows_dentro_do_container_linux_e_recusada():
    with pytest.raises(ConfiguracaoInvalida, match="absoluto"):
        locais({"REVISOR_DIR_BASE": r"C:\revisor-ia-dados"})


def test_criar_pastas_que_falha_vira_configuracao_invalida(tmp_path):
    arquivo = tmp_path / "um-arquivo"
    arquivo.write_text("", encoding="utf-8")
    with pytest.raises(ConfiguracaoInvalida, match="não foi possível criar a pasta"):
        criar_pastas({"REVISOR_DIR_BASE": str(arquivo)})


def test_arquivo_env_fora_de_utf8_e_configuracao_invalida(tmp_path):
    arquivo = tmp_path / "revisor.env"
    arquivo.write_bytes("REVISOR_PROJETO=MÁQUINA\n".encode("latin-1"))
    with pytest.raises(ConfiguracaoInvalida, match="salve o revisor.env em UTF-8"):
        carregar_arquivo_env(str(arquivo))


def test_porta_do_novnc_vem_do_ambiente_com_padrao_6080():
    assert carregar({}).porta_novnc == 6080
    assert carregar({"REVISOR_PORTA_NOVNC": "6090"}).porta_novnc == 6090


@pytest.mark.parametrize("valor", ["abc", "0", "-1", ""])
def test_porta_do_novnc_invalida_usa_o_padrao(valor):
    assert carregar({"REVISOR_PORTA_NOVNC": valor}).porta_novnc == 6080


def test_imagem_do_tester_e_a_da_fase1():
    assert IMAGEM_TESTER == "revisor-ia-tester:fase1"


def test_catalogos_vem_do_ambiente(tmp_path):
    assert carregar({"REVISOR_DIR_CATALOGOS": f" {tmp_path} "}).dir_catalogos == str(tmp_path)


def test_catalogos_existentes_passam(tmp_path):
    carregar({"REVISOR_DIR_CATALOGOS": str(tmp_path)}).exigir_catalogos()


def test_catalogos_ausentes_recusam_a_partida():
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_DIR_CATALOGOS"):
        carregar({}).exigir_catalogos()


@pytest.mark.parametrize("pasta", ["catalogos", "./catalogos", "C:catalogos"])
def test_catalogos_em_caminho_relativo_recusam_a_partida(pasta):
    with pytest.raises(ConfiguracaoInvalida, match="caminho absoluto"):
        carregar({"REVISOR_DIR_CATALOGOS": pasta}).exigir_catalogos()


def test_catalogos_em_pasta_que_nao_existe_recusam_a_partida(tmp_path):
    with pytest.raises(ConfiguracaoInvalida, match="não existe"):
        carregar({"REVISOR_DIR_CATALOGOS": str(tmp_path / "nao-existe")}).exigir_catalogos()


def test_catalogos_que_sao_arquivo_recusam_a_partida(tmp_path):
    arquivo = tmp_path / "catalogo-01-criacao.md"
    arquivo.write_text("# catálogo", encoding="utf-8")
    with pytest.raises(ConfiguracaoInvalida, match="não existe"):
        carregar({"REVISOR_DIR_CATALOGOS": str(arquivo)}).exigir_catalogos()


def test_na_maquina_so_com_a_base_definida():
    assert na_maquina(locais({"REVISOR_DIR_BASE": "/srv/revisor"})) is True
    assert na_maquina(locais({})) is False

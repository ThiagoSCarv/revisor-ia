"""O que a produção recebe da raiz de composição, sem subir o Docker nem falar com o Jira."""
import base64

import pytest

from conftest import ExecutarFalso, achado, config_teste, resultado_cli, saida, saida_revisao
from revisor_ia import composicao
from revisor_ia.modelos import Chamado
from revisor_ia.preparador import Preparo

PREPARO = Preparo("feature/PROJ-1", [], "h" * 40, "m" * 40, "completa", None, "diff", ["a"], [], [], "mapa")


@pytest.fixture
def docker(monkeypatch):
    executar = ExecutarFalso()
    monkeypatch.setattr("revisor_ia.agente.ContainerDocker.executar", lambda container, *pedido: executar(*pedido))
    return executar


def adaptadores(tmp_path):
    return composicao.adaptadores_de(config_teste(), str(tmp_path / "banco.sqlite"))


def test_revisor_e_verificador_usam_o_token_do_claude_e_o_proprio_schema(docker, tmp_path):
    vereditos = {"verificacoes": [{"indice": 0, "veredito": "confirmado", "motivo": "a:1"}]}
    docker.respostas = [resultado_cli(structured_output=saida()), resultado_cli(structured_output=vereditos)]
    reais = adaptadores(tmp_path)
    reais.revisor.revisar("p", "n")
    com_grave = saida_revisao([achado("grave")])
    assert reais.verificador.verificar(Chamado("PROJ-1", "r", "d"), PREPARO, com_grave, "v").situacao == "ok"
    assert [ambiente["CLAUDE_CODE_OAUTH_TOKEN"] for _, _, ambiente in docker.chamadas] == ["oauth-segredo-123"] * 2


def test_git_leva_o_token_do_bitbucket_e_o_clone_do_servico(monkeypatch, tmp_path):
    pedidos = []
    monkeypatch.setattr(composicao, "Git", lambda *argumentos: pedidos.append(argumentos))
    adaptadores(tmp_path)
    [(diretorio, ambiente)] = pedidos
    cabecalho, _, codificado = ambiente["GIT_CONFIG_VALUE_0"].rpartition(" ")
    assert (diretorio, cabecalho) == ("/repo", "Authorization: Basic")
    assert base64.b64decode(codificado) == b"x-token-auth:bb-segredo-789"


def test_jira_leva_o_endereco_e_a_conta_do_servico(monkeypatch, tmp_path):
    pedidos = []
    monkeypatch.setattr(composicao, "ClienteJira", lambda *argumentos: pedidos.append(argumentos))
    adaptadores(tmp_path)
    assert pedidos == [("https://jira.teste", "servico@teste", "jira-segredo-456")]


def test_caminhos_padrao_sao_os_do_container(tmp_path):
    reais = adaptadores(tmp_path)
    assert (reais.caminho_worktree, reais.arquivo_bloqueio) == ("/trabalho/wt", "/dados/BLOQUEADO")
    assert composicao.montar_calibragem.__defaults__[0] == "/dados/calibragem"
    assert (tmp_path / "banco.sqlite").exists()

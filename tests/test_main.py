import threading

import pytest
from conftest import DockerFalso, config_qa, config_teste

from revisor_ia import __main__ as principal
from revisor_ia import erp_qa
from revisor_ia.banco import Banco
from revisor_ia.config import CODIGO_CONFIGURACAO_INVALIDA, INTERVALO_CICLO_S, INTERVALO_INATIVO_S
from revisor_ia.constantes import Etapa
from revisor_ia.etapa_teste_usuario import EtapaTesteUsuario


class EventoFalso:
    def __init__(self, para_apos=1):
        self.esperas = []
        self.para_apos = para_apos
        self.setado = False

    def is_set(self):
        return self.setado

    def set(self):
        self.setado = True

    def wait(self, tempo=None):
        self.esperas.append(tempo)
        if len(self.esperas) >= self.para_apos:
            self.setado = True
        return self.setado


def test_evento_setado_sai_sem_rodar():
    evento = threading.Event()
    evento.set()
    chamadas = []
    principal.laco(config_teste(), evento, lambda: chamadas.append(1))
    assert chamadas == []


def test_excecao_no_ciclo_nao_derruba_o_laco():
    evento = EventoFalso(para_apos=2)
    chamadas = []

    def ciclo():
        chamadas.append(1)
        raise RuntimeError("falha")

    principal.laco(config_teste(), evento, ciclo)
    assert len(chamadas) == 2
    assert evento.esperas == [INTERVALO_CICLO_S, INTERVALO_CICLO_S]


def test_modo_inativo_espera_no_evento():
    evento = EventoFalso(para_apos=2)
    chamadas = []
    principal.laco(config_teste(ativo=False), evento, lambda: chamadas.append(1))
    assert chamadas == [] and evento.esperas == [INTERVALO_INATIVO_S, INTERVALO_INATIVO_S]


def test_configuracao_invalida_devolve_2(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert principal.main() == 2


def test_credencial_ausente_devolve_2(monkeypatch):
    monkeypatch.setenv("REVISOR_ATIVO", "true")
    for nome in ("CLAUDE_CODE_OAUTH_TOKEN", "REVISOR_JIRA_URL", "REVISOR_JIRA_EMAIL", "REVISOR_JIRA_TOKEN",
                 "REVISOR_BITBUCKET_TOKEN", "REVISOR_REPO_URL", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(nome, raising=False)
    assert principal.main() == 2


def test_main_com_teste_ligado_exige_credenciais_teste(monkeypatch):
    base = {"CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_URL": "https://jira.teste", "REVISOR_JIRA_EMAIL": "e",
            "REVISOR_JIRA_TOKEN": "b", "REVISOR_BITBUCKET_TOKEN": "c", "REVISOR_REPO_URL": "https://repo.teste/x.git",
            "REVISOR_PROJETO": "PROJ", "REVISOR_ATIVO": "true", "REVISOR_TESTE_USUARIO": "true"}
    for nome, valor in base.items():
        monkeypatch.setenv(nome, valor)
    for nome in ("ANTHROPIC_API_KEY", "REVISOR_BANCO_HOST", "REVISOR_BANCO_SCHEMA", "REVISOR_BANCO_USUARIO",
                 "REVISOR_BANCO_SENHA", "REVISOR_BANCO_LEITURA_USUARIO", "REVISOR_BANCO_LEITURA_SENHA",
                 "REVISOR_QA_ADMIN_LOGIN", "REVISOR_QA_ADMIN_SENHA", "REVISOR_QA_PERSONA_LOGIN",
                 "REVISOR_QA_PERSONA_SENHA", "REVISOR_MAVEN_SETTINGS"):
        monkeypatch.delenv(nome, raising=False)

    def nao_devia_passar_da_configuracao(*_):
        raise AssertionError("main passou da checagem de configuração")

    monkeypatch.setattr(principal.signal, "signal", lambda *_: None)
    monkeypatch.setattr(principal.preparador, "ambiente_git", nao_devia_passar_da_configuracao)
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA


def test_main_aplica_o_arquivo_de_ambiente_antes_de_carregar(monkeypatch):
    eventos = []
    monkeypatch.setattr(principal, "aplicar_arquivo_env", lambda ambiente, caminho: eventos.append("arquivo"))

    def carregar_falso():
        eventos.append("carregar")
        raise principal.ConfiguracaoInvalida("parar aqui")

    monkeypatch.setattr(principal, "carregar", carregar_falso)
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA
    assert eventos == ["arquivo", "carregar"]


def test_main_le_o_arquivo_indicado_e_cria_as_pastas_da_base(tmp_path, monkeypatch):
    base = tmp_path / "base"
    arquivo = tmp_path / "revisor.env"
    arquivo.write_text(f"REVISOR_DIR_BASE={base}\nREVISOR_ATIVO=false\n", encoding="utf-8")
    monkeypatch.setenv("REVISOR_ENV_ARQUIVO", str(arquivo))
    for nome in ("REVISOR_DIR_BASE", "REVISOR_ATIVO", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(nome, "")  # registra a variável para o monkeypatch apagar o que o arquivo gravar
        monkeypatch.delenv(nome)
    monkeypatch.setattr(principal.signal, "signal", lambda *_: None)
    monkeypatch.setattr(principal, "laco", lambda *_: None)
    assert principal.main() == 0
    assert (base / "dados").is_dir() and (base / "trabalho").is_dir()


def test_main_com_arquivo_indicado_ausente_devolve_2(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_ENV_ARQUIVO", str(tmp_path / "nao-existe.env"))
    monkeypatch.setattr(principal.signal, "signal", lambda *_: None)
    monkeypatch.setattr(principal, "laco", lambda *_: None)
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA


def _arquivo_de_ambiente(tmp_path, monkeypatch, texto, limpar=()):
    arquivo = tmp_path / "revisor.env"
    arquivo.write_text(texto, encoding="utf-8")
    monkeypatch.setenv("REVISOR_ENV_ARQUIVO", str(arquivo))
    for nome in ("ANTHROPIC_API_KEY", "REVISOR_DIR_BASE", "REVISOR_ATIVO", *limpar):
        monkeypatch.setenv(nome, "")  # registra a variável para o monkeypatch apagar o que o arquivo gravar
        monkeypatch.delenv(nome)
    monkeypatch.setattr(principal.signal, "signal", lambda *_: None)
    monkeypatch.setattr(principal, "laco", lambda *_: None)


def test_main_com_chave_da_api_so_no_arquivo_devolve_2(tmp_path, monkeypatch):
    _arquivo_de_ambiente(tmp_path, monkeypatch, "ANTHROPIC_API_KEY=sk-do-arquivo\n")
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA


def test_main_com_base_relativa_devolve_2(tmp_path, monkeypatch):
    _arquivo_de_ambiente(tmp_path, monkeypatch, "REVISOR_DIR_BASE=dados\n")
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA


def test_main_sem_poder_criar_as_pastas_devolve_2(tmp_path, monkeypatch):
    bloqueio = tmp_path / "um-arquivo"
    bloqueio.write_text("", encoding="utf-8")
    _arquivo_de_ambiente(tmp_path, monkeypatch, f"REVISOR_DIR_BASE={bloqueio}\n")
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA


def test_main_com_arquivo_fora_de_utf8_devolve_2(tmp_path, monkeypatch):
    _arquivo_de_ambiente(tmp_path, monkeypatch, "")
    (tmp_path / "revisor.env").write_bytes("REVISOR_PROJETO=MÁQUINA\n".encode("latin-1"))
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA


def test_revisao_e_verificacao_usam_o_executor_escolhido(monkeypatch):
    executor = object()
    monkeypatch.setattr(principal, "executor_de", lambda config: executor)
    etapa = principal.executores(config_teste(), None, None, None)[Etapa.REVISAO]
    assert etapa.revisar.keywords == {"executar": executor}
    assert etapa.verificar.keywords == {"executar": executor}


AMBIENTE_COM_TESTE = {
    "CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_URL": "https://jira.teste", "REVISOR_JIRA_EMAIL": "e",
    "REVISOR_JIRA_TOKEN": "b", "REVISOR_BITBUCKET_TOKEN": "c", "REVISOR_REPO_URL": "https://repo.teste/x.git",
    "REVISOR_PROJETO": "PROJ", "REVISOR_ATIVO": "true", "REVISOR_TESTE_USUARIO": "true",
    "REVISOR_BANCO_HOST": "192.0.2.10", "REVISOR_BANCO_SCHEMA": "erp", "REVISOR_BANCO_USUARIO": "orq",
    "REVISOR_BANCO_SENHA": "senha-banco-1", "REVISOR_BANCO_LEITURA_USUARIO": "leitor",
    "REVISOR_BANCO_LEITURA_SENHA": "senha-leitura-2", "REVISOR_QA_ADMIN_LOGIN": "qa.admin",
    "REVISOR_QA_ADMIN_SENHA": "senha-admin-3", "REVISOR_QA_PERSONA_LOGIN": "qa.persona",
    "REVISOR_QA_PERSONA_SENHA": "senha-persona-4", "REVISOR_MAVEN_SETTINGS": "/opt/revisor/settings.xml",
}


def test_main_com_teste_ligado_e_sem_catalogos_devolve_2(monkeypatch):
    for nome, valor in AMBIENTE_COM_TESTE.items():
        monkeypatch.setenv(nome, valor)
    for nome in ("ANTHROPIC_API_KEY", "REVISOR_DIR_CATALOGOS"):
        monkeypatch.delenv(nome, raising=False)

    def nao_devia_passar_da_configuracao(*_):
        raise AssertionError("main passou da checagem de configuração")

    monkeypatch.setattr(principal.signal, "signal", lambda *_: None)
    monkeypatch.setattr(principal.preparador, "ambiente_git", nao_devia_passar_da_configuracao)
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA


def test_sem_o_teste_so_a_revisao_tem_executor():
    assert set(principal.executores(config_teste(), Banco(":memory:"), None, None)) == {Etapa.REVISAO}


def test_com_o_teste_ligado_a_etapa_de_teste_tem_executor():
    executores = principal.executores(config_qa(), Banco(":memory:"), None, None)
    assert isinstance(executores[Etapa.TESTE_USUARIO], EtapaTesteUsuario)


AMBIENTE_SO_REVISAO = {
    "CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_URL": "https://jira.teste", "REVISOR_JIRA_EMAIL": "e",
    "REVISOR_JIRA_TOKEN": "b", "REVISOR_BITBUCKET_TOKEN": "c", "REVISOR_REPO_URL": "https://repo.teste/x.git",
    "REVISOR_PROJETO": "PROJ", "REVISOR_ATIVO": "true",
}


class PassouDaPartida(Exception):
    pass


def _ligado_com_docker(monkeypatch, docker):
    for nome, valor in AMBIENTE_SO_REVISAO.items():
        monkeypatch.setenv(nome, valor)
    for nome in ("ANTHROPIC_API_KEY", "REVISOR_TESTE_USUARIO"):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setattr(principal, "Docker", lambda: erp_qa.Docker(docker))
    monkeypatch.setattr(principal.signal, "signal", lambda *_: None)

    def passou(*_):
        raise PassouDaPartida

    monkeypatch.setattr(principal.preparador, "ambiente_git", passou)


def test_main_ligado_com_o_docker_parado_devolve_2_antes_de_montar_o_servico(monkeypatch):
    _ligado_com_docker(monkeypatch, DockerFalso({("version",): (1, "", "Cannot connect to the Docker daemon")}))
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA


def test_main_ligado_com_a_maquina_pronta_segue_para_o_servico(monkeypatch):
    _ligado_com_docker(monkeypatch, DockerFalso())
    with pytest.raises(PassouDaPartida):
        principal.main()


def test_main_desligado_nao_pergunta_ao_docker(monkeypatch):
    monkeypatch.setenv("REVISOR_ATIVO", "false")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    docker = DockerFalso()
    monkeypatch.setattr(principal, "Docker", lambda: erp_qa.Docker(docker))
    monkeypatch.setattr(principal.signal, "signal", lambda *_: None)
    monkeypatch.setattr(principal, "laco", lambda *_: None)
    assert principal.main() == 0
    assert docker.chamadas == []

import threading

from revisor_ia import __main__ as principal
from revisor_ia.config import CODIGO_CONFIGURACAO_INVALIDA, INTERVALO_CICLO_S, INTERVALO_INATIVO_S
from conftest import config_teste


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

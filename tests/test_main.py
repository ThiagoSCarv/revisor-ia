import logging
import signal
import threading
from datetime import date

import pytest

from revisor_ia import __main__ as principal
from revisor_ia.capa import Capa
from revisor_ia.config import INTERVALO_CICLO_S, INTERVALO_INATIVO_S
from revisor_ia.folha import Folha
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


@pytest.fixture
def servico(monkeypatch, tmp_path):
    """O serviço com o ciclo, o clone, os sinais e o evento trocados: devolve o que aconteceu e o evento."""
    eventos, evento = [], EventoFalso()
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(principal, "ARQUIVO_TRAVA", str(tmp_path / "trava"))
    monkeypatch.setattr(principal, "ARQUIVO_BANCO", str(tmp_path / "banco.sqlite"))
    monkeypatch.setattr(principal, "garantir_clone", lambda diretorio, url, ambiente: eventos.append(("clone", url)))
    monkeypatch.setattr("revisor_ia.ciclo.Ciclo.executar", lambda ciclo: eventos.append("ciclo"))
    monkeypatch.setattr(principal.signal, "signal", lambda sinal, tratar: eventos.append(sinal))
    monkeypatch.setattr(principal.threading, "Event", lambda: evento)
    return eventos, evento


def ligar(monkeypatch):
    ambiente = {"REVISOR_ATIVO": "true", "CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_URL": "https://j",
                "REVISOR_JIRA_EMAIL": "e", "REVISOR_JIRA_TOKEN": "t", "REVISOR_BITBUCKET_TOKEN": "b",
                "REVISOR_REPO_URL": "https://r", "REVISOR_PROJETO": "PROJ", "REVISOR_SOFTWARE": "SafeERP"}
    for nome, valor in ambiente.items():
        monkeypatch.setenv(nome, valor)


def test_servico_ativo_garante_o_clone_e_roda_o_ciclo(servico, monkeypatch, tmp_path):
    eventos, evento = servico
    ligar(monkeypatch)
    assert principal.main() == 0
    assert eventos == [signal.SIGTERM, signal.SIGINT, ("clone", "https://r"), "ciclo"]
    assert evento.esperas == [INTERVALO_CICLO_S] and (tmp_path / "banco.sqlite").exists()


def test_servico_ativo_com_a_trava_ocupada_pula_o_ciclo(servico, monkeypatch, tmp_path):
    eventos, evento = servico
    ligar(monkeypatch)
    with principal.trava(str(tmp_path / "trava")):
        assert principal.main() == 0
    assert eventos == [signal.SIGTERM, signal.SIGINT] and evento.esperas == [INTERVALO_CICLO_S]


def test_servico_inativo_nao_exige_credencial_nem_abre_o_banco(servico, monkeypatch, tmp_path):
    eventos, evento = servico
    ligar(monkeypatch)
    monkeypatch.setenv("REVISOR_ATIVO", "sim")
    monkeypatch.delenv("REVISOR_JIRA_TOKEN")
    assert principal.main() == 0
    assert eventos == [signal.SIGTERM, signal.SIGINT] and evento.esperas == [INTERVALO_INATIVO_S]
    assert list(tmp_path.iterdir()) == []


def test_gerar_o_pdf_nao_enche_o_log_com_as_linhas_das_fontes(caplog):
    caplog.set_level(logging.INFO)
    caplog.set_level(logging.NOTSET, logger="fontTools")  # o caplog devolve o nível original no fim do teste
    principal._configurar_log()
    folha = Folha(Capa("PROJ-1", False, date(2026, 12, 3)))
    folha.titulo("Título")
    assert folha.para_bytes().startswith(b"%PDF")
    assert [registro.name for registro in caplog.records if registro.name.startswith("fontTools")] == []

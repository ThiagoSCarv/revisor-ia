import json
import subprocess

import pytest

from painel import leitura
from painel.leitura import LeituraDoLimite, LimiteDaConta, SemLeitura, ambiente_do_claude, consultar_claude, leitura_da_saida
from painel.quadro import quadro
from painel.semana import em_utc

AGORA = em_utc("2026-12-23T12:00:00+00:00")
ZERA_EM = em_utc("2026-12-27T18:00:00+00:00")
LEITURA = LeituraDoLimite(55.0, ZERA_EM, AGORA)


def _evento(utilizacao=0.55, zera=1798394400):
    return {"type": "rate_limit_event",
            "rate_limit_info": {"unifiedWindows": {"seven_day": {"utilization": utilizacao, "resetsAt": zera}}}}


def _saida(*eventos):
    return "\n".join(json.dumps(evento) for evento in eventos)


class Relogio:
    def __init__(self):
        self.segundos = 0.0

    def __call__(self):
        return self.segundos


class Consulta:
    def __init__(self, *respostas):
        self.respostas, self.vezes = list(respostas), 0

    def __call__(self):
        self.vezes += 1
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta


def test_leitura_vem_do_ultimo_evento_de_limite():
    saida = _saida({"type": "system"}, _evento(0.38), _evento(0.55), {"type": "result"})
    assert leitura_da_saida(saida, AGORA) == LEITURA


def test_utilizacao_acima_do_limite_e_aceita():
    assert leitura_da_saida(_saida(_evento(1.09)), AGORA).total == pytest.approx(109)


@pytest.mark.parametrize("saida", [
    "", "lixo", "[]", "null", _saida({"type": "result"}), _saida({"type": "rate_limit_event"}),
    _saida({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": None}}),
    _saida(_evento("0.38")), _saida(_evento(True)), _saida(_evento(-0.1)), _saida(_evento(float("nan"))),
    _saida(_evento(zera="x")), _saida(_evento(zera=True)), _saida(_evento(zera=10**20)),
])
def test_saida_fora_do_formato_fica_sem_leitura(saida):
    with pytest.raises(SemLeitura):
        leitura_da_saida(saida, AGORA)


def test_so_consulta_de_novo_depois_de_dez_minutos():
    relogio, nova = Relogio(), LeituraDoLimite(56.0, ZERA_EM, AGORA)
    consulta = Consulta(LEITURA, nova)
    limite = LimiteDaConta(consulta, relogio)
    assert [limite.atual(), limite.atual()] == [LEITURA, LEITURA]
    relogio.segundos = 599
    assert (limite.atual(), consulta.vezes) == (LEITURA, 1)
    relogio.segundos = 600
    assert (limite.atual(), consulta.vezes) == (nova, 2)


def test_falha_mantem_a_ultima_leitura_e_nao_insiste_antes_da_hora(capsys):
    relogio = Relogio()
    consulta = Consulta(LEITURA, SemLeitura("TimeoutExpired"))
    limite = LimiteDaConta(consulta, relogio)
    limite.atual()
    relogio.segundos = 600
    assert [limite.atual(), limite.atual()] == [LEITURA, LEITURA]
    assert consulta.vezes == 2
    assert "TimeoutExpired" in capsys.readouterr().err


def test_sem_nenhuma_leitura_devolve_nulo():
    assert LimiteDaConta(Consulta(SemLeitura("x")), Relogio()).atual() is None


def test_claude_nao_recebe_credencial_do_banco_do_jira_nem_chave_paga():
    ambiente = {"PATH": "p", "CLAUDE_CODE_OAUTH_TOKEN": "t", "REVISOR_DB_SENHA": "s", "REVISOR_JIRA_TOKEN": "j",
                "ANTHROPIC_API_KEY": "k"}
    assert ambiente_do_claude(ambiente) == {"PATH": "p", "CLAUDE_CODE_OAUTH_TOKEN": "t"}


@pytest.mark.parametrize("erro", [FileNotFoundError("claude"), subprocess.TimeoutExpired("claude", 60)])
def test_claude_ausente_ou_lento_vira_sem_leitura(monkeypatch, erro):
    def falhar(*_, **__):
        raise erro

    monkeypatch.setattr(leitura.subprocess, "run", falhar)
    with pytest.raises(SemLeitura, match=type(erro).__name__):
        consultar_claude()


def test_consulta_nao_usa_ferramenta_nem_guarda_sessao(monkeypatch):
    chamadas = []

    def executar(comando, **opcoes):
        chamadas.append((comando, opcoes))
        return subprocess.CompletedProcess(comando, 0, stdout=_saida(_evento()))

    monkeypatch.setattr(leitura.subprocess, "run", executar)
    assert consultar_claude().total == pytest.approx(55)
    [(comando, opcoes)] = chamadas
    assert comando[comando.index("--tools") + 1] == ""
    assert "--no-session-persistence" in comando
    assert opcoes["timeout"] == 60


def test_total_entra_so_na_semana_atual():
    semanas = quadro([], AGORA, ZERA_EM, 20.0, LEITURA)["semanas"]
    assert [semana["total_da_conta"] for semana in semanas] == [None] * 5 + [55.0]
    assert semanas[-1]["total_lido_em"] == AGORA.isoformat()


def test_leitura_de_semana_que_ja_zerou_nao_vale():
    semana = quadro([], ZERA_EM, ZERA_EM, 20.0, LEITURA)["semanas"][-1]
    assert (semana["total_da_conta"], semana["total_lido_em"]) == (None, None)

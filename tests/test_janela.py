import json
import subprocess
from pathlib import Path

import pytest
from conftest import config_teste
from jsonschema import Draft202012Validator

from revisor_ia import agente, janela
from revisor_ia.revisor import SCHEMA_COMPACTO

RESULTADO = {"type": "result", "subtype": "success", "num_turns": 3, "total_cost_usd": 0.2,
             "structured_output": {"ok": True}}
POSICAO_PROMPT, POSICAO_SAIDA = 4, 5  # [python, -m, revisor_ia.visor, titulo, prompt, saida, --, comando...]


@pytest.fixture(autouse=True)
def removidos(monkeypatch):
    """Troca o `docker rm -f` por um falso que grava os nomes dos containers removidos."""
    nomes = []
    monkeypatch.setattr(janela, "remover_container", lambda nome, ambiente: nomes.append(nome))
    return nomes


class ProcessoFalso:
    def __init__(self, demora):
        self.demora = demora

    def wait(self, timeout=None):
        if self.demora:
            raise subprocess.TimeoutExpired("visor", timeout)
        return 0


class TerminalFalso:
    """Faz o papel da janela: grava no arquivo de saída o que o visor gravaria."""

    def __init__(self, fim=None, demora=False):
        self.fim = fim
        self.demora = demora
        self.abertos = []
        self.prompts = []
        self.encerrados = []

    def abrir(self, argumentos, ambiente):
        self.abertos.append((argumentos, ambiente))
        self.prompts.append(Path(argumentos[POSICAO_PROMPT]).read_text(encoding="utf-8"))
        if self.fim is not None:
            Path(argumentos[POSICAO_SAIDA]).write_text(json.dumps(self.fim), encoding="utf-8")
        return ProcessoFalso(self.demora)

    def encerrar(self, processo):
        self.encerrados.append(processo)


def comando(nome="revisor-agente-x-t1"):
    return agente.comando_docker(config_teste(), nome, SCHEMA_COMPACTO)


def executar(terminal, timeout_s=60):
    return janela.ExecutarEmJanela(terminal, timeout_s)(comando(), "revise isto", {"CLAUDE_CODE_OAUTH_TOKEN": "t"})


def test_no_windows_a_janela_e_um_console_novo():
    assert isinstance(janela.terminal_disponivel("nt", lambda _: None, {}), janela.ConsoleDoWindows)


def test_console_do_windows_abre_com_a_flag_de_console_novo(monkeypatch):
    abertos = []
    monkeypatch.setattr(janela.subprocess, "Popen", lambda argumentos, **opcoes: abertos.append(opcoes))
    janela.ConsoleDoWindows().abrir(["python"], {"SYSTEMROOT": "C:\\Windows"})
    assert abertos[0]["creationflags"] == janela.CREATE_NEW_CONSOLE
    assert abertos[0]["env"] == {"SYSTEMROOT": "C:\\Windows"}
    assert abertos[0]["cwd"] == janela.RAIZ_DO_PACOTE


def test_linux_sem_tela_roda_sem_janela():
    assert janela.terminal_disponivel("posix", lambda nome: f"/usr/bin/{nome}", {}) is None


def test_linux_sem_terminal_conhecido_roda_sem_janela():
    assert janela.terminal_disponivel("posix", lambda _: None, {"DISPLAY": ":0"}) is None


def test_linux_com_tela_usa_o_primeiro_terminal_que_espera():
    procurar = {"kitty": "/usr/bin/kitty", "xterm": "/usr/bin/xterm"}.get
    terminal = janela.terminal_disponivel("posix", procurar, {"WAYLAND_DISPLAY": "wayland-0"})
    assert terminal == janela.TerminalDoLinux(("/usr/bin/kitty",))


def test_konsole_roda_sem_se_desligar_do_processo():
    terminal = janela.terminal_disponivel("posix", {"konsole": "/usr/bin/konsole"}.get, {"DISPLAY": ":0"})
    assert terminal == janela.TerminalDoLinux(("/usr/bin/konsole", "--nofork", "-e"))


def test_terminal_do_linux_passa_as_variaveis_da_tela(monkeypatch):
    for nome in ("DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XAUTHORITY", "/home/x/.Xauthority")
    abertos = []
    monkeypatch.setattr(janela.subprocess, "Popen", lambda argumentos, **opcoes: abertos.append((argumentos, opcoes)))
    janela.TerminalDoLinux(("/usr/bin/xterm", "-e")).abrir(["python", "-m", "revisor_ia.visor"], {"PATH": "/usr/bin"})
    argumentos, opcoes = abertos[0]
    assert argumentos == ["/usr/bin/xterm", "-e", "python", "-m", "revisor_ia.visor"]
    assert opcoes["env"] == {"PATH": "/usr/bin", "WAYLAND_DISPLAY": "wayland-0", "XAUTHORITY": "/home/x/.Xauthority"}


def test_janela_roda_o_visor_com_o_titulo_o_prompt_e_o_comando_em_stream_json():
    terminal = TerminalFalso(fim={"codigo": 0, "resultado": RESULTADO, "erro": ""})
    executar(terminal)
    [(argumentos, ambiente)] = terminal.abertos
    assert argumentos[1:4] == ["-m", "revisor_ia.visor", "revisor-agente-x-t1"]
    assert argumentos[6] == "--"
    assert "--output-format stream-json --verbose" in " ".join(argumentos[7:])
    assert terminal.prompts == ["revise isto"]
    assert ambiente == {"CLAUDE_CODE_OAUTH_TOKEN": "t"}


def test_janela_devolve_o_result_como_o_stdout_do_modo_sem_janela():
    codigo, saida_padrao, _ = executar(TerminalFalso(fim={"codigo": 0, "resultado": RESULTADO, "erro": ""}))
    estruturada, metricas = agente.interpretar(saida_padrao, Draft202012Validator({}))
    assert codigo == 0 and estruturada == {"ok": True} and metricas.passos == 3


def test_janela_fechada_a_mao_vira_falha_do_agente_sem_travar_e_remove_o_container(removidos):
    assert executar(TerminalFalso(fim=None)) == (None, "", janela.MSG_JANELA_FECHADA)
    assert removidos == ["revisor-agente-x-t1"]


def test_sessao_sem_result_devolve_o_codigo_e_o_erro_do_visor():
    terminal = TerminalFalso(fim={"codigo": 125, "resultado": None, "erro": "Unable to find image"})
    assert executar(terminal) == (125, "", "Unable to find image")


def test_sessao_sem_result_e_sem_erro_diz_que_faltou_o_result():
    terminal = TerminalFalso(fim={"codigo": 0, "resultado": None, "erro": ""})
    assert executar(terminal) == (0, "", janela.MSG_SEM_RESULTADO)


def test_timeout_encerra_a_janela_e_remove_o_container(removidos):
    terminal = TerminalFalso(demora=True)
    codigo, saida_padrao, saida_erro = executar(terminal, timeout_s=60)
    assert codigo is None and saida_padrao == "" and saida_erro == agente.mensagem_de_timeout(60)
    assert len(terminal.encerrados) == 1 and removidos == ["revisor-agente-x-t1"]


def test_resultado_ja_gravado_vale_mesmo_quando_a_janela_passa_do_tempo(removidos):
    terminal = TerminalFalso(fim={"codigo": 0, "resultado": RESULTADO, "erro": ""}, demora=True)
    codigo, saida_padrao, _ = executar(terminal)
    estruturada, _ = agente.interpretar(saida_padrao, Draft202012Validator({}))
    assert codigo == 0 and estruturada == {"ok": True}
    assert len(terminal.encerrados) == 1 and removidos == ["revisor-agente-x-t1"]


def test_sem_janelas_o_executor_e_o_docker_direto():
    assert janela.executor_de(config_teste(janelas=False)) is agente.executar_docker


def test_com_janelas_e_terminal_o_executor_abre_janela():
    assert isinstance(janela.executor_de(config_teste(janelas=True), TerminalFalso), janela.ExecutarEmJanela)


def test_com_janelas_e_sem_terminal_avisa_e_roda_sem_janela(caplog):
    assert janela.executor_de(config_teste(janelas=True), lambda: None) is agente.executar_docker
    assert "sem janela" in caplog.text


def test_executar_agente_com_janela_e_imagem_ausente_sobe_erro_docker():
    terminal = TerminalFalso(fim={"codigo": 125, "resultado": None, "erro": "Unable to find image"})
    with pytest.raises(agente.ErroDocker):
        agente.executar_agente(config_teste(), "p", "revisor-agente-x", SCHEMA_COMPACTO, Draft202012Validator({}),
                               janela.ExecutarEmJanela(terminal, 60))


def test_executor_do_tester_sem_janela_e_o_docker_com_o_teto_do_teste():
    executar = janela.executor_do_tester(config_teste(janelas=False, timeout_teste_s=3600))
    assert executar.func is agente.executar_docker and executar.keywords == {"timeout_s": 3600}


def test_executor_do_tester_com_janelas_e_sem_terminal_mantem_o_teto_do_teste():
    executar = janela.executor_do_tester(config_teste(janelas=True, timeout_teste_s=3600), lambda: None)
    assert executar.func is agente.executar_docker and executar.keywords == {"timeout_s": 3600}


def test_executor_do_tester_com_janela_usa_o_teto_do_teste():
    executar = janela.executor_do_tester(config_teste(janelas=True, timeout_teste_s=3600), TerminalFalso)
    assert isinstance(executar, janela.ExecutarEmJanela) and executar.timeout_s == 3600

from revisor_ia import janela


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
    abertos = []
    monkeypatch.setattr(janela.subprocess, "Popen", lambda argumentos, **opcoes: abertos.append((argumentos, opcoes)))
    janela.TerminalDoLinux(("/usr/bin/xterm", "-e")).abrir(["python", "-m", "revisor_ia.visor"], {"PATH": "/usr/bin"})
    argumentos, opcoes = abertos[0]
    assert argumentos == ["/usr/bin/xterm", "-e", "python", "-m", "revisor_ia.visor"]
    assert opcoes["env"] == {"PATH": "/usr/bin", "WAYLAND_DISPLAY": "wayland-0"}

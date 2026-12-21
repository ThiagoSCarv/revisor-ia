import subprocess

from revisor_ia.agente import ContainerDocker


def test_timeout_remove_o_container_com_rm_f_e_conta_como_falha():
    chamadas = []

    def run_falso(comando, **opcoes):
        chamadas.append((comando, opcoes))
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(comando, 1)
        raise subprocess.TimeoutExpired(comando, 60)

    codigo, saida_padrao, saida_erro = ContainerDocker(run_falso).executar(
        ["docker", "run", "--name", "n-t1"], "p", {})
    assert chamadas[1][0] == ["docker", "rm", "-f", "n-t1"]
    assert chamadas[1][1]["timeout"] == 60
    assert codigo is None and "1800" in saida_erro


def test_timeout_com_docker_ausente_nao_propaga():
    chamadas = []

    def run_falso(comando, **opcoes):
        chamadas.append(comando)
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(comando, 1)
        raise OSError("docker sumiu")

    assert ContainerDocker(run_falso).executar(["docker", "run", "--name", "n-t1"], "p", {})[0] is None


def test_container_devolve_codigo_e_saidas_do_docker():
    def run_falso(comando, **opcoes):
        assert opcoes["input"] == "p" and opcoes["timeout"] == 1800 and opcoes["errors"] == "replace"
        return subprocess.CompletedProcess(comando, 3, "saída", "erro")

    assert ContainerDocker(run_falso).executar(["docker", "run", "--name", "n"], "p", {}) == (3, "saída", "erro")


class ComandoFalso:
    def __init__(self, ids="abc\ndef\n", erro=None):
        self.ids = ids
        self.erro = erro
        self.chamadas = []

    def __call__(self, comando, **opcoes):
        self.chamadas.append((comando, opcoes))
        if self.erro:
            raise self.erro
        return subprocess.CompletedProcess(comando, 0, self.ids if comando[1] == "ps" else "", "")


def test_remover_orfaos_lista_e_remove_cada_container(monkeypatch):
    monkeypatch.setenv("SEGREDO_QUALQUER", "x")
    executar = ComandoFalso()
    ContainerDocker(executar).remover_orfaos()
    assert executar.chamadas[0][0] == ["docker", "ps", "-aq", "--filter", "name=revisor-agente-"]
    assert [c[0] for c in executar.chamadas[1:]] == [["docker", "rm", "-f", "abc"], ["docker", "rm", "-f", "def"]]
    assert all(c[1]["timeout"] == 60 and "SEGREDO_QUALQUER" not in c[1]["env"] for c in executar.chamadas)


def test_remover_orfaos_engole_erro_e_timeout():
    ContainerDocker(ComandoFalso(erro=subprocess.TimeoutExpired("docker", 60))).remover_orfaos()
    ContainerDocker(ComandoFalso(erro=FileNotFoundError("docker"))).remover_orfaos()

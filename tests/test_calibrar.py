import json

import pytest

from conftest import FakeJira, RepoTeste, RevisarFalso, VerificarFalso, achado, config_teste, saida, \
    saida_revisao
from revisor_ia import calibrar
from revisor_ia.banco import Banco
from revisor_ia.calibrar import calibrar_chamado, calibrar_lote
from revisor_ia.ciclo import trava
from revisor_ia.config import PREFIXO_AGENTE
from revisor_ia.dominio import SaidaRevisao
from revisor_ia.jira import ErroJira
from revisor_ia.modelos import Metricas
from revisor_ia.erros import BranchAmbigua, BranchNaoEncontrada
from revisor_ia.preparador import ErroGit
from revisor_ia.erros import ErroDocker, LimiteUso
from revisor_ia.revisor import ResultadoRevisao
from revisor_ia.verificador import ResultadoVerificacao

CARIMBO = "20260101T000000Z"


def test_calibra_branch_ja_mesclada_sem_publicar(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-50")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.mesclar("feature/PROJ-50")
    repo.buscar()
    jira, banco = FakeJira(), Banco(":memory:")
    da_revisao = saida([achado("grave", problema="g1")])
    revisar = RevisarFalso(ResultadoRevisao(SaidaRevisao.de_dict(da_revisao), Metricas(custo_usd=0.7)),
                           str(tmp_path / "wt"))
    verificar = VerificarFalso(ResultadoVerificacao(saida_revisao(), Metricas(custo_usd=0.3), "ok", descartados=1))
    resultado = calibrar_chamado("PROJ-50", repo.git, jira, banco, config_teste(), revisar=revisar,
                                 verificar=verificar,
                                 caminho_worktree=str(tmp_path / "wt"), dir_saida=str(tmp_path / "calibragem"),
                                 carimbo=lambda: CARIMBO)
    assert resultado == "calibragem"
    assert "class B" in revisar.prompts[0] and "class M" not in revisar.prompts[0]
    assert jira.comentarios == []
    gravado = json.loads((tmp_path / "calibragem" / f"PROJ-50-high-{CARIMBO}.json").read_text(encoding="utf-8"))
    assert gravado["metricas"]["custo_usd"] == 1.0 and gravado["branch"] == "feature/PROJ-50"
    assert gravado["saida_revisao"] == da_revisao and gravado["saida"] == saida()
    assert (gravado["verificacao"], gravado["descartados"]) == ("ok", 1)
    assert "impacto" not in gravado
    assert gravado["custo_verificacao"] == 0.3
    assert banco.ultima_revisao_base("PROJ-50") is None
    assert banco.graves() == []


def preparar_repo(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-50")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.master()
    repo.buscar()
    return repo


def chamar(tmp_path, repo, revisar, verificar=None, **extra):
    return calibrar_chamado("PROJ-50", repo.git, FakeJira(), extra.pop("banco", Banco(":memory:")),
                            config_teste(), revisar=revisar, verificar=verificar or VerificarFalso(),
                            caminho_worktree=str(tmp_path / "wt"),
                            dir_saida=str(tmp_path / "calibragem"), carimbo=lambda: CARIMBO, **extra)


def ler_gravado(tmp_path):
    return json.loads((tmp_path / "calibragem" / f"PROJ-50-high-{CARIMBO}.json").read_text(encoding="utf-8"))


def ambiente_valido(monkeypatch, tmp_path):
    ambiente = {"CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_URL": "https://j", "REVISOR_JIRA_EMAIL": "e",
                "REVISOR_JIRA_TOKEN": "t", "REVISOR_BITBUCKET_TOKEN": "b", "REVISOR_REPO_URL": "https://r",
                "REVISOR_PROJETO": "PROJ"}
    for nome, valor in ambiente.items():
        monkeypatch.setenv(nome, valor)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(calibrar, "ARQUIVO_TRAVA", str(tmp_path / "trava"))
    monkeypatch.setattr(calibrar, "ARQUIVO_BANCO", str(tmp_path / "banco.sqlite"))


def test_container_da_calibragem_usa_o_prefixo_do_agente(tmp_path):
    repo = preparar_repo(tmp_path)
    nomes = []

    def revisar(config, prompt, nome):
        nomes.append(nome)
        return ResultadoRevisao(saida_revisao(), Metricas())

    chamar(tmp_path, repo, revisar)
    assert nomes[0].startswith(f"{PREFIXO_AGENTE}calibragem-proj-50-")


def test_limite_na_verificacao_preserva_a_saida_da_revisao(tmp_path):
    repo = preparar_repo(tmp_path)
    banco = Banco(":memory:")
    da_revisao = saida([achado("grave", problema="g1")])
    revisar = RevisarFalso(ResultadoRevisao(SaidaRevisao.de_dict(da_revisao), Metricas(custo_usd=0.7)))
    with pytest.raises(LimiteUso):
        chamar(tmp_path, repo, revisar, VerificarFalso(LimiteUso("usage limit")), banco=banco)
    gravado = ler_gravado(tmp_path)
    assert gravado["saida_revisao"] == da_revisao
    assert gravado["metricas"]["custo_usd"] == 0.7
    linha = banco.con.execute("SELECT resultado, custo_usd, modo FROM revisoes").fetchone()
    assert tuple(linha) == ("falha", 0.7, "calibragem")
    assert not list((tmp_path / "calibragem").glob("*.tmp"))


def test_erro_docker_na_verificacao_tambem_preserva(tmp_path):
    repo = preparar_repo(tmp_path)
    revisar = RevisarFalso(ResultadoRevisao(saida_revisao(), Metricas(custo_usd=0.7)))
    with pytest.raises(ErroDocker):
        chamar(tmp_path, repo, revisar, VerificarFalso(ErroDocker("docker")))
    assert (tmp_path / "calibragem" / f"PROJ-50-high-{CARIMBO}.json").exists()


def test_chave_invalida_nao_grava_nada(tmp_path):
    repo = preparar_repo(tmp_path)
    with pytest.raises(BranchNaoEncontrada):
        calibrar_chamado("../x", repo.git, FakeJira(), Banco(":memory:"), config_teste(),
                         dir_saida=str(tmp_path / "calibragem"))
    assert not (tmp_path / "calibragem").exists() and not (tmp_path.parent / "x.json").exists()


def test_worktree_e_limpa_quando_revisar_lanca(tmp_path):
    repo = preparar_repo(tmp_path)
    with pytest.raises(RuntimeError):
        chamar(tmp_path, repo, RevisarFalso(RuntimeError("falha"), str(tmp_path / "wt")))
    assert not (tmp_path / "wt").exists()


def test_vazamento_na_revisao_vira_credencial(tmp_path):
    repo = preparar_repo(tmp_path)
    vazada = saida([achado("grave", problema="usa oauth-segredo-123 no código")])
    resultado = chamar(tmp_path, repo, RevisarFalso(ResultadoRevisao(SaidaRevisao.de_dict(vazada), Metricas())))
    assert resultado == "credencial"
    gravado = ler_gravado(tmp_path)
    assert gravado["saida"] is None and gravado["saida_revisao"] is None
    assert "oauth-segredo-123" not in json.dumps(gravado)


def test_vazamento_na_revisao_nao_vai_ao_json_parcial_quando_a_verificacao_estoura_o_limite(tmp_path):
    repo = preparar_repo(tmp_path)
    banco = Banco(":memory:")
    vazada = saida([achado("grave", problema="usa oauth-segredo-123 no código")])
    revisar = RevisarFalso(ResultadoRevisao(SaidaRevisao.de_dict(vazada), Metricas()))
    with pytest.raises(LimiteUso):
        chamar(tmp_path, repo, revisar, VerificarFalso(LimiteUso("usage limit")), banco=banco)
    arquivos = list((tmp_path / "calibragem").glob("*")) if (tmp_path / "calibragem").exists() else []
    assert all("oauth-segredo-123" not in arquivo.read_text(encoding="utf-8") for arquivo in arquivos)
    assert banco.con.execute("SELECT saida_json FROM revisoes").fetchone()[0] is None


def test_vazamento_na_revisao_com_verificacao_limpa_vira_credencial(tmp_path):
    repo = preparar_repo(tmp_path)
    vazada = saida([achado("grave", problema="usa oauth-segredo-123 no código")])
    revisar = RevisarFalso(ResultadoRevisao(SaidaRevisao.de_dict(vazada), Metricas()))
    verificar = VerificarFalso(ResultadoVerificacao(saida_revisao(), Metricas(), "ok"))
    assert chamar(tmp_path, repo, revisar, verificar) == "credencial"
    gravado = ler_gravado(tmp_path)
    assert gravado["saida"] is None and gravado["saida_revisao"] is None
    assert "oauth-segredo-123" not in (tmp_path / "calibragem" / f"PROJ-50-high-{CARIMBO}.json").read_text(
        encoding="utf-8")


def test_lote_continua_apos_erro_do_chamado_e_devolve_4(capsys):
    def falso(chave, *args, **kwargs):
        if chave == "PROJ-1":
            raise ErroJira(500, "x")
        if chave == "PROJ-2":
            raise ErroGit("y")
        return "calibragem"

    assert calibrar_lote(["PROJ-1", "PROJ-2", "PROJ-3"], None, None, None, None, calibrar=falso) == 4
    texto = capsys.readouterr().out
    assert "PROJ-1: falhou (ErroJira)" in texto and "PROJ-2: falhou (ErroGit)" in texto
    assert "PROJ-3: calibragem" in texto


def test_branch_ambigua_nao_para_o_lote(capsys):
    def falso(chave, *args, **kwargs):
        if chave == "PROJ-1":
            raise BranchAmbigua(["feature/PROJ-1", "bugfix/PROJ-1-x"])
        return "calibragem"

    assert calibrar_lote(["PROJ-1", "PROJ-2"], None, None, None, None, calibrar=falso) == 0
    texto = capsys.readouterr().out
    assert "PROJ-1: mais de uma branch (feature/PROJ-1, bugfix/PROJ-1-x)" in texto
    assert "PROJ-2: calibragem" in texto


def test_lote_sem_falha_devolve_0():
    assert calibrar_lote(["PROJ-1"], None, None, None, None, calibrar=lambda *a, **k: "calibragem") == 0


def test_limite_para_o_lote_com_3():
    chamadas = []

    def falso(chave, *args, **kwargs):
        chamadas.append(chave)
        raise LimiteUso("cheio")

    assert calibrar_lote(["PROJ-1", "PROJ-2"], None, None, None, None, calibrar=falso) == 3
    assert chamadas == ["PROJ-1"]


def test_main_sem_argumentos_devolve_2():
    assert calibrar.main([]) == 2


def test_main_com_trava_ocupada_devolve_1(tmp_path, monkeypatch):
    ambiente_valido(monkeypatch, tmp_path)
    eventos = []
    monkeypatch.setattr(calibrar.preparador, "garantir_clone", lambda *a: eventos.append("clone"))
    monkeypatch.setattr(calibrar, "remover_orfaos", lambda: eventos.append("orfaos"))
    with trava(str(tmp_path / "trava")) as obtida:
        assert obtida
        assert calibrar.main(["PROJ-1"]) == 1
    assert eventos == []


def test_main_limpa_orfaos_e_clona_dentro_da_trava(tmp_path, monkeypatch):
    ambiente_valido(monkeypatch, tmp_path)
    eventos = []
    monkeypatch.setattr(calibrar.preparador, "garantir_clone", lambda *a: eventos.append("clone"))
    monkeypatch.setattr(calibrar.preparador, "buscar", lambda git: eventos.append("buscar"))
    monkeypatch.setattr(calibrar, "remover_orfaos", lambda: eventos.append("orfaos"))
    monkeypatch.setattr(calibrar, "calibrar_lote", lambda *a, **k: eventos.append("lote") or 0)
    assert calibrar.main(["PROJ-1"]) == 0
    assert eventos == ["clone", "orfaos", "buscar", "lote"]

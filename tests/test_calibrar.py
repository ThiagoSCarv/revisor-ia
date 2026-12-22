import json

import pytest

from conftest import Banco, FakeJira, RepoTeste, RevisarFalso, VerificarFalso, achado, adaptadores_de_teste, \
    config_teste, saida, saida_revisao
from revisor_ia import calibrar
from revisor_ia.calibrar import calibrar_lote
from revisor_ia.composicao import montar_calibragem
from revisor_ia.config import PREFIXO_AGENTE
from revisor_ia.dominio import SaidaRevisao
from revisor_ia.modelos import Metricas
from revisor_ia.trava import trava
from revisor_ia.erros import (BranchAmbigua, BranchNaoEncontrada, ErroDocker, FalhaRevisao, LimiteUso, TetoPassos,
                              erro_do_jira)
from revisor_ia.git import ErroGit
from revisor_ia.revisor import ResultadoRevisao
from revisor_ia.verificador import ResultadoVerificacao

CARIMBO = "20260101T000000Z"


def calibrar_chamado(tmp_path, chave, git, jira, banco, revisar, verificar, **config):
    adaptadores = adaptadores_de_teste(config_teste(**config), banco, jira, git, revisar, verificar,
                                       caminho_worktree=str(tmp_path / "wt"))
    calibragem = montar_calibragem(config_teste(**config), adaptadores, str(tmp_path / "calibragem"),
                                   lambda: CARIMBO)
    return calibragem(chave)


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
    resultado = calibrar_chamado(tmp_path, "PROJ-50", repo.git, jira, banco, revisar, verificar)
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
    return calibrar_chamado(tmp_path, "PROJ-50", repo.git, FakeJira(), extra.pop("banco", Banco(":memory:")), revisar,
                            verificar or VerificarFalso(), **extra)


def ler_gravado(tmp_path):
    return json.loads((tmp_path / "calibragem" / f"PROJ-50-high-{CARIMBO}.json").read_text(encoding="utf-8"))


def ambiente_valido(monkeypatch, tmp_path):
    ambiente = {"CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_URL": "https://j", "REVISOR_JIRA_EMAIL": "e",
                "REVISOR_JIRA_TOKEN": "t", "REVISOR_BITBUCKET_TOKEN": "b", "REVISOR_REPO_URL": "https://r",
                "REVISOR_PROJETO": "PROJ", "REVISOR_SOFTWARE": "SafeERP"}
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
        calibrar_chamado(tmp_path, "../x", repo.git, FakeJira(), Banco(":memory:"), None, None)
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
            raise erro_do_jira(500, "x")
        if chave == "PROJ-2":
            raise ErroGit("y")
        return "calibragem"

    assert calibrar_lote(["PROJ-1", "PROJ-2", "PROJ-3"], falso) == 4
    texto = capsys.readouterr().out
    assert "PROJ-1: falhou (ErroJira)" in texto and "PROJ-2: falhou (ErroGit)" in texto
    assert "PROJ-3: calibragem" in texto


def test_branch_ambigua_nao_para_o_lote(capsys):
    def falso(chave, *args, **kwargs):
        if chave == "PROJ-1":
            raise BranchAmbigua(["feature/PROJ-1", "bugfix/PROJ-1-x"])
        return "calibragem"

    assert calibrar_lote(["PROJ-1", "PROJ-2"], falso) == 0
    texto = capsys.readouterr().out
    assert "PROJ-1: mais de uma branch (feature/PROJ-1, bugfix/PROJ-1-x)" in texto
    assert "PROJ-2: calibragem" in texto


def test_lote_sem_falha_devolve_0():
    assert calibrar_lote(["PROJ-1"], lambda *a, **k: "calibragem") == 0


def test_limite_para_o_lote_com_3():
    chamadas = []

    def falso(chave, *args, **kwargs):
        chamadas.append(chave)
        raise LimiteUso("cheio")

    assert calibrar_lote(["PROJ-1", "PROJ-2"], falso) == 3
    assert chamadas == ["PROJ-1"]


def test_main_sem_argumentos_devolve_2():
    assert calibrar.main([]) == 2


def test_main_com_trava_ocupada_devolve_1(tmp_path, monkeypatch):
    ambiente_valido(monkeypatch, tmp_path)
    eventos = []
    monkeypatch.setattr(calibrar, "garantir_clone", lambda *a: eventos.append("clone"))
    monkeypatch.setattr(calibrar, "remover_orfaos", lambda: eventos.append("orfaos"))
    with trava(str(tmp_path / "trava")) as obtida:
        assert obtida
        assert calibrar.main(["PROJ-1"]) == 1
    assert eventos == []


def test_main_limpa_orfaos_e_clona_dentro_da_trava(tmp_path, monkeypatch):
    ambiente_valido(monkeypatch, tmp_path)
    eventos = []
    monkeypatch.setattr(calibrar, "garantir_clone", lambda *a: eventos.append("clone"))
    monkeypatch.setattr(calibrar, "buscar", lambda git: eventos.append("buscar"))
    monkeypatch.setattr(calibrar, "remover_orfaos", lambda: eventos.append("orfaos"))
    monkeypatch.setattr(calibrar, "calibrar_lote", lambda *a, **k: eventos.append("lote") or 0)
    assert calibrar.main(["PROJ-1"]) == 0
    assert eventos == ["clone", "orfaos", "buscar", "lote"]


def test_main_com_credencial_ausente_devolve_2(tmp_path, monkeypatch, capsys):
    ambiente_valido(monkeypatch, tmp_path)
    monkeypatch.delenv("REVISOR_JIRA_TOKEN")
    assert calibrar.main(["PROJ-1"]) == 2
    assert capsys.readouterr().err == "configuração inválida: Falta no arquivo de ambiente: REVISOR_JIRA_TOKEN\n"


def test_vazamento_so_na_verificacao_vira_credencial(tmp_path):
    repo, banco = preparar_repo(tmp_path), Banco(":memory:")
    revisar = RevisarFalso(ResultadoRevisao(saida_revisao(), Metricas()))
    verificar = VerificarFalso(ResultadoVerificacao(saida_revisao(resumo="oauth-segredo-123"), Metricas(), "ok"))
    assert chamar(tmp_path, repo, revisar, verificar, banco=banco) == "credencial"
    assert "oauth-segredo-123" not in json.dumps(ler_gravado(tmp_path))
    assert banco.con.execute("SELECT saida_json FROM revisoes").fetchone()[0] is None


def test_arquivo_de_segredo_nao_chega_ao_agente_da_calibragem(tmp_path):
    repo = preparar_repo(tmp_path)
    repo.ir("feature/PROJ-50")
    repo.escrever("config/app.properties", "senha=abc\n")
    repo.commit("segredo")
    repo.master()
    repo.buscar()
    revisar = RevisarFalso(ResultadoRevisao(saida_revisao(), Metricas()))
    chamar(tmp_path, repo, revisar, arquivos_segredo=("config/*.properties",))
    assert "class B" in revisar.prompts[0] and "senha=abc" not in revisar.prompts[0]


def test_bug_na_calibragem_propaga_sem_gravar_laudo(tmp_path):
    repo, banco = preparar_repo(tmp_path), Banco(":memory:")
    with pytest.raises(RuntimeError):
        chamar(tmp_path, repo, RevisarFalso(RuntimeError("bug")), banco=banco)
    assert not (tmp_path / "calibragem").exists()
    assert banco.con.execute("SELECT COUNT(*) FROM revisoes").fetchone()[0] == 0


def metricas_gravadas(**campos):
    return {**vars(Metricas()), **campos}


def gravado_esperado(repo, resultado, **campos):
    return {"chave": "PROJ-50", "branch": "feature/PROJ-50", "commit": repo.head("feature/PROJ-50"),
            "resultado": resultado, "saida": None, "saida_revisao": None, "verificacao": None, "descartados": 0,
            "rebaixados": 0, "custo_verificacao": 0.0, "metricas": metricas_gravadas(), **campos}


def assert_mesmo_json(gravado, esperado):
    assert list(gravado.items()) == list(esperado.items())


def test_json_da_calibragem_inteiro_e_na_ordem(tmp_path):
    repo = preparar_repo(tmp_path)
    revisar = RevisarFalso(ResultadoRevisao(saida_revisao(resumo="revisão"), Metricas(custo_usd=0.5, passos=8)))
    verificada = ResultadoVerificacao(saida_revisao(resumo="final"), Metricas(custo_usd=0.25, passos=2), "ok",
                                      descartados=3, rebaixados=1)
    assert chamar(tmp_path, repo, revisar, VerificarFalso(verificada)) == "calibragem"
    assert_mesmo_json(ler_gravado(tmp_path), gravado_esperado(
        repo, "calibragem", saida=saida(resumo="final"), saida_revisao=saida(resumo="revisão"), verificacao="ok",
        descartados=3, rebaixados=1, custo_verificacao=0.25, metricas=metricas_gravadas(custo_usd=0.75, passos=10)))


@pytest.mark.parametrize("erro, resultado", [
    (TetoPassos(Metricas(custo_usd=2.0, passos=40)), "teto_passos"),
    (FalhaRevisao("quebrou", Metricas(custo_usd=2.0, passos=40)), "falha"),
])
def test_desfecho_sem_revisao_na_calibragem_grava_o_json_e_a_linha(tmp_path, erro, resultado):
    repo, banco = preparar_repo(tmp_path), Banco(":memory:")
    assert chamar(tmp_path, repo, RevisarFalso(erro), banco=banco) == resultado
    assert_mesmo_json(ler_gravado(tmp_path), gravado_esperado(
        repo, resultado, metricas=metricas_gravadas(custo_usd=2.0, passos=40)))
    linha = banco.con.execute("SELECT * FROM revisoes").fetchone()
    assert (linha["resultado"], linha["modo"], linha["branch"], linha["custo_usd"], linha["saida_json"]) == \
           (resultado, "calibragem", "feature/PROJ-50", 2.0, None)
    assert linha["data_transicao"].startswith("calibragem-20")


def test_diff_vazio_na_calibragem_nao_le_o_chamado_nem_chama_o_agente(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-50")
    repo.escrever("package-lock.json", "{}\n")
    repo.commit("lock")
    repo.master()
    repo.buscar()
    revisar = RevisarFalso(RuntimeError("não era para revisar"))
    assert chamar(tmp_path, repo, revisar) == "diff_vazio"
    assert revisar.prompts == []
    assert_mesmo_json(ler_gravado(tmp_path), gravado_esperado(repo, "diff_vazio"))


def test_json_parcial_da_calibragem_inteiro_e_na_ordem(tmp_path):
    repo = preparar_repo(tmp_path)
    revisar = RevisarFalso(ResultadoRevisao(saida_revisao(), Metricas(custo_usd=0.7)))
    with pytest.raises(ErroDocker):
        chamar(tmp_path, repo, revisar, VerificarFalso(ErroDocker("docker")))
    assert_mesmo_json(ler_gravado(tmp_path), {
        "chave": "PROJ-50", "branch": "feature/PROJ-50", "commit": repo.head("feature/PROJ-50"),
        "resultado": "parcial", "saida_revisao": saida(), "metricas": metricas_gravadas(custo_usd=0.7)})


@pytest.mark.parametrize("erro, codigo, mensagem", [
    (BranchNaoEncontrada("PROJ-1"), 0, "PROJ-1: branch não encontrada\nPROJ-2: calibragem\n"),
    (LimiteUso("cheio"), 3, "PROJ-1: limite de uso atingido, calibragem parada (cheio)\n"),
    (ErroDocker("parado"), 4, "PROJ-1: Docker falhou, calibragem parada (parado)\n"),
])
def test_lote_diz_o_que_aconteceu_com_cada_chamado(erro, codigo, mensagem, capsys):
    def falso(chave, *args, **kwargs):
        if chave == "PROJ-1":
            raise erro
        return "calibragem"

    assert calibrar_lote(["PROJ-1", "PROJ-2"], falso) == codigo
    assert capsys.readouterr().out == mensagem


def test_lote_que_ja_falhou_e_para_no_limite_devolve_3(capsys):
    def falso(chave, *args, **kwargs):
        raise ErroGit("y") if chave == "PROJ-1" else LimiteUso("cheio")

    assert calibrar_lote(["PROJ-1", "PROJ-2", "PROJ-3"], falso) == 3
    assert "PROJ-3" not in capsys.readouterr().out

import pytest

from conftest import RepoTeste, com_branch
from revisor_ia.diff import (MARCA_FORA, MARCA_FORA_DA_REVISAO, ArquivoDiff, ArquivosDoDiff, Corte, DiffDaBranch,
                             FiltroDaRevisao)
from revisor_ia.git import ErroGit
from revisor_ia.segredos import SEM_SEGREDOS, Segredos

FILTRO = FiltroDaRevisao(Segredos(("config/*.properties",)))


def arquivo(caminho, texto="x", adicionadas="1", removidas="0"):
    return ArquivoDiff(caminho, adicionadas, removidas, texto)


@pytest.mark.parametrize("fora", [
    arquivo("img/logo.png", adicionadas="-", removidas="-"),
    arquivo("config/app.properties"),
    arquivo("src/angular/package-lock.json"),
    arquivo("bun.lock"),
    arquivo("dados/cidades.txt"),
    arquivo("relatorios/vendas.jasper"),
])
def test_filtro_deixa_de_fora_binario_segredo_e_gerado(fora):
    assert FILTRO.deixa_de_fora(fora)


@pytest.mark.parametrize("dentro", [arquivo("src/A.java"), arquivo("config/app.yaml"), arquivo("src/cidades.java")])
def test_filtro_mantem_o_codigo(dentro):
    assert not FILTRO.deixa_de_fora(dentro)


def test_sem_segredos_o_filtro_mantem_o_arquivo_de_segredo():
    assert not FiltroDaRevisao(SEM_SEGREDOS).deixa_de_fora(arquivo("config/app.properties"))


def test_arquivos_separam_os_removidos_dos_revisaveis():
    arquivos = ArquivosDoDiff((arquivo("src/A.java"), arquivo("package-lock.json"), arquivo("src/B.java")))
    assert arquivos.fora_da_revisao(FILTRO) == ["package-lock.json"]
    assert arquivos.revisaveis(FILTRO) == ArquivosDoDiff((arquivo("src/A.java"), arquivo("src/B.java")))


def test_corte_guloso_pula_o_que_nao_cabe_e_segue_a_ordem():
    arquivos = ArquivosDoDiff((arquivo("a", "x" * 6), arquivo("b", "y" * 5), arquivo("c", "z" * 4)))
    assert arquivos.cortados(10) == Corte("x" * 6 + "z" * 4, ["a", "c"], ["b"])


def test_corte_com_caminho_repetido_poe_o_que_nao_cabe_no_fora():
    arquivos = ArquivosDoDiff((arquivo("a", "x" * 6), arquivo("a", "y" * 6)))
    assert arquivos.cortados(10) == Corte("x" * 6, ["a"], ["a"])


def test_corte_no_limite_exato_ainda_cabe():
    arquivos = ArquivosDoDiff((arquivo("a", "x" * 10),))
    assert arquivos.cortados(10) == Corte("x" * 10, ["a"], [])


def test_mapa_marca_o_corte_e_o_que_ficou_fora_da_revisao():
    arquivos = ArquivosDoDiff((arquivo("src/A.java", adicionadas="3", removidas="1"), arquivo("src/B.java"),
                               arquivo("bun.lock")))
    assert arquivos.mapa(["src/B.java"], FILTRO).splitlines() == [
        "src/A.java | +3 -1", f"src/B.java | +1 -0{MARCA_FORA}", f"bun.lock | +1 -0{MARCA_FORA_DA_REVISAO}"]


def test_diff_da_branch_le_cada_arquivo_com_o_seu_bloco(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-1", {"src/B.java": "class B {}\n", "src/C.java": "class C {}\n"})
    head = repo.head("feature/PROJ-1")
    arquivos = DiffDaBranch(repo.git).arquivos(f"{repo.head('master')}..{head}")
    assert [(item.caminho, item.adicionadas, item.removidas) for item in arquivos.itens] == [
        ("src/B.java", "1", "0"), ("src/C.java", "1", "0")]
    assert arquivos.itens[0].texto.startswith("diff --git a/src/B.java b/src/B.java\n")
    assert arquivos.itens[0].texto.endswith("+class B {}\n")


class GitDescasado:
    def __call__(self, *args):
        return "1\t0\tsrc/A.java\0" if "--numstat" in args else ""


def test_diff_e_numstat_descasados_viram_erro_git():
    with pytest.raises(ErroGit, match=r"^diff com 0 arquivos e numstat com 1 em a\.\.b$"):
        DiffDaBranch(GitDescasado()).arquivos("a..b")


def test_diff_sem_mudanca_nao_tem_arquivos(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.buscar()
    assert DiffDaBranch(repo.git).arquivos("origin/master..origin/master") == ArquivosDoDiff(())

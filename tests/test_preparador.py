import os

import pytest

from conftest import RepoTeste, _git, branch_revisada, com_branch, saida_revisao
from revisor_ia.diff import MARCA_FORA_DA_REVISAO
from revisor_ia.erros import BranchAmbigua, BranchNaoEncontrada
from revisor_ia.modelos import RevisaoAnterior
from revisor_ia.preparador import Preparador, Preparo, preparar
from revisor_ia.segredos import Segredos

SEGREDOS = Segredos(("config/app.properties", "deploy/*/secret.yaml", "docs/senhas.txt"))


def preparo_teste(**campos):
    base = dict(branch="feature/PROJ-1", ignoradas=[], head="h" * 40, merge_base="m" * 40, modo="completa",
                base_incremento=None, diff="", enviados=[], fora=[], removidos=[], mapa="")
    base.update(campos)
    return Preparo(**base)


@pytest.mark.parametrize("campos, vazio", [
    ({}, True), ({"enviados": ["src/A.java"]}, False), ({"fora": ["src/A.java"]}, False),
    ({"removidos": ["package-lock.json"]}, True)])
def test_preparo_vazio_e_sem_enviados_e_sem_fora(campos, vazio):
    assert preparo_teste(**campos).vazio is vazio


def test_registro_leva_branch_commit_merge_base_e_modo():
    assert preparo_teste().para_registro() == {"branch": "feature/PROJ-1", "commit": "h" * 40,
                                               "merge_base": "m" * 40, "modo": "completa"}


def test_ponte_preparar_usa_os_segredos(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-65", {"config/app.properties": "x=1\n", "src/B.java": "class B {}\n"})
    preparo = preparar(repo.git, "PROJ-65", None, segredos=SEGREDOS.padroes)
    assert (preparo.enviados, preparo.removidos) == (["src/B.java"], ["config/app.properties"])


@pytest.mark.parametrize("prefixo", ["feature", "bugfix", "hotfix"])
def test_acha_a_branch_dos_tres_prefixos(tmp_path, prefixo):
    repo = com_branch(tmp_path, f"{prefixo}/PROJ-10", {"src/B.java": "class B {}\n"})
    preparo = Preparador(repo.git).preparar("PROJ-10", None)
    assert preparo.branch == f"{prefixo}/PROJ-10"
    assert preparo.enviados == ["src/B.java"]
    assert "+class B {}" in preparo.diff
    assert preparo.modo == "completa"
    assert preparo.head == repo.head(f"{prefixo}/PROJ-10")


def test_branch_inexistente(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.buscar()
    with pytest.raises(BranchNaoEncontrada):
        Preparador(repo.git).preparar("PROJ-10", None)


def test_chave_nao_casa_com_chave_mais_longa(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-100", {"src/B.java": "class B {}\n"})
    with pytest.raises(BranchNaoEncontrada):
        Preparador(repo.git).preparar("PROJ-10", None)


def test_duas_branches_escolhe_a_de_commit_mais_recente(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("hotfix/PROJ-11")
    repo.escrever("src/H.java", "class H {}\n")
    repo.commit("h", data="2026-12-10T10:00:00")
    repo.master()
    repo.branch("feature/PROJ-11")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f", data="2026-12-01T10:00:00")
    repo.master()
    repo.mesclar("hotfix/PROJ-11")
    repo.mesclar("feature/PROJ-11")
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-11", None)
    assert preparo.branch == "hotfix/PROJ-11"
    assert preparo.ignoradas == ["feature/PROJ-11"]


def test_empate_de_data_segue_feature_bugfix_hotfix(tmp_path):
    repo = RepoTeste(tmp_path)
    for nome in ("hotfix/PROJ-12", "bugfix/PROJ-12"):
        repo.branch(nome)
        repo.escrever(f"src/{nome.split('/')[0]}.java", "x\n")
        repo.commit(nome, data="2026-12-10T10:00:00")
        repo.master()
    repo.mesclar("hotfix/PROJ-12")
    repo.mesclar("bugfix/PROJ-12")
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-12", None)
    assert preparo.branch == "bugfix/PROJ-12"
    assert preparo.ignoradas == ["hotfix/PROJ-12"]


def test_branch_ja_mesclada_no_master_nao_conta_como_candidata(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-60")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f", data="2026-12-10T10:00:00")
    repo.master()
    repo.mesclar("feature/PROJ-60")
    repo.branch("bugfix/PROJ-60-2")
    repo.escrever("src/G.java", "class G {}\n")
    repo.commit("g", data="2026-12-01T10:00:00")
    repo.master()
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-60", None)
    assert preparo.branch == "bugfix/PROJ-60-2"
    assert preparo.ignoradas == ["feature/PROJ-60"]


def test_duas_branches_nao_mescladas_levantam_branch_ambigua(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-61")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f", data="2026-12-01T10:00:00")
    repo.master()
    repo.branch("bugfix/PROJ-61-x")
    repo.escrever("src/G.java", "class G {}\n")
    repo.commit("g", data="2099-01-01T10:00:00")
    repo.master()
    repo.buscar()
    with pytest.raises(BranchAmbigua) as erro:
        Preparador(repo.git).preparar("PROJ-61", None)
    assert sorted(erro.value.branches) == ["bugfix/PROJ-61-x", "feature/PROJ-61"]


def test_todas_mescladas_usa_a_de_commit_mais_recente(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-62")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f", data="2026-12-01T10:00:00")
    repo.master()
    repo.branch("hotfix/PROJ-62")
    repo.escrever("src/H.java", "class H {}\n")
    repo.commit("h", data="2026-12-10T10:00:00")
    repo.master()
    repo.mesclar("feature/PROJ-62")
    repo.mesclar("hotfix/PROJ-62")
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-62", None)
    assert preparo.branch == "hotfix/PROJ-62"
    assert preparo.ignoradas == ["feature/PROJ-62"]
    assert preparo.vazio


def test_filtro_tira_lock_jasper_cidades_e_binario(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-13")
    repo.escrever("src/A.java", "class A { int x; }\n")
    repo.escrever("src/angular/package-lock.json", "{}\n")
    repo.escrever("src/angular/bun.lock", "lock\n")
    repo.escrever("relatorios/vendas.jasper", "compilado\n")
    repo.escrever("dados/cidades.txt", "Curitiba\n")
    repo.escrever_bytes("img/logo.png", b"\x89PNG\x00\x01\x02")
    repo.commit("vários")
    repo.master()
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-13", None)
    assert preparo.enviados == ["src/A.java"]
    assert sorted(preparo.removidos) == ["dados/cidades.txt", "img/logo.png", "relatorios/vendas.jasper",
                                         "src/angular/bun.lock", "src/angular/package-lock.json"]
    assert "package-lock" not in preparo.diff
    assert f"src/angular/package-lock.json | +1 -0{MARCA_FORA_DA_REVISAO}" in preparo.mapa


def test_arquivo_de_segredo_sai_do_diff(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-63", {
        "config/app.properties": "senha=valor-secreto\n",
        "deploy/teste/secret.yaml": "token: valor-secreto\n",
        "src/A.java": "class A { int x; }\n"})
    preparo = Preparador(repo.git, SEGREDOS).preparar("PROJ-63", None)
    assert "valor-secreto" not in preparo.diff
    assert sorted(preparo.removidos) == ["config/app.properties", "deploy/teste/secret.yaml"]
    assert preparo.enviados == ["src/A.java"]
    assert f"config/app.properties | +1 -0{MARCA_FORA_DA_REVISAO}" in preparo.mapa
    assert f"deploy/teste/secret.yaml | +1 -0{MARCA_FORA_DA_REVISAO}" in preparo.mapa


def test_diff_so_com_arquivos_fora_da_revisao_fica_vazio(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-14", {"package-lock.json": "{}\n"})
    preparo = Preparador(repo.git).preparar("PROJ-14", None)
    assert preparo.vazio
    assert preparo.removidos == ["package-lock.json"]


def test_corte_em_fronteira_de_arquivo_lista_os_de_fora(tmp_path):
    texto = "".join(f"linha {i:03d} " + "x" * 40 + "\n" for i in range(100))
    repo = com_branch(tmp_path, "feature/PROJ-15",
                      {"src/F1.java": texto, "src/F2.java": texto, "src/F3.java": texto})
    preparo = Preparador(repo.git).preparar("PROJ-15", None, limite=8000)
    assert preparo.enviados == ["src/F1.java"]
    assert preparo.fora == ["src/F2.java", "src/F3.java"]
    assert preparo.diff.count("diff --git ") == 1
    assert preparo.diff.endswith("x" * 40 + "\n")
    assert "src/F2.java | +100 -0  [fora do diff enviado: leia com Read]" in preparo.mapa
    assert "src/F1.java | +100 -0" in preparo.mapa


def test_troca_de_arquivo_por_symlink_aparece_uma_vez(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("base com B")
    repo.branch("feature/PROJ-16")
    (repo.origem / "src" / "A.java").unlink()
    os.symlink("B.java", repo.origem / "src" / "A.java")
    repo.commit("symlink")
    repo.master()
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-16", None)
    assert preparo.enviados == ["src/A.java"]
    assert preparo.mapa.count("src/A.java") == 1


def test_corte_guloso_continua_com_os_arquivos_que_cabem(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-17",
                      {"a/Grande.java": "x" * 9000 + "\n", "b/P.java": "class P {}\n"})
    preparo = Preparador(repo.git).preparar("PROJ-17", None, limite=5000)
    assert preparo.enviados == ["b/P.java"]
    assert preparo.fora == ["a/Grande.java"]


def test_mapa_mostra_arquivo_fora_da_revisao_com_marca_propria(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-18", {"src/B.java": "class B {}\n", "package-lock.json": "{}\n"})
    preparo = Preparador(repo.git).preparar("PROJ-18", None)
    assert f"package-lock.json | +1 -0{MARCA_FORA_DA_REVISAO}" in preparo.mapa
    assert "src/B.java | +1 -0" in preparo.mapa.splitlines()


def test_tag_com_nome_de_branch_remota_nao_atrapalha(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-19", {"src/B.java": "class B {}\n"})
    _git(repo.origem, "tag", "origin/feature/PROJ-19", "master")
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-19", None)
    assert preparo.branch == "feature/PROJ-19"
    assert preparo.head == repo.git("rev-parse", "refs/remotes/origin/feature/PROJ-19").strip()
    assert preparo.enviados == ["src/B.java"]


@pytest.mark.parametrize("chave", ["", "PROJ"])
def test_chave_invalida_nao_acha_branch(tmp_path, chave):
    repo = com_branch(tmp_path, "feature/PROJ-20", {"src/B.java": "class B {}\n"})
    with pytest.raises(BranchNaoEncontrada):
        Preparador(repo.git).preparar(chave, None)


def anterior_de(preparo):
    return RevisaoAnterior(1, "ok", preparo.branch, preparo.head, preparo.merge_base, saida_revisao())


def test_incremental_quando_a_revisao_anterior_e_ancestral(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.escrever("src/C.java", "class C {}\n")
    repo.commit("c")
    repo.buscar()
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert (segunda.modo, segunda.base_incremento) == ("incremental", primeira.head)
    assert segunda.enviados == ["src/C.java"]
    assert "src/B.java" in segunda.mapa and "src/C.java" in segunda.mapa


def test_rebase_ou_push_forcado_volta_a_completa(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.escrever("src/B.java", "class B2 {}\n")
    repo.corrigir_ultimo_commit()
    repo.buscar()
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert segunda.modo == "completa"
    assert segunda.enviados == ["src/B.java"]


def test_master_mesclado_na_branch_volta_a_completa(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.ir("feature/PROJ-20")
    repo.mesclar("master")
    repo.buscar()
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert segunda.modo == "completa"
    assert "src/M.java" not in segunda.enviados


def test_sem_mudanca_desde_a_anterior_fica_vazio_e_incremental(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert segunda.modo == "incremental" and segunda.vazio


def test_anterior_sem_commit_volta_a_completa(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    anterior = RevisaoAnterior(1, "ok", primeira.branch, "", primeira.merge_base, saida_revisao())
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior)
    assert (segunda.modo, segunda.base_incremento) == ("completa", None)


def test_base_de_branch_ja_mesclada_no_master(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-40")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.mesclar("feature/PROJ-40")
    repo.buscar()
    preparador = Preparador(repo.git)
    base = preparador.base_mesclada(repo.head("feature/PROJ-40"))
    preparo = preparador.preparar("PROJ-40", None, base_forcada=base)
    assert preparo.enviados == ["src/B.java"]


def test_base_de_branch_nao_mesclada_e_none(tmp_path):
    repo, _ = branch_revisada(tmp_path)
    assert Preparador(repo.git).base_mesclada(repo.head("feature/PROJ-20")) is None


def test_base_de_branch_mesclada_na_sprint_e_a_sprint_no_master(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.buscar()
    ponto_de_saida = repo.head("master")
    repo.branch("feature/PROJ-30")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f")
    repo.branch("release/sprint1")
    repo.mesclar("feature/PROJ-30")
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.mesclar("release/sprint1")
    repo.buscar()
    preparador = Preparador(repo.git)
    base = preparador.base_mesclada(repo.head("feature/PROJ-30"))
    assert base == ponto_de_saida
    preparo = preparador.preparar("PROJ-30", None, base_forcada=base)
    assert preparo.enviados == ["src/F.java"]


def test_base_com_dois_merges_diretos_no_master_usa_o_mais_antigo(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.buscar()
    ponto_de_saida = repo.head("master")
    repo.branch("feature/PROJ-31")
    repo.escrever("src/F1.java", "class F1 {}\n")
    repo.commit("f1")
    repo.branch("feature/PROJ-32")
    repo.escrever("src/F2.java", "class F2 {}\n")
    repo.commit("f2")
    repo.master()
    repo.mesclar("feature/PROJ-31")
    repo.mesclar("feature/PROJ-32")
    repo.buscar()
    preparador = Preparador(repo.git)
    base = preparador.base_mesclada(repo.head("feature/PROJ-31"))
    assert base == ponto_de_saida
    preparo = preparador.preparar("PROJ-31", None, base_forcada=base)
    assert preparo.enviados == ["src/F1.java"]


def test_base_com_master_mesclado_na_branch_antes_de_entrar_no_master(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-33")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.buscar()
    absorvido = repo.head("master")
    repo.ir("feature/PROJ-33")
    repo.mesclar("master")
    repo.master()
    repo.mesclar("feature/PROJ-33")
    repo.buscar()
    preparador = Preparador(repo.git)
    base = preparador.base_mesclada(repo.head("feature/PROJ-33"))
    assert base == absorvido
    preparo = preparador.preparar("PROJ-33", None, base_forcada=base)
    assert preparo.enviados == ["src/B.java"]


def test_base_de_fast_forward_e_none(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-34")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.master()
    _git(repo.origem, "merge", "--ff-only", "feature/PROJ-34")
    repo.buscar()
    assert Preparador(repo.git).base_mesclada(repo.head("feature/PROJ-34")) is None


def test_incremental_com_master_avancado_sem_merge_na_branch(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.ir("feature/PROJ-20")
    repo.escrever("src/C.java", "class C {}\n")
    repo.commit("c")
    repo.buscar()
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert segunda.modo == "incremental"
    assert segunda.enviados == ["src/C.java"]

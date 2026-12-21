import os
import subprocess

import pytest

from conftest import RepoTeste, _git, saida_revisao
from revisor_ia import preparador
from revisor_ia.erros import BranchAmbigua, BranchNaoEncontrada
from revisor_ia.modelos import RevisaoAnterior

SEGREDOS = ("config/app.properties", "deploy/*/secret.yaml", "docs/senhas.txt")


def test_git_que_passa_do_timeout_vira_erro_git(tmp_path, monkeypatch):
    def estourar(*args, **kwargs):
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(subprocess, "run", estourar)
    git = preparador.Git(str(tmp_path))
    with pytest.raises(preparador.ErroGit, match="passou de"):
        git("fetch", "--prune", "origin")
    with pytest.raises(preparador.ErroGit):
        git.codigo("merge-base", "a", "b")


def com_branch(tmp_path, nome, arquivos, data=None):
    repo = RepoTeste(tmp_path)
    repo.branch(nome)
    for caminho, texto in arquivos.items():
        repo.escrever(caminho, texto)
    repo.commit(nome, data=data)
    repo.master()
    repo.buscar()
    return repo


@pytest.mark.parametrize("prefixo", ["feature", "bugfix", "hotfix"])
def test_acha_a_branch_dos_tres_prefixos(tmp_path, prefixo):
    repo = com_branch(tmp_path, f"{prefixo}/PROJ-10", {"src/B.java": "class B {}\n"})
    preparo = preparador.preparar(repo.git, "PROJ-10", None)
    assert preparo.branch == f"{prefixo}/PROJ-10"
    assert preparo.enviados == ["src/B.java"]
    assert "+class B {}" in preparo.diff
    assert preparo.modo == "completa"
    assert preparo.head == repo.head(f"{prefixo}/PROJ-10")


def test_branch_inexistente(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.buscar()
    with pytest.raises(BranchNaoEncontrada):
        preparador.preparar(repo.git, "PROJ-10", None)


def test_chave_nao_casa_com_chave_mais_longa(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-100", {"src/B.java": "class B {}\n"})
    with pytest.raises(BranchNaoEncontrada):
        preparador.preparar(repo.git, "PROJ-10", None)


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
    preparo = preparador.preparar(repo.git, "PROJ-11", None)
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
    preparo = preparador.preparar(repo.git, "PROJ-12", None)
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
    preparo = preparador.preparar(repo.git, "PROJ-60", None)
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
        preparador.preparar(repo.git, "PROJ-61", None)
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
    preparo = preparador.preparar(repo.git, "PROJ-62", None)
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
    preparo = preparador.preparar(repo.git, "PROJ-13", None)
    assert preparo.enviados == ["src/A.java"]
    assert sorted(preparo.removidos) == ["dados/cidades.txt", "img/logo.png", "relatorios/vendas.jasper",
                                         "src/angular/bun.lock", "src/angular/package-lock.json"]
    assert "package-lock" not in preparo.diff
    assert f"src/angular/package-lock.json | +1 -0{preparador.MARCA_FORA_DA_REVISAO}" in preparo.mapa


def test_arquivo_de_segredo_sai_do_diff(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-63", {
        "config/app.properties": "senha=valor-secreto\n",
        "deploy/teste/secret.yaml": "token: valor-secreto\n",
        "src/A.java": "class A { int x; }\n"})
    preparo = preparador.preparar(repo.git, "PROJ-63", None, segredos=SEGREDOS)
    assert "valor-secreto" not in preparo.diff
    assert sorted(preparo.removidos) == ["config/app.properties", "deploy/teste/secret.yaml"]
    assert preparo.enviados == ["src/A.java"]
    assert f"config/app.properties | +1 -0{preparador.MARCA_FORA_DA_REVISAO}" in preparo.mapa
    assert f"deploy/teste/secret.yaml | +1 -0{preparador.MARCA_FORA_DA_REVISAO}" in preparo.mapa


def test_worktree_nao_tem_arquivo_de_segredo(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-64", {
        "config/app.properties": "x=1\n",
        "docs/senhas.txt": "senha\n",
        "deploy/teste/secret.yaml": "token: x\n"})
    preparo = preparador.preparar(repo.git, "PROJ-64", None, segredos=SEGREDOS)
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, preparo.head, str(caminho), SEGREDOS):
        for segredo in ("config/app.properties", "docs/senhas.txt", "deploy/teste/secret.yaml"):
            assert not (caminho / segredo).exists(), segredo
        assert (caminho / "src/A.java").exists()


@pytest.mark.parametrize("caminho", ["deploy/prod/secret.yaml", "config/app.properties", "docs/senhas.txt"])
def test_eh_segredo(caminho):
    assert preparador.eh_segredo(caminho, SEGREDOS)


@pytest.mark.parametrize("caminho", ["src/A.java", "config/outro.properties"])
def test_nao_eh_segredo(caminho):
    assert not preparador.eh_segredo(caminho, SEGREDOS)


def test_sem_padroes_nada_eh_segredo():
    assert not preparador.eh_segredo("config/app.properties", ())


def test_diff_so_com_arquivos_fora_da_revisao_fica_vazio(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-14", {"package-lock.json": "{}\n"})
    preparo = preparador.preparar(repo.git, "PROJ-14", None)
    assert preparo.vazio
    assert preparo.removidos == ["package-lock.json"]


def test_corte_em_fronteira_de_arquivo_lista_os_de_fora(tmp_path):
    texto = "".join(f"linha {i:03d} " + "x" * 40 + "\n" for i in range(100))
    repo = com_branch(tmp_path, "feature/PROJ-15",
                      {"src/F1.java": texto, "src/F2.java": texto, "src/F3.java": texto})
    preparo = preparador.preparar(repo.git, "PROJ-15", None, limite=8000)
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
    preparo = preparador.preparar(repo.git, "PROJ-16", None)
    assert preparo.enviados == ["src/A.java"]
    assert preparo.mapa.count("src/A.java") == 1


def test_corte_guloso_continua_com_os_arquivos_que_cabem(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-17",
                      {"a/Grande.java": "x" * 9000 + "\n", "b/P.java": "class P {}\n"})
    preparo = preparador.preparar(repo.git, "PROJ-17", None, limite=5000)
    assert preparo.enviados == ["b/P.java"]
    assert preparo.fora == ["a/Grande.java"]


def test_mapa_mostra_arquivo_fora_da_revisao_com_marca_propria(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-18", {"src/B.java": "class B {}\n", "package-lock.json": "{}\n"})
    preparo = preparador.preparar(repo.git, "PROJ-18", None)
    assert f"package-lock.json | +1 -0{preparador.MARCA_FORA_DA_REVISAO}" in preparo.mapa
    assert "src/B.java | +1 -0" in preparo.mapa.splitlines()


def test_tag_com_nome_de_branch_remota_nao_atrapalha(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-19", {"src/B.java": "class B {}\n"})
    _git(repo.origem, "tag", "origin/feature/PROJ-19", "master")
    repo.buscar()
    preparo = preparador.preparar(repo.git, "PROJ-19", None)
    assert preparo.branch == "feature/PROJ-19"
    assert preparo.head == repo.git("rev-parse", "refs/remotes/origin/feature/PROJ-19").strip()
    assert preparo.enviados == ["src/B.java"]


@pytest.mark.parametrize("chave", ["", "PROJ"])
def test_chave_invalida_nao_acha_branch(tmp_path, chave):
    repo = com_branch(tmp_path, "feature/PROJ-20", {"src/B.java": "class B {}\n"})
    with pytest.raises(BranchNaoEncontrada):
        preparador.preparar(repo.git, chave, None)


def anterior_de(preparo):
    return RevisaoAnterior(1, "ok", preparo.branch, preparo.head, preparo.merge_base, saida_revisao())


def branch_revisada(tmp_path, chave="PROJ-20"):
    repo = RepoTeste(tmp_path)
    repo.branch(f"feature/{chave}")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.buscar()
    return repo, preparador.preparar(repo.git, chave, None)


def test_incremental_quando_a_revisao_anterior_e_ancestral(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.escrever("src/C.java", "class C {}\n")
    repo.commit("c")
    repo.buscar()
    segunda = preparador.preparar(repo.git, "PROJ-20", anterior_de(primeira))
    assert (segunda.modo, segunda.base_incremento) == ("incremental", primeira.head)
    assert segunda.enviados == ["src/C.java"]
    assert "src/B.java" in segunda.mapa and "src/C.java" in segunda.mapa


def test_rebase_ou_push_forcado_volta_a_completa(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.escrever("src/B.java", "class B2 {}\n")
    repo.corrigir_ultimo_commit()
    repo.buscar()
    segunda = preparador.preparar(repo.git, "PROJ-20", anterior_de(primeira))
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
    segunda = preparador.preparar(repo.git, "PROJ-20", anterior_de(primeira))
    assert segunda.modo == "completa"
    assert "src/M.java" not in segunda.enviados


def test_sem_mudanca_desde_a_anterior_fica_vazio_e_incremental(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    segunda = preparador.preparar(repo.git, "PROJ-20", anterior_de(primeira))
    assert segunda.modo == "incremental" and segunda.vazio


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
    base = preparador.base_de_branch_mesclada(repo.git, repo.head("feature/PROJ-40"))
    preparo = preparador.preparar(repo.git, "PROJ-40", None, base_forcada=base)
    assert preparo.enviados == ["src/B.java"]


def test_base_de_branch_nao_mesclada_e_none(tmp_path):
    repo, _ = branch_revisada(tmp_path)
    assert preparador.base_de_branch_mesclada(repo.git, repo.head("feature/PROJ-20")) is None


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
    base = preparador.base_de_branch_mesclada(repo.git, repo.head("feature/PROJ-30"))
    assert base == ponto_de_saida
    preparo = preparador.preparar(repo.git, "PROJ-30", None, base_forcada=base)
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
    base = preparador.base_de_branch_mesclada(repo.git, repo.head("feature/PROJ-31"))
    assert base == ponto_de_saida
    preparo = preparador.preparar(repo.git, "PROJ-31", None, base_forcada=base)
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
    base = preparador.base_de_branch_mesclada(repo.git, repo.head("feature/PROJ-33"))
    assert base == absorvido
    preparo = preparador.preparar(repo.git, "PROJ-33", None, base_forcada=base)
    assert preparo.enviados == ["src/B.java"]


def test_base_de_fast_forward_e_none(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-34")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.master()
    _git(repo.origem, "merge", "--ff-only", "feature/PROJ-34")
    repo.buscar()
    assert preparador.base_de_branch_mesclada(repo.git, repo.head("feature/PROJ-34")) is None


def test_incremental_com_master_avancado_sem_merge_na_branch(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.ir("feature/PROJ-20")
    repo.escrever("src/C.java", "class C {}\n")
    repo.commit("c")
    repo.buscar()
    segunda = preparador.preparar(repo.git, "PROJ-20", anterior_de(primeira))
    assert segunda.modo == "incremental"
    assert segunda.enviados == ["src/C.java"]


def test_worktree_usa_a_config_do_master_e_some_no_fim(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-30")
    repo.escrever("CLAUDE.md", "regras da branch\n")
    repo.escrever(".claude/settings.json", '{"hooks": "da branch"}\n')
    repo.escrever(".claude/rules/nova.md", "regra da branch\n")
    repo.escrever(".mcp.json", "{}\n")
    repo.escrever("CLAUDE.local.md", "local\n")
    repo.escrever("src/modulo/CLAUDE.md", "aninhado\n")
    repo.escrever("src/modulo/.claude/settings.json", "{}\n")
    repo.commit("config")
    repo.buscar()
    preparo = preparador.preparar(repo.git, "PROJ-30", None)
    assert {".claude/settings.json", ".claude/rules/nova.md", ".mcp.json", "CLAUDE.md"} <= set(preparo.enviados)
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, preparo.head, str(caminho)):
        assert (caminho / "CLAUDE.md").read_text(encoding="utf-8") == "regras do master\n"
        assert (caminho / ".claude/settings.json").read_text(encoding="utf-8") == "{}\n"
        for sobra in (".claude/rules/nova.md", ".mcp.json", "CLAUDE.local.md", "src/modulo/CLAUDE.md",
                      "src/modulo/.claude"):
            assert not (caminho / sobra).exists(), sobra
        assert (caminho / "src/A.java").exists()
    assert not caminho.exists()


def test_worktree_some_mesmo_com_erro(tmp_path):
    repo, preparo = branch_revisada(tmp_path)
    caminho = tmp_path / "wt"
    with pytest.raises(RuntimeError):
        with preparador.worktree(repo.git, preparo.head, str(caminho)):
            raise RuntimeError("falhou no meio")
    assert not caminho.exists()
    assert str(caminho) not in repo.git("worktree", "list")


def test_worktree_remove_sobra_de_execucao_interrompida(tmp_path):
    repo, preparo = branch_revisada(tmp_path)
    caminho = tmp_path / "wt"
    caminho.mkdir()
    (caminho / "lixo").write_text("x", encoding="utf-8")
    with preparador.worktree(repo.git, preparo.head, str(caminho)):
        assert not (caminho / "lixo").exists()
        assert (caminho / "src/B.java").exists()


def test_worktree_remove_config_aninhada_de_todos_os_tipos(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-31")
    repo.escrever("AGENTS.md", "raiz\n")
    repo.escrever("src/modulo/AGENTS.md", "aninhado\n")
    repo.escrever("src/modulo/CLAUDE.local.md", "local aninhado\n")
    repo.escrever("src/modulo/.mcp.json", "{}\n")
    repo.commit("config")
    repo.buscar()
    preparo = preparador.preparar(repo.git, "PROJ-31", None)
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, preparo.head, str(caminho)):
        for sobra in ("AGENTS.md", "src/modulo/AGENTS.md", "src/modulo/CLAUDE.local.md", "src/modulo/.mcp.json"):
            assert not (caminho / sobra).exists(), sobra
        assert (caminho / "CLAUDE.md").exists()


def test_worktree_com_claude_symlink_na_raiz_e_aninhado(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-32")
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "dado.txt").write_text("intacto\n", encoding="utf-8")
    repo.escrever("src/mal/alvo.txt", "alvo\n")
    os.remove(repo.origem / ".claude/settings.json")
    os.rmdir(repo.origem / ".claude")
    os.symlink("src/mal", repo.origem / ".claude")
    repo.escrever("src/x/B.java", "class B {}\n")
    os.symlink(str(fora), repo.origem / "src/x/.claude")
    repo.commit("symlinks")
    repo.buscar()
    preparo = preparador.preparar(repo.git, "PROJ-32", None)
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, preparo.head, str(caminho)):
        assert not (caminho / ".claude").is_symlink()
        assert (caminho / ".claude/settings.json").read_text(encoding="utf-8") == "{}\n"
        assert not os.path.lexists(caminho / "src/x/.claude")
        assert (caminho / "src/x/B.java").exists()
        assert (caminho / "src/mal/alvo.txt").read_text(encoding="utf-8") == "alvo\n"
    assert (fora / "dado.txt").read_text(encoding="utf-8") == "intacto\n"
    assert not (fora / "settings.json").exists()


def test_worktree_ignora_gitattributes_da_branch_na_config_do_master(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-33")
    repo.escrever(".gitattributes",
                  "CLAUDE.md working-tree-encoding=UTF-16\n.claude/** working-tree-encoding=UTF-16\n")
    _git(repo.origem, "add", ".gitattributes")
    _git(repo.origem, "commit", "-m", "attributes")
    repo.buscar()
    preparo = preparador.preparar(repo.git, "PROJ-33", None)
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, preparo.head, str(caminho)):
        assert (caminho / "CLAUDE.md").read_bytes() == b"regras do master\n"
        assert (caminho / ".claude/settings.json").read_bytes() == b"{}\n"


def test_garantir_clone_desliga_symlinks_e_a_branch_vira_arquivo_de_texto(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-34")
    os.symlink("/etc/hostname", repo.origem / "src/a.txt")
    repo.commit("symlink")
    clone = tmp_path / "novo"
    preparador.garantir_clone(str(clone), str(repo.origem), {})
    git = preparador.Git(str(clone))
    caminho = tmp_path / "wt"
    with preparador.worktree(git, git("rev-parse", "origin/feature/PROJ-34").strip(), str(caminho)):
        assert not os.path.islink(caminho / "src/a.txt")
        assert (caminho / "src/a.txt").read_text(encoding="utf-8").strip() == "/etc/hostname"


def test_garantir_clone_em_clone_existente_desliga_symlinks_de_novo(tmp_path):
    repo = RepoTeste(tmp_path)
    assert repo.git.codigo("config", "--get", "core.symlinks") == 1
    preparador.garantir_clone(str(repo.clone), str(repo.origem), {})
    preparador.garantir_clone(str(repo.clone), str(repo.origem), {})
    assert repo.git("config", "--get", "core.symlinks").strip() == "false"


@pytest.mark.parametrize("criar", ["arquivo", "symlink_quebrado"])
def test_worktree_com_claude_que_nao_e_diretorio_recebe_a_config_do_master(tmp_path, criar):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-35")
    os.remove(repo.origem / ".claude/settings.json")
    os.rmdir(repo.origem / ".claude")
    if criar == "arquivo":
        repo.escrever(".claude", "sou arquivo\n")
    else:
        os.symlink("nao/existe", repo.origem / ".claude")
    repo.commit("claude estranho")
    repo.buscar()
    preparo = preparador.preparar(repo.git, "PROJ-35", None)
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, preparo.head, str(caminho)):
        assert (caminho / ".claude").is_dir() and not (caminho / ".claude").is_symlink()
        assert (caminho / ".claude/settings.json").read_text(encoding="utf-8") == "{}\n"


def test_git_que_falha_vira_erro_git_com_o_comando_e_o_stderr(tmp_path):
    git = preparador.Git(str(tmp_path))
    with pytest.raises(preparador.ErroGit, match=r"^git rev-parse --verify falhou: fatal: "):
        git("rev-parse", "--verify", "nada")
    with pytest.raises(preparador.ErroGit, match=r"^git cat-file blob falhou: fatal: "):
        git.bytes("cat-file", "blob", "nada")
    assert git.codigo("rev-parse", "--verify", "nada") != 0


def test_git_le_texto_com_quebra_de_linha_universal_e_bytes_sem_mexer(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever_bytes("crlf.txt", b"um\r\ndois\r\n")
    repo.commit("crlf")
    repo.buscar()
    assert repo.git("show", "origin/master:crlf.txt") == "um\ndois\n"
    assert repo.git.bytes("show", "origin/master:crlf.txt") == b"um\r\ndois\r\n"


def test_ambiente_git_leva_o_token_no_cabecalho():
    assert preparador.ambiente_git("t0k3n") == {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
                                                "GIT_CONFIG_VALUE_0": "Authorization: Bearer t0k3n"}


class GitDescasado:
    def __call__(self, *args):
        return "1\t0\tsrc/A.java\0" if "--numstat" in args else ""


def test_diff_e_numstat_descasados_viram_erro_git():
    with pytest.raises(preparador.ErroGit, match=r"^diff com 0 arquivos e numstat com 1 em a\.\.b$"):
        preparador.arquivos_do_diff(GitDescasado(), "a..b")


def test_corte_no_limite_exato_ainda_cabe():
    arquivo = preparador.ArquivoDiff("a", "1", "0", "x" * 10)
    assert preparador.cortar([arquivo], 10) == ("x" * 10, ["a"], [])


def preparo_teste(**campos):
    base = dict(branch="feature/PROJ-1", ignoradas=[], head="h" * 40, merge_base="m" * 40, modo="completa",
                base_incremento=None, diff="", enviados=[], fora=[], removidos=[], mapa="")
    base.update(campos)
    return preparador.Preparo(**base)


@pytest.mark.parametrize("campos, vazio", [
    ({}, True), ({"enviados": ["src/A.java"]}, False), ({"fora": ["src/A.java"]}, False),
    ({"removidos": ["package-lock.json"]}, True)])
def test_preparo_vazio_e_sem_enviados_e_sem_fora(campos, vazio):
    assert preparo_teste(**campos).vazio is vazio


def test_registro_leva_branch_commit_merge_base_e_modo():
    assert preparo_teste().campos_do_registro() == {"branch": "feature/PROJ-1", "commit": "h" * 40,
                                                    "merge_base": "m" * 40, "modo": "completa"}


def test_ponte_preparar_usa_os_segredos(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-65", {"config/app.properties": "x=1\n", "src/B.java": "class B {}\n"})
    preparo = preparador.preparar(repo.git, "PROJ-65", None, segredos=SEGREDOS)
    assert (preparo.enviados, preparo.removidos) == (["src/B.java"], ["config/app.properties"])


def test_anterior_sem_commit_volta_a_completa(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    anterior = RevisaoAnterior(1, "ok", primeira.branch, "", primeira.merge_base, saida_revisao())
    segunda = preparador.preparar(repo.git, "PROJ-20", anterior)
    assert (segunda.modo, segunda.base_incremento) == ("completa", None)


def test_worktree_copia_a_config_executavel_do_master_com_permissao_de_execucao(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever(".claude/gancho.sh", "#!/bin/sh\n")
    os.chmod(repo.origem / ".claude/gancho.sh", 0o755)
    repo.commit("gancho")
    repo.buscar()
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, repo.head("master"), str(caminho)):
        assert os.stat(caminho / ".claude/gancho.sh").st_mode & 0o777 == 0o755
        assert os.stat(caminho / ".claude/settings.json").st_mode & 0o111 == 0


def test_worktree_nao_copia_symlink_da_config_do_master(tmp_path):
    repo = RepoTeste(tmp_path)
    os.symlink("settings.json", repo.origem / ".claude/atalho.json")
    repo.commit("atalho")
    repo.buscar()
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, repo.head("master"), str(caminho)):
        assert not os.path.lexists(caminho / ".claude/atalho.json")
        assert (caminho / ".claude/settings.json").exists()

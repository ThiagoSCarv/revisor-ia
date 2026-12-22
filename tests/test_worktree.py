import os

import pytest

from conftest import RepoTeste, _git, branch_revisada, com_branch
from revisor_ia.preparador import Preparador
from revisor_ia.segredos import Segredos
from revisor_ia.worktree import Worktree

SEGREDOS = Segredos(("config/app.properties", "deploy/*/secret.yaml", "docs/senhas.txt"))


def test_worktree_nao_tem_arquivo_de_segredo(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-64", {
        "config/app.properties": "x=1\n",
        "docs/senhas.txt": "senha\n",
        "deploy/teste/secret.yaml": "token: x\n"})
    preparo = Preparador(repo.git, SEGREDOS).preparar("PROJ-64", None)
    caminho = tmp_path / "wt"
    with Worktree(repo.git, SEGREDOS).aberta(preparo.head, str(caminho)):
        for segredo in ("config/app.properties", "docs/senhas.txt", "deploy/teste/secret.yaml"):
            assert not (caminho / segredo).exists(), segredo
        assert (caminho / "src/A.java").exists()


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
    preparo = Preparador(repo.git).preparar("PROJ-30", None)
    assert {".claude/settings.json", ".claude/rules/nova.md", ".mcp.json", "CLAUDE.md"} <= set(preparo.enviados)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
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
        with Worktree(repo.git).aberta(preparo.head, str(caminho)):
            raise RuntimeError("falhou no meio")
    assert not caminho.exists()
    assert str(caminho) not in repo.git("worktree", "list")


def test_worktree_remove_sobra_de_execucao_interrompida(tmp_path):
    repo, preparo = branch_revisada(tmp_path)
    caminho = tmp_path / "wt"
    caminho.mkdir()
    (caminho / "lixo").write_text("x", encoding="utf-8")
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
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
    preparo = Preparador(repo.git).preparar("PROJ-31", None)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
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
    preparo = Preparador(repo.git).preparar("PROJ-32", None)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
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
    preparo = Preparador(repo.git).preparar("PROJ-33", None)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
        assert (caminho / "CLAUDE.md").read_bytes() == b"regras do master\n"
        assert (caminho / ".claude/settings.json").read_bytes() == b"{}\n"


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
    preparo = Preparador(repo.git).preparar("PROJ-35", None)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
        assert (caminho / ".claude").is_dir() and not (caminho / ".claude").is_symlink()
        assert (caminho / ".claude/settings.json").read_text(encoding="utf-8") == "{}\n"


def test_worktree_copia_a_config_executavel_do_master_com_permissao_de_execucao(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever(".claude/gancho.sh", "#!/bin/sh\n")
    os.chmod(repo.origem / ".claude/gancho.sh", 0o755)
    repo.commit("gancho")
    repo.buscar()
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(repo.head("master"), str(caminho)):
        assert os.stat(caminho / ".claude/gancho.sh").st_mode & 0o777 == 0o755
        assert os.stat(caminho / ".claude/settings.json").st_mode & 0o111 == 0


def test_worktree_nao_copia_symlink_da_config_do_master(tmp_path):
    repo = RepoTeste(tmp_path)
    os.symlink("settings.json", repo.origem / ".claude/atalho.json")
    repo.commit("atalho")
    repo.buscar()
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(repo.head("master"), str(caminho)):
        assert not os.path.lexists(caminho / ".claude/atalho.json")
        assert (caminho / ".claude/settings.json").exists()

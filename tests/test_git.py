import os
import subprocess

import pytest

from conftest import RepoTeste
from revisor_ia.git import ErroGit, Git, ambiente_git, buscar, garantir_clone
from revisor_ia.worktree import Worktree


def test_git_que_passa_do_timeout_vira_erro_git(tmp_path, monkeypatch):
    def estourar(*args, **kwargs):
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(subprocess, "run", estourar)
    git = Git(str(tmp_path))
    with pytest.raises(ErroGit, match="passou de"):
        git("fetch", "--prune", "origin")
    with pytest.raises(ErroGit):
        git.codigo("merge-base", "a", "b")


def test_git_que_falha_vira_erro_git_com_o_comando_e_o_stderr(tmp_path):
    git = Git(str(tmp_path))
    with pytest.raises(ErroGit, match=r"^git rev-parse --verify falhou: fatal: "):
        git("rev-parse", "--verify", "nada")
    with pytest.raises(ErroGit, match=r"^git cat-file blob falhou: fatal: "):
        git.bytes("cat-file", "blob", "nada")
    assert git.codigo("rev-parse", "--verify", "nada") != 0


def test_git_le_texto_com_quebra_de_linha_universal_e_bytes_sem_mexer(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever_bytes("crlf.txt", b"um\r\ndois\r\n")
    repo.commit("crlf")
    repo.buscar()
    assert repo.git("show", "origin/master:crlf.txt") == "um\ndois\n"
    assert repo.git.bytes("show", "origin/master:crlf.txt") == b"um\r\ndois\r\n"


def test_linha_devolve_a_saida_sem_a_quebra_de_linha(tmp_path):
    repo = RepoTeste(tmp_path)
    assert repo.git.linha("rev-parse", "origin/master") == repo.head("master")


def test_eh_ancestral_diz_se_o_commit_esta_no_historico_do_outro(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-1")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("avança")
    repo.master()
    repo.buscar()
    assert repo.git.eh_ancestral(repo.head("master"), "origin/feature/PROJ-1") is True
    assert repo.git.eh_ancestral(repo.head("feature/PROJ-1"), "origin/master") is False


def test_ambiente_git_leva_o_token_no_cabecalho():
    assert ambiente_git("t0k3n") == {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
                                     "GIT_CONFIG_VALUE_0": "Authorization: Basic eC10b2tlbi1hdXRoOnQwazNu"}


def test_garantir_clone_desliga_symlinks_e_a_branch_vira_arquivo_de_texto(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-34")
    os.symlink("/etc/hostname", repo.origem / "src/a.txt")
    repo.commit("symlink")
    clone = tmp_path / "novo"
    garantir_clone(str(clone), str(repo.origem), {})
    git = Git(str(clone))
    caminho = tmp_path / "wt"
    with Worktree(git).aberta(git("rev-parse", "origin/feature/PROJ-34").strip(), str(caminho)):
        assert not os.path.islink(caminho / "src/a.txt")
        assert (caminho / "src/a.txt").read_text(encoding="utf-8").strip() == "/etc/hostname"


def test_garantir_clone_aponta_o_clone_existente_para_a_url_recebida(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.git("remote", "set-url", "origin", str(tmp_path / "nao-existe-mais"))
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("novo")
    garantir_clone(str(repo.clone), str(repo.origem), {})
    assert repo.git.linha("remote", "get-url", "origin") == str(repo.origem)
    buscar(repo.git)
    assert repo.git("show", "origin/master:src/B.java") == "class B {}\n"


def test_garantir_clone_em_clone_existente_desliga_symlinks_de_novo(tmp_path):
    repo = RepoTeste(tmp_path)
    assert repo.git.codigo("config", "--get", "core.symlinks") == 1
    garantir_clone(str(repo.clone), str(repo.origem), {})
    garantir_clone(str(repo.clone), str(repo.origem), {})
    assert repo.git("config", "--get", "core.symlinks").strip() == "false"

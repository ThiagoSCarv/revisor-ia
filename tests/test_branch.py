import pytest

from conftest import RepoTeste, com_branch
from revisor_ia.branch import BranchEscolhida, EscolhaDeBranch
from revisor_ia.erros import BranchNaoEncontrada


def test_escolha_devolve_a_branch_sem_o_remoto_e_o_head(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-10", {"src/B.java": "class B {}\n"})
    assert EscolhaDeBranch(repo.git).escolher("PROJ-10") == BranchEscolhida(
        "feature/PROJ-10", [], repo.head("feature/PROJ-10"))


def test_escolha_lista_as_ignoradas_sem_o_remoto(tmp_path):
    repo = RepoTeste(tmp_path)
    for nome, data in (("hotfix/PROJ-11", "2026-12-10T10:00:00"), ("feature/PROJ-11", "2026-12-01T10:00:00")):
        repo.branch(nome)
        repo.escrever(f"src/{nome.split('/')[0]}.java", "x\n")
        repo.commit(nome, data=data)
        repo.master()
        repo.mesclar(nome)
    repo.buscar()
    escolhida = EscolhaDeBranch(repo.git).escolher("PROJ-11")
    assert (escolhida.branch, escolhida.ignoradas) == ("hotfix/PROJ-11", ["feature/PROJ-11"])


def test_branch_de_outro_prefixo_nao_conta(tmp_path):
    repo = com_branch(tmp_path, "release/PROJ-12", {"src/B.java": "class B {}\n"})
    with pytest.raises(BranchNaoEncontrada, match="^PROJ-12$"):
        EscolhaDeBranch(repo.git).escolher("PROJ-12")

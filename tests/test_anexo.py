from conftest import achado

from revisor_ia.anexo import AnexoMarkdown
from revisor_ia.contexto import Contexto
from revisor_ia.dominio import Achados


class CanalFalso:
    def __init__(self):
        self.anexos = []

    def anexar(self, nome, conteudo):
        self.anexos.append((nome, conteudo))


def anexo(*achados):
    return AnexoMarkdown(Contexto("PROJ-1", False, branch="feature/PROJ-1"), Achados.de_lista(list(achados)))


def test_sem_achado_nao_anexa():
    canal = CanalFalso()
    anexo().anexar_em(canal)
    assert canal.anexos == []


def test_anexa_o_conteudo_com_o_nome_do_contexto():
    canal, com_achado = CanalFalso(), anexo(achado())
    com_achado.anexar_em(canal)
    assert canal.anexos == [("revisao-ia-PROJ-1.md", com_achado.conteudo())]


def test_secoes_vao_da_mais_grave_a_menos_grave_e_mantem_a_ordem_dos_achados():
    conteudo = anexo(achado("baixo", problema="p1"), achado("grave", problema="p2"),
                     achado("grave", problema="p3")).conteudo()
    marcos = ["## Achados graves", "p2", "p3", "## Achados baixos", "p1"]
    assert sorted(marcos, key=conteudo.index) == marcos and "médios" not in conteudo

from revisor_ia.esquema import abrir
from revisor_ia.tentativas import TentativasDoChamado


def test_contar_devolve_o_total_e_guarda_o_ultimo_erro():
    conexao = abrir(":memory:")
    tentativas = TentativasDoChamado(conexao)
    assert tentativas.quantidade("PROJ-1", "d1") == 0
    assert [tentativas.contar("PROJ-1", "d1", erro) for erro in ("RuntimeError", "ErroGit")] == [1, 2]
    assert tentativas.contar("PROJ-2", "d1", "ErroJira") == 1
    assert tentativas.quantidade("PROJ-1", "d1") == 2
    erros = [linha[0] for linha in conexao.execute("SELECT ultimo_erro FROM tentativas ORDER BY chave")]
    assert erros == ["ErroGit", "ErroJira"]

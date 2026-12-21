from calistenia import violacoes


def _funcao_de(linhas: int) -> str:
    return "def funcao():\n" + "    valor = 1\n" * (linhas - 1)


def _classe_de(linhas: int) -> str:
    return "class Classe:\n" + "    VALOR = 1\n" * (linhas - 1)


def _regras(codigo: str) -> list[str]:
    return [violacao.regra for violacao in violacoes(codigo)]


def test_funcao_de_15_linhas_passa():
    assert violacoes(_funcao_de(15)) == []


def test_funcao_de_16_linhas_acusa():
    assert _regras(_funcao_de(16)) == ["função funcao com 16 linhas"]


def test_classe_de_50_linhas_passa():
    assert violacoes(_classe_de(50)) == []


def test_classe_de_51_linhas_acusa():
    assert _regras(_classe_de(51)) == ["classe Classe com 51 linhas"]

import json
from pathlib import Path

import revisor_ia
from revisor_ia.constantes import Gravidade, GravidadeTeste, PapelDoTester, StatusCaso

PASTA_DOS_SCHEMAS = Path(revisor_ia.__file__).parent


def _schema(nome: str) -> dict:
    return json.loads((PASTA_DOS_SCHEMAS / nome).read_text(encoding="utf-8"))


def _propriedades_dos_itens(schema: dict, lista: str) -> dict:
    return schema["properties"][lista]["items"]["properties"]


def test_gravidade_do_schema_da_revisao_e_a_de_constantes():
    achado = _propriedades_dos_itens(_schema("schema_saida.json"), "achados")
    assert set(achado["gravidade"]["enum"]) == {gravidade.value for gravidade in Gravidade}


def test_status_do_caso_do_schema_do_tester_e_o_de_constantes():
    caso = _propriedades_dos_itens(_schema("schema_tester.json"), "casos")
    assert set(caso["status"]["enum"]) == {status.value for status in StatusCaso}


def test_papeis_do_tester_sao_admin_e_permissoes():
    assert [papel.value for papel in PapelDoTester] == ["admin", "permissoes"]


def test_gravidade_do_schema_do_tester_e_a_de_constantes():
    achado = _propriedades_dos_itens(_schema("schema_tester.json"), "achados")
    assert set(achado["gravidade"]["enum"]) == {gravidade.value for gravidade in GravidadeTeste}

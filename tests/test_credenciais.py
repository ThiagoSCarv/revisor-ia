import html
import json

import pytest

from revisor_ia.credenciais import credencial_vazada


def test_senha_de_teste_curta_e_detectada():
    assert credencial_vazada({"resumo": "senha abc12"}, {}, {"persona": "abc12"}) == "persona"


SENHA_COM_ESCAPE = 'sé"nh\\a&1'


@pytest.mark.parametrize("como_aparece", [
    json.dumps(SENHA_COM_ESCAPE)[1:-1],
    json.dumps(SENHA_COM_ESCAPE, ensure_ascii=False)[1:-1],
    html.escape(SENHA_COM_ESCAPE, quote=True),
    html.escape(SENHA_COM_ESCAPE, quote=False),
])
def test_senha_escapada_em_json_ou_html_e_detectada(como_aparece):
    assert como_aparece != SENHA_COM_ESCAPE
    texto = f'{{"type":"fill","value":"{como_aparece}"}} <td>{como_aparece}</td>'
    assert credencial_vazada({"evidencia": texto}, {}, {"persona": SENHA_COM_ESCAPE}) == "persona"


def test_senha_de_teste_vazia_e_ignorada():
    assert credencial_vazada({"resumo": "qualquer texto"}, {}, {"persona": ""}) is None


def test_credencial_comum_curta_continua_ignorada():
    assert credencial_vazada({"resumo": "senha abc12"}, {"token": "abc12"}) is None

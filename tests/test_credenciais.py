import base64

import pytest

from revisor_ia.credenciais import ConferenciaDeCredenciais
from revisor_ia.git import ambiente_git

TOKEN = "segredo-123"


def conferir(dados, **credenciais):
    return ConferenciaDeCredenciais(credenciais or {"token": TOKEN}).vazada_em(dados)


def test_diz_o_nome_da_primeira_credencial_que_aparece():
    dados = {"resumo": "usa token-dois-22 e segredo-123"}
    assert conferir(dados, um="nao-aparece", dois="token-dois-22", tres=TOKEN) == "dois"


def test_texto_limpo_nao_acusa():
    assert conferir({"resumo": "segredo", "achados": [{"linha": 3, "problema": None}]}) is None


@pytest.mark.parametrize("dados", [{"a": [{"b": [TOKEN]}]}, {"a": {"b": "x " + TOKEN + " y"}},
                                   {"a": "segre", "b": "do-123"}, {"a": "s e g r e d o - 1\n2\t3"}])
def test_procura_em_qualquer_profundidade_e_ignora_espacos(dados):
    assert conferir(dados) == "token"


def test_so_confere_os_valores_e_nao_as_chaves():
    assert conferir({TOKEN: "x"}) is None


@pytest.mark.parametrize("valor, nome", [("1234567", None), ("12345678", "token"), ("", None)])
def test_credencial_com_menos_de_8_caracteres_fica_de_fora(valor, nome):
    assert conferir({"resumo": "0123456789"}, token=valor) == nome


@pytest.mark.parametrize("codificar", [base64.b64encode, base64.urlsafe_b64encode])
@pytest.mark.parametrize("antes", ["", "x", "xy"])
@pytest.mark.parametrize("depois", ["", " fim", "ÿ"])
def test_acha_o_base64_em_qualquer_alinhamento(codificar, antes, depois):
    token = "~~~???>>>segredo"
    codificado = codificar(f"{antes}{token}{depois}".encode("utf-8")).decode("ascii")
    assert conferir({"resumo": codificado}, token=token) == "token"


@pytest.mark.parametrize("invisivel", ["\u200b", "\u202e", "\x00", "\u00ad"])
def test_caractere_invisivel_no_meio_nao_esconde_a_credencial(invisivel):
    """O PDF tira os invisíveis: sem isto, o token sairia inteiro nele."""
    assert conferir({"resumo": invisivel.join(TOKEN)}) == "token"


def test_acha_o_token_do_bitbucket_no_cabecalho_enviado_ao_git():
    token = "bb-segredo-789"
    cabecalho = ambiente_git(token)["GIT_CONFIG_VALUE_0"]
    assert token not in cabecalho
    assert conferir({"resumo": f"achei {cabecalho} no ambiente"}, **{"token do Bitbucket": token}) == "token do Bitbucket"

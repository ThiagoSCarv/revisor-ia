import json
import os
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from conftest import achado, saida
from revisor_ia.banco_erp import LinhaVersao
from revisor_ia.jira import adf_para_texto
from revisor_ia.migracao import AnaliseMigracao
from revisor_ia.modelos import Metricas
from revisor_ia.preparar_banco import MSG_BANCO_NAO_DEVOLVIDO, PreparoBanco
from revisor_ia.publicador import Contexto
from revisor_ia.relatorio_qa import (VEREDITO_APROVADO, VEREDITO_INCOMPLETO, ResultadoTeste, deve_devolver,
                                     evidencias_validas, montar_comentario_qa, resultado_completo,
                                     montar_relatorio)

SCHEMA_TESTER = json.loads((Path(__file__).parent.parent / "revisor_ia" / "schema_tester.json")
                           .read_text(encoding="utf-8"))


def achado_teste(gravidade="media", caso="A1", titulo="título", arquivo="src/A.java", linha=10, evidencias=()):
    return {"caso": caso, "gravidade": gravidade, "titulo": titulo, "cenario": "abrir e salvar",
            "esperado": "salva", "obtido": "erro", "arquivo": arquivo, "linha": linha,
            "evidencias": list(evidencias)}


def caso(id_caso="A1", status="passou", obtido="ok", evidencias=()):
    return {"id": id_caso, "status": status, "obtido": obtido, "evidencias": list(evidencias)}


def saida_teste(achados=(), casos=(), incompleto=False, dados_nao_limpos=()):
    casos = list(casos)
    contagem = {status: sum(1 for c in casos if c["status"] == status) for status in ("passou", "falhou", "bloqueado")}
    return {"incompleto": incompleto,
            "resumo": {"passaram": contagem["passou"], "falharam": contagem["falhou"],
                       "bloqueados": contagem["bloqueado"]},
            "casos": casos, "achados": list(achados), "dados_nao_limpos": list(dados_nao_limpos)}


def rodada(papel="admin", saida_tester=None, falha=None, custo=0.0, duracao_ms=0):
    return ResultadoTeste(papel, saida_tester, falha, Metricas(custo_usd=custo, duracao_ms=duracao_ms))


def preparo(**campos):
    base = dict(analise=AnaliseMigracao("206.1", ["206.2"], None, ""))
    base.update(campos)
    return PreparoBanco(**base)


# ---------- schema ----------

def test_schema_do_tester_e_valido_e_aceita_a_fixture():
    Draft202012Validator.check_schema(SCHEMA_TESTER)
    validador = Draft202012Validator(SCHEMA_TESTER)
    validador.validate(saida_teste([achado_teste("bloqueante", evidencias=["a.png"])],
                                   [caso(status="falhou", evidencias=["a.png"]), caso("A2", "divergencia")],
                                   dados_nao_limpos=["produto TESTE-1"]))


def test_schema_do_tester_recusa_campo_extra_e_gravidade_da_revisao():
    validador = Draft202012Validator(SCHEMA_TESTER)
    assert not validador.is_valid({**saida_teste(), "extra": 1})
    assert not validador.is_valid(saida_teste([achado_teste("grave")]))
    assert not validador.is_valid(saida_teste(casos=[caso(status="ok")]))


# ---------- deve_devolver ----------

def test_so_media_nao_devolve():
    assert deve_devolver(saida([achado("medio")]),
                         [rodada(saida_tester=saida_teste([achado_teste("media"), achado_teste("baixa")]))]) is False


def test_um_alta_devolve():
    assert deve_devolver(saida(), [rodada(), rodada("permissoes", saida_teste([achado_teste("alta")]))]) is True


def test_bloqueante_devolve():
    assert deve_devolver(None, [rodada(saida_tester=saida_teste([achado_teste("bloqueante")]))]) is True


def test_grave_na_revisao_e_testers_ok_devolve():
    assert deve_devolver(saida([achado("grave")]), [rodada(saida_tester=saida_teste(casos=[caso()]))]) is True


def test_revisao_ausente_e_tester_que_falhou_nao_devolvem():
    assert deve_devolver(None, [rodada(falha="estourou o tempo")]) is False


# ---------- evidencias_validas ----------

def test_evidencia_fora_da_pasta_e_descartada(tmp_path):
    pasta = tmp_path / "rodada"
    pasta.mkdir()
    (tmp_path / "fora.png").write_bytes(b"x")
    (pasta / "ok.png").write_bytes(b"x")
    resultado = saida_teste([achado_teste(evidencias=["../fora.png", "/etc/passwd", "ok.png"])])
    assert evidencias_validas([rodada(saida_tester=resultado)], pasta) == [(pasta / "ok.png").resolve()]


def test_evidencia_de_caso_que_passou_nao_vai(tmp_path):
    (tmp_path / "ok.png").write_bytes(b"x")
    resultado = saida_teste(casos=[caso(status="passou", evidencias=["ok.png"])])
    assert evidencias_validas([rodada(saida_tester=resultado)], tmp_path) == []


def test_evidencia_de_caso_que_falhou_vai_sem_repetir_e_ausente_fica_fora(tmp_path):
    (tmp_path / "a.png").write_bytes(b"x")
    (tmp_path / "b.webm").write_bytes(b"x")
    resultado = saida_teste([achado_teste(evidencias=["a.png", "sumiu.png"])],
                            [caso(status="falhou", evidencias=["a.png", "b.webm"]),
                             caso("A2", "bloqueado", evidencias=["b.webm"])])
    assert evidencias_validas([rodada(saida_tester=resultado), rodada("permissoes", falha="erro")], tmp_path) == \
        [(tmp_path / "a.png").resolve(), (tmp_path / "b.webm").resolve()]


def test_evidencia_que_e_pasta_fica_fora(tmp_path):
    (tmp_path / "pasta.png").mkdir()
    resultado = saida_teste([achado_teste(evidencias=["pasta.png", "."])])
    assert evidencias_validas([rodada(saida_tester=resultado)], tmp_path) == []


# ---------- montar_relatorio ----------

def test_bloqueante_aparece_antes_de_baixa():
    resultado = saida_teste([achado_teste("baixa", titulo="rótulo torto"), achado_teste("media", titulo="borda"),
                             achado_teste("bloqueante", titulo="tela não abre")])
    texto = montar_relatorio("PROJ-1", None, saida(), [rodada(saida_tester=resultado)], [])
    assert texto.index("tela não abre") < texto.index("borda") < texto.index("rótulo torto")


def test_achados_dos_dois_testers_sao_ordenados_juntos():
    admin = rodada(saida_tester=saida_teste([achado_teste("baixa", titulo="admin baixa")]))
    permissoes = rodada("permissoes", saida_teste([achado_teste("alta", titulo="persona vê tudo")]))
    texto = montar_relatorio("PROJ-1", None, None, [admin, permissoes], [])
    assert texto.index("persona vê tudo") < texto.index("admin baixa")


def test_falha_ao_devolver_o_banco_aparece_no_topo():
    aviso = "ATENÇÃO: o banco do ERP NÃO voltou para a versão da master (206.1)"
    texto = montar_relatorio("PROJ-1", preparo(falha_ao_devolver=aviso), saida([achado("grave", problema="perde")]),
                             [rodada(saida_tester=saida_teste([achado_teste("bloqueante", titulo="quebra")]))], [])
    assert aviso in texto
    assert texto.index(aviso) < texto.index("perde") and texto.index(aviso) < texto.index("quebra")
    assert texto.index(aviso) < texto.index("\n## ")


def test_cabecalho_traz_chave_branch_commit_banco_e_custo():
    ctx = Contexto(chave="PROJ-1", sombra=False, branch="feature/PROJ-1", commit="abcdef1234567890",
                   metricas=Metricas(custo_usd=1.0))
    banco = preparo(resetou=True, excluidas_antes=[LinhaVersao(9, "206.2", "2026-12-14")])
    texto = montar_relatorio("PROJ-1", banco, saida(), [rodada(custo=0.5, duracao_ms=120_000),
                                                        rodada("permissoes", custo=0.25, duracao_ms=60_000)],
                             [], ctx=ctx)
    for trecho in ("PROJ-1", "feature/PROJ-1", "abcdef1234", "206.1", "206.2", "US$ 1.75", "3 min"):
        assert trecho in texto, trecho
    assert "abcdef1234567890" not in texto


def test_sem_preparo_de_banco_o_relatorio_sai_mesmo_assim():
    texto = montar_relatorio("PROJ-1", None, saida(), [rodada(saida_tester=saida_teste(casos=[caso()]))], [])
    assert texto.startswith("# ") and "PROJ-1" in texto


def test_achados_do_banco_aparecem():
    banco = preparo(achados=["Os blocos novos do AtualizarErp não são idempotentes"])
    texto = montar_relatorio("PROJ-1", banco, saida(), [], [])
    assert "Os blocos novos do AtualizarErp não são idempotentes" in texto


def test_passou_so_como_contagem():
    resultado = saida_teste(casos=[caso("A1", obtido="tudo certo aqui"), caso("A2", obtido="também certo"),
                                   caso("A3", "falhou", obtido="deu erro 500")])
    texto = montar_relatorio("PROJ-1", None, saida(), [rodada(saida_tester=resultado)], [])
    assert "tudo certo aqui" not in texto and "também certo" not in texto
    assert "deu erro 500" in texto and "A3" in texto
    assert "2 passaram" in texto


def test_achado_mostra_arquivo_linha_so_com_linha_positiva():
    resultado = saida_teste([achado_teste(arquivo="src/X.java", linha=42, titulo="um"),
                             achado_teste(arquivo="src/Y.java", linha=0, titulo="dois")])
    texto = montar_relatorio("PROJ-1", None, saida([achado("medio", arquivo="src/R.java", linha=0)]),
                             [rodada(saida_tester=resultado)], [])
    assert "src/X.java:42" in texto
    assert "src/Y.java" in texto and "src/Y.java:0" not in texto
    assert "src/R.java" in texto and "src/R.java:0" not in texto


def test_achados_da_revisao_aparecem_por_gravidade():
    texto = montar_relatorio("PROJ-1", None, saida([achado("baixo", problema="nome ruim"),
                                                    achado("grave", problema="perde dado")]), [], [])
    assert texto.index("perde dado") < texto.index("nome ruim")


def test_revisao_ausente_tester_que_falhou_incompleto_e_nao_limpos():
    resultado = saida_teste(incompleto=True, dados_nao_limpos=["cliente QA-7"])
    texto = montar_relatorio("PROJ-1", None, None, [rodada(saida_tester=resultado),
                                                    rodada("permissoes", falha="estourou o tempo")],
                             ["video-grande.webm"])
    for trecho in ("A revisão de código não rodou", "incompleto", "estourou o tempo", "cliente QA-7",
                   "video-grande.webm"):
        assert trecho in texto, trecho


def test_evidencias_sao_citadas_com_o_nome_do_anexo_no_jira():
    resultado = saida_teste([achado_teste(evidencias=["admin/x.png", "permissoes\\x.png", "./y.png"])])
    texto = montar_relatorio("PROJ-1", None, saida(), [rodada(saida_tester=resultado)], [])
    assert "Evidências: admin__x.png, permissoes__x.png, y.png" in texto
    assert "admin/x.png" not in texto


def test_perguntas_sem_gabarito_viram_secao():
    perguntas = ["O desconto pode passar de 100%?", "Quem pode cancelar a promoção?"]
    texto = montar_relatorio("PROJ-1", None, saida(), [rodada(saida_tester=saida_teste(casos=[caso()]))], [],
                             perguntas=perguntas)
    secao = texto[texto.index("## Perguntas sem gabarito"):]
    assert "- O desconto pode passar de 100%?" in secao and "- Quem pode cancelar a promoção?" in secao


def test_sem_perguntas_nao_ha_secao():
    assert "Perguntas sem gabarito" not in montar_relatorio("PROJ-1", None, saida(), [], [])
    assert "Perguntas sem gabarito" not in montar_relatorio("PROJ-1", None, saida(), [], [], perguntas=[])


# ---------- montar_comentario_qa ----------

def _texto_comentario(adf):
    return adf_para_texto(adf)


def test_comentario_devolvido_conta_por_gravidade_e_cita_o_anexo():
    resultado = saida_teste([achado_teste("bloqueante", titulo="tela não abre"), achado_teste("alta"),
                             achado_teste("media"), achado_teste("media")])
    texto = _texto_comentario(montar_comentario_qa("PROJ-1", False, [rodada(saida_tester=resultado)], True,
                                                   devolucao_ligada=True, preparo_banco=None))
    for trecho in ("devolvido para Em Desenvolvimento", "1 bloqueante", "1 alta", "2 média", "0 baixa",
                   "tela não abre", "relatorio-qa-PROJ-1.md"):
        assert trecho in texto, trecho


def test_comentario_mostra_ate_5_achados_mais_graves():
    achados = [achado_teste("baixa", titulo=f"baixa {i}") for i in range(4)]
    achados += [achado_teste("alta", titulo=f"alta {i}") for i in range(4)]
    texto = _texto_comentario(montar_comentario_qa("PROJ-1", False, [rodada(saida_tester=saida_teste(achados))],
                                                   True, devolucao_ligada=True, preparo_banco=None))
    for i in range(4):
        assert f"alta {i}" in texto
    assert "baixa 0" in texto and "baixa 1" not in texto


def test_tres_vereditos_diferentes():
    com_alta = [rodada(saida_tester=saida_teste([achado_teste("alta")]))]
    devolvido = _texto_comentario(montar_comentario_qa("PROJ-1", False, com_alta, True, devolucao_ligada=True, preparo_banco=None))
    sombra = _texto_comentario(montar_comentario_qa("PROJ-1", True, com_alta, True, devolucao_ligada=True, preparo_banco=None))
    desligada = _texto_comentario(montar_comentario_qa("PROJ-1", False, com_alta, True, devolucao_ligada=False, preparo_banco=None))
    aprovado = _texto_comentario(montar_comentario_qa("PROJ-1", False, [rodada(saida_tester=saida_teste())], False,
                                                  devolucao_ligada=True, preparo_banco=None))
    assert len({devolvido, sombra, desligada, aprovado}) == 4
    assert "será devolvido" in devolvido
    assert "Modo sombra" in sombra and "será devolvido" not in sombra
    assert "desligada" in desligada and "será devolvido" not in desligada
    assert "Aprovado" in aprovado and "devolvido para" not in aprovado


@pytest.mark.parametrize("sombra, ligada, trecho", [
    (False, True, "será devolvido para Em Desenvolvimento"),
    (True, True, "Modo sombra: o chamado não foi devolvido"),
    (False, False, "Devolução automática desligada: o chamado não foi devolvido"),
])
def test_devolucao_so_pelo_grave_da_revisao_tem_veredito_proprio(sombra, ligada, trecho):
    revisao = saida([achado("grave")])
    testes = [rodada(saida_tester=saida_teste([achado_teste("media")], [caso()]))]
    assert deve_devolver(revisao, testes) is True
    texto = _texto_comentario(montar_comentario_qa("PROJ-1", sombra, testes, True, devolucao_ligada=ligada,
                                                   preparo_banco=None))
    assert "Reprovado pela revisão de código" in texto and trecho in texto
    assert "Reprovado no teste de usuário" not in texto


def test_alta_no_teste_com_grave_na_revisao_continua_reprovado_no_teste():
    testes = [rodada(saida_tester=saida_teste([achado_teste("alta")]))]
    texto = _texto_comentario(montar_comentario_qa("PROJ-1", False, testes, True, devolucao_ligada=True,
                                                   preparo_banco=None))
    assert "Reprovado no teste de usuário" in texto and "revisão de código" not in texto


def test_comentario_na_sombra_usa_o_prefixo_de_teste():
    texto = _texto_comentario(montar_comentario_qa("PROJ-1", True, [], False, devolucao_ligada=True, preparo_banco=None))
    assert "[revisão IA – teste]" in texto


def test_comentario_avisa_tester_que_falhou_e_incompleto():
    texto = _texto_comentario(montar_comentario_qa(
        "PROJ-1", False, [rodada(saida_tester=saida_teste(incompleto=True)), rodada("permissoes", falha="erro X")],
        False, devolucao_ligada=True, preparo_banco=None))
    assert "incompleto" in texto and "permissoes" in texto and "não rodou" in texto


@pytest.mark.parametrize("testes", [
    [],
    [rodada(falha="estourou o tempo"), rodada("permissoes", falha="erro")],
    [rodada(saida_tester=saida_teste(incompleto=True)), rodada("permissoes", saida_teste())],
    [rodada(saida_tester=saida_teste()), rodada("permissoes", falha="erro")],
])
def test_sem_resultado_completo_nao_aprova(testes):
    assert resultado_completo(testes) is False
    texto = _texto_comentario(montar_comentario_qa("PROJ-1", False, testes, False, devolucao_ligada=True, preparo_banco=None))
    assert VEREDITO_INCOMPLETO in texto and "Aprovado" not in texto


def test_resultado_completo_aprova():
    testes = [rodada(saida_tester=saida_teste()), rodada("permissoes", saida_teste())]
    assert resultado_completo(testes) is True
    assert VEREDITO_APROVADO in _texto_comentario(montar_comentario_qa("PROJ-1", False, testes, False,
                                                                          devolucao_ligada=True, preparo_banco=None))


def test_incompleto_com_alta_continua_reprovado():
    testes = [rodada(saida_tester=saida_teste([achado_teste("alta")], incompleto=True))]
    texto = _texto_comentario(montar_comentario_qa("PROJ-1", False, testes, True, devolucao_ligada=True, preparo_banco=None))
    assert "será devolvido" in texto and VEREDITO_INCOMPLETO not in texto


def test_devolucao_ligada_e_obrigatoria_e_so_por_nome():
    testes = [rodada(saida_tester=saida_teste([achado_teste("alta")]))]
    with pytest.raises(TypeError):
        montar_comentario_qa("PROJ-1", False, testes, True, preparo_banco=None)
    with pytest.raises(TypeError):
        montar_comentario_qa("PROJ-1", False, testes, True, True, preparo_banco=None)
    with pytest.raises(TypeError):
        montar_comentario_qa("PROJ-1", False, testes, True, devolucao_ligada=True)


def test_banco_nao_devolvido_e_o_primeiro_paragrafo_do_comentario():
    aviso = MSG_BANCO_NAO_DEVOLVIDO.format(master="206.1", atual="206.3")
    testes = [rodada(saida_tester=saida_teste([achado_teste("alta", titulo="persona vê tudo")]))]
    adf = montar_comentario_qa("PROJ-1", False, testes, True, devolucao_ligada=True,
                               preparo_banco=preparo(falha_ao_devolver=aviso))
    paragrafos = [bloco for bloco in adf["content"] if bloco["type"] == "paragraph"]
    assert adf_para_texto({"type": "doc", "content": [paragrafos[0]]}).strip() == aviso
    texto = _texto_comentario(adf)
    assert texto.index(aviso) < texto.index("Reprovado") < texto.index("persona vê tudo")


def test_banco_devolvido_ou_sem_preparo_nao_poe_aviso_no_comentario():
    testes = [rodada(saida_tester=saida_teste())]
    sem_preparo = _texto_comentario(montar_comentario_qa("PROJ-1", False, testes, False, devolucao_ligada=True,
                                                         preparo_banco=None))
    devolvido = _texto_comentario(montar_comentario_qa("PROJ-1", False, testes, False, devolucao_ligada=True,
                                                       preparo_banco=preparo()))
    assert sem_preparo == devolvido
    assert "ATENÇÃO" not in devolvido


def _symlink_suportado(tmp_path):
    try:
        os.symlink(tmp_path, tmp_path / "teste-link")
    except (OSError, NotImplementedError):
        return False
    (tmp_path / "teste-link").unlink()
    return True


def test_symlink_dentro_da_pasta_apontando_para_fora_e_descartado(tmp_path):
    if not _symlink_suportado(tmp_path):
        pytest.skip("symlink não suportado neste sistema")
    pasta = tmp_path / "rodada"
    pasta.mkdir()
    (tmp_path / "segredo.png").write_bytes(b"x")
    (pasta / "link.png").symlink_to(tmp_path / "segredo.png")
    (pasta / "ok.png").write_bytes(b"x")
    resultado = saida_teste([achado_teste(evidencias=["link.png", "ok.png"])])
    assert evidencias_validas([rodada(saida_tester=resultado)], pasta) == [(pasta / "ok.png").resolve()]

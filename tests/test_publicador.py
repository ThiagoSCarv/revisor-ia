import base64
import json

import pytest

from conftest import FakeJira, achado, config_teste, montar_comentario, publicar_revisao, saida, \
    textos_dos_comentarios
from revisor_ia.adf import adf_para_texto
from revisor_ia.config import STATUS_DEVOLUCAO
from revisor_ia.contexto import Contexto
from revisor_ia.erros import ComentarioPublico, ErroJira, FalhaComentario, erro_do_jira
from revisor_ia.modelos import Metricas


def contexto(**campos):
    base = dict(chave="PROJ-1", sombra=False, branch="feature/PROJ-1",
                metricas=Metricas(custo_usd=1.234, tokens_entrada=10, tokens_saida=20, cache_leitura=30, passos=8))
    base.update(campos)
    return Contexto(**base)


def test_sem_grave_comenta_roteiro_e_regressao_e_anexa_os_achados():
    jira = FakeJira()
    resposta = saida([achado("medio", problema="borda X"), achado("baixo", problema="nome ruim"), achado("baixo")])
    assert publicar_revisao(jira, config_teste(), contexto(commit="abcdef1234567890"), resposta) == "ok"
    texto = textos_dos_comentarios(jira)[0]
    for trecho in ("Revisão IA · revisão completa", "sem achado grave", "Roteiro de QA", "Estoque > Produto",
                   "Testar também (risco de regressão)", "Listagem de produtos", "US$ 1.23",
                   "Branch revisada: feature/PROJ-1", "revisao-ia-PROJ-1-abcdef1234.md"):
        assert trecho in texto, trecho
    assert "borda X" not in texto and "nome ruim" not in texto
    [(chave, nome, conteudo)] = jira.anexos
    assert (chave, nome) == ("PROJ-1", "revisao-ia-PROJ-1-abcdef1234.md")
    for trecho in ("## Achados médios", "borda X", "## Achados baixos", "nome ruim"):
        assert trecho in conteudo, trecho
    assert jira.transicionados == []


def test_grave_devolve_com_flag_ligada_fora_da_sombra_e_sem_roteiro():
    jira = FakeJira()
    resposta = saida([achado("grave", problema="perde dado"), achado("medio", problema="borda Y")])
    assert publicar_revisao(jira, config_teste(devolver=True, sombra=False), contexto(), resposta) == "devolvido"
    assert jira.transicionados == [("PROJ-1", "31")]
    texto = textos_dos_comentarios(jira)[0]
    assert "será devolvido" in texto and "perde dado" not in texto and "borda Y" not in texto
    assert "Roteiro de QA" not in texto
    conteudo = jira.anexos[0][2]
    assert "## Achados graves" in conteudo and "perde dado" in conteudo and "borda Y" in conteudo


def test_achado_no_anexo_traz_local_cenario_e_sugestao():
    jira = FakeJira()
    resposta = saida([achado("grave", arquivo="src/J.java", linha=36, problema="sem recorte",
                             cenario="usuário da empresa A vê B", sugestao="volte o filtro")])
    publicar_revisao(jira, config_teste(), contexto(), resposta)
    conteudo = jira.anexos[0][2]
    assert "**src/J.java:36** — sem recorte" in conteudo
    assert "Cenário: usuário da empresa A vê B" in conteudo and "Sugestão: volte o filtro" in conteudo


def test_sem_achado_nao_anexa_nem_cita_anexo():
    jira = FakeJira()
    assert publicar_revisao(jira, config_teste(), contexto(), saida()) == "ok"
    assert jira.anexos == []
    assert ".md" not in textos_dos_comentarios(jira)[0]


def test_anexa_antes_de_comentar():
    jira = FakeJira()
    publicar_revisao(jira, config_teste(), contexto(), saida([achado("medio")]))
    assert jira.eventos == ["anexo", "comentario"]


def test_anexo_recusado_vira_falha_sem_comentario():
    jira = FakeJira()
    jira.falha_anexo = 413
    with pytest.raises(FalhaComentario):
        publicar_revisao(jira, config_teste(devolver=True), contexto(), saida([achado("grave")]))
    assert jira.comentarios == [] and jira.transicionados == []


@pytest.mark.parametrize("status", [503, 0])
def test_jira_fora_do_ar_ao_anexar_sobe_como_erro_jira(status):
    jira = FakeJira()
    jira.falha_anexo = status
    with pytest.raises(ErroJira):
        publicar_revisao(jira, config_teste(), contexto(), saida([achado("medio")]))
    assert jira.comentarios == []


def test_credencial_na_saida_nao_anexa():
    jira = FakeJira()
    publicar_revisao(jira, config_teste(), contexto(), saida([achado("medio", problema="oauth-segredo-123")]))
    assert jira.anexos == []


def test_nome_do_anexo_sem_commit_usa_so_a_chave():
    jira = FakeJira()
    publicar_revisao(jira, config_teste(), contexto(), saida([achado("medio")]))
    assert jira.anexos[0][1] == "revisao-ia-PROJ-1.md"


@pytest.mark.parametrize("devolver, sombra, aviso", [(False, False, "Devolução automática desligada"),
                                                     (True, True, "Modo sombra")])
def test_grave_nao_devolve_com_flag_desligada_ou_em_sombra(devolver, sombra, aviso):
    jira = FakeJira()
    resposta = saida([achado("grave")])
    resultado = publicar_revisao(jira, config_teste(devolver=devolver, sombra=sombra), contexto(sombra=sombra),
                                 resposta)
    assert resultado == "grave_sem_devolucao"
    assert jira.transicionados == []
    assert aviso in textos_dos_comentarios(jira)[0]


def test_sombra_usa_o_prefixo_de_teste():
    jira = FakeJira()
    publicar_revisao(jira, config_teste(sombra=True), contexto(sombra=True), saida())
    assert textos_dos_comentarios(jira)[0].startswith("[revisão IA – teste] · revisão completa")


def test_cabecalho_da_revisao_incremental():
    adf = montar_comentario(contexto(modo="incremental", base_incremento="abcdef1234567890"), saida(), False)
    assert "revisão incremental desde abcdef1234" in adf_para_texto(adf)


def test_corte_omite_o_roteiro_primeiro_e_avisa():
    roteiro = [{"tela": f"Tela {i}", "passos": ["p" * 200], "esperado": "ok"} for i in range(100)]
    adf = montar_comentario(contexto(), saida(roteiro=roteiro), False, limite=10_000)
    texto = adf_para_texto(adf)
    assert tamanho_json(adf) <= 10_000
    assert "passo(s) do roteiro omitido(s) pelo limite do comentário" in texto
    assert "Testar também (risco de regressão)" in texto


@pytest.mark.parametrize("vazamento", ["oauth-segredo-123", base64.b64encode(b"jira-segredo-456").decode()])
def test_credencial_na_saida_nao_publica_a_revisao(vazamento):
    jira = FakeJira()
    resultado = publicar_revisao(jira, config_teste(), contexto(), saida([achado("grave", problema=f"x {vazamento}")]))
    assert resultado == "credencial"
    textos = textos_dos_comentarios(jira)
    assert len(textos) == 1 and "Revisão descartada" in textos[0] and vazamento not in textos[0]
    assert jira.transicionados == []


def test_recusa_do_comentario_interno_vira_falha_sem_reenvio():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    with pytest.raises(FalhaComentario):
        publicar_revisao(jira, config_teste(), contexto(), saida())
    assert jira.chamadas_comentar == 1 and jira.comentarios == []


def test_comentario_gravado_como_publico_e_excluido():
    jira = FakeJira()
    jira.publico = True
    with pytest.raises(ComentarioPublico):
        publicar_revisao(jira, config_teste(), contexto(), saida())
    assert jira.excluidos == [("PROJ-1", "0")]


def test_comentario_publico_que_nao_se_exclui_vira_falha_com_o_id():
    jira = FakeJira()
    jira.publico = True

    def recusar(chave, id_comentario):
        raise ErroJira(500, "erro")

    jira.excluir_comentario = recusar
    with pytest.raises(ComentarioPublico, match="comentário 0 como público e a exclusão falhou"):
        publicar_revisao(jira, config_teste(), contexto(), saida())


def test_devolucao_que_falha_posta_segundo_comentario():
    jira = FakeJira()
    jira.erro_transicao = True
    assert publicar_revisao(jira, config_teste(), contexto(), saida([achado("grave")])) == "devolucao_falhou"
    assert "devolva à mão" in textos_dos_comentarios(jira)[1]


def test_segundo_comentario_que_falha_ainda_e_devolucao_falhou():
    jira = FakeJira()
    jira.erro_transicao = True
    jira.falhas_comentario = {1}
    assert publicar_revisao(jira, config_teste(), contexto(), saida([achado("grave")])) == "devolucao_falhou"
    assert len(jira.comentarios) == 1


def test_segundo_comentario_publico_sobe_com_o_resultado_devolucao_falhou():
    jira = FakeJira()
    jira.erro_transicao = True
    original = jira.comentar

    def comentar(chave, adf, interno=True):
        resposta = original(chave, adf, interno)
        jira.publico = True
        return resposta

    jira.comentar = comentar
    with pytest.raises(ComentarioPublico) as erro:
        publicar_revisao(jira, config_teste(), contexto(), saida([achado("grave")]))
    assert erro.value.resultado == "devolucao_falhou"
    assert jira.chamadas_comentar == 2 and jira.excluidos == [("PROJ-1", "1")]


def test_sem_transicao_para_o_status_de_volta_e_devolucao_falhou():
    jira = FakeJira()
    jira.lista_transicoes = [{"id": "41", "to": {"name": "Em teste"}}]
    assert publicar_revisao(jira, config_teste(), contexto(), saida([achado("grave")])) == "devolucao_falhou"


def test_eixo_do_chamado_aparece_no_comentario():
    resposta = saida(atende=False, faltando=['"exportar em Excel": não há botão'],
                     fora_do_escopo=["mudou a ordenação da listagem"])
    texto = adf_para_texto(montar_comentario(contexto(), resposta, False))
    assert "Atende ao chamado: não" in texto
    assert "Falta do chamado" in texto and "exportar em Excel" in texto
    assert "Fora do escopo" in texto and "mudou a ordenação" in texto


def test_aviso_de_verificacao():
    texto = adf_para_texto(montar_comentario(contexto(verificacao="falhou"), saida(), False))
    assert "verificação dos achados não rodou" in texto


def test_contagem_da_verificacao():
    texto = adf_para_texto(montar_comentario(contexto(verificacao="ok", descartados=2, rebaixados=1), saida(), False))
    assert "Verificação: 2 achado(s) descartado(s) e 1 grave(s) rebaixado(s) para médio." in texto


def tamanho_json(adf):
    return len(json.dumps(adf, ensure_ascii=False))


def graves_numerados(quantidade, tamanho):
    return [achado("grave", arquivo=f"src/A{i}.java", linha=i, problema="g" * tamanho) for i in range(quantidade)]


def test_60_graves_grandes_vao_inteiros_no_anexo_e_o_comentario_nao_corta():
    jira = FakeJira()
    resposta = saida(graves_numerados(60, 1000))
    publicar_revisao(jira, config_teste(), contexto(), resposta)
    adf = jira.comentarios[0][1]
    assert tamanho_json(adf) <= 30_000
    assert "comentário cortado pelo limite do Jira" not in adf_para_texto(adf)
    conteudo = jira.anexos[0][2]
    for i in range(60):
        assert f"src/A{i}.java:{i}" in conteudo
    assert "g" * 1000 in conteudo


def test_corte_de_regressao_enorme_sem_grave_cabe_no_json():
    resposta = saida([achado("medio")], regressao=["r" * 500 for _ in range(200)])
    adf = montar_comentario(contexto(), resposta, False)
    assert tamanho_json(adf) <= 30_000
    assert "comentário cortado pelo limite do Jira" in adf_para_texto(adf)


def test_2000_medios_vao_todos_no_anexo():
    jira = FakeJira()
    medios = [achado("medio", arquivo=f"src/M{i}.java", linha=i, problema="m") for i in range(2000)]
    publicar_revisao(jira, config_teste(), contexto(), saida([achado("grave", arquivo="src/G.java", linha=3)] + medios))
    assert tamanho_json(jira.comentarios[0][1]) <= 30_000
    conteudo = jira.anexos[0][2]
    assert "src/G.java:3" in conteudo and "src/M1999.java:1999" in conteudo


def test_resumo_enorme_cai_no_comentario_minimo_com_o_nome_do_anexo():
    adf = montar_comentario(contexto(), saida([achado("grave")], resumo="r" * 50_000), True)
    assert tamanho_json(adf) <= 30_000
    texto = adf_para_texto(adf)
    assert "só o resultado" in texto and "revisao-ia-PROJ-1.md" in texto and "será devolvido" in texto


def b64(texto):
    return base64.b64encode(texto.encode("utf-8")).decode("ascii")


def em_colunas(texto, largura=76):
    return "\n".join(texto[i:i + largura] for i in range(0, len(texto), largura))


TOKEN_OAUTH = "oauth-segredo-123"
TOKEN_BITBUCKET = "bb-segredo-789"


def saida_com_problema(problema, **campos):
    return saida([achado("grave", problema=problema, **campos)])


VAZAMENTOS = {
    "base64 com 1 byte antes": lambda: saida_com_problema(b64("X" + TOKEN_OAUTH)),
    "base64 com 2 bytes antes": lambda: saida_com_problema(b64("XY" + TOKEN_OAUTH)),
    "base64 com texto depois": lambda: saida_com_problema(b64(TOKEN_OAUTH + "-continua-aqui")),
    "base64 em 76 colunas": lambda: saida_com_problema(em_colunas(b64("Authorization: " + TOKEN_OAUTH * 5))),
    "hex minusculo": lambda: saida_com_problema(TOKEN_OAUTH.encode().hex()),
    "hex maiusculo": lambda: saida_com_problema(TOKEN_OAUTH.encode().hex().upper()),
    "token espacado": lambda: saida_com_problema(" ".join(TOKEN_OAUTH)),
    "metade em cada campo": lambda: saida([achado("grave", problema="x " + TOKEN_OAUTH[:8],
                                                  cenario=TOKEN_OAUTH[8:] + " y")]),
    "token do bitbucket": lambda: saida_com_problema(f"veja {TOKEN_BITBUCKET}"),
    "roteiro_qa": lambda: saida(roteiro=[{"tela": "T", "passos": [TOKEN_OAUTH], "esperado": "ok"}]),
    "regressao": lambda: saida(regressao=[f"usar {TOKEN_BITBUCKET}"]),
}


@pytest.mark.parametrize("nome", list(VAZAMENTOS))
def test_vazamentos_em_varias_formas_nao_publicam_a_revisao(nome):
    jira = FakeJira()
    resultado = publicar_revisao(jira, config_teste(), contexto(), VAZAMENTOS[nome]())
    assert resultado == "credencial", nome
    textos = textos_dos_comentarios(jira)
    assert len(textos) == 1 and "Revisão descartada" in textos[0]


def test_token_com_caracteres_especiais_codificado_na_url_nao_publica():
    jira = FakeJira()
    resultado = publicar_revisao(jira, config_teste(jira_token="a/b+c=d&segredo"), contexto(),
                                 saida_com_problema("?t=a%2Fb%2Bc%3Dd%26segredo"))
    assert resultado == "credencial"


def test_saida_normal_sem_credencial_continua_publicada():
    jira = FakeJira()
    resposta = saida([achado("medio", problema="usa Authorization: Bearer abc e o hash 0123456789abcdef"),
                      achado("baixo", problema="renomear segredo para senha")])
    assert publicar_revisao(jira, config_teste(), contexto(), resposta) == "ok"


def test_comentario_que_falha_com_grave_nao_transiciona():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    with pytest.raises(FalhaComentario):
        publicar_revisao(jira, config_teste(devolver=True), contexto(), saida([achado("grave")]))
    assert jira.transicionados == []


def test_aviso_de_credencial_que_falha_ao_comentar_levanta_falha():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    with pytest.raises(FalhaComentario):
        publicar_revisao(jira, config_teste(), contexto(), saida_com_problema(TOKEN_OAUTH))


@pytest.mark.parametrize("sombra, prefixo", [(False, "Revisão IA\n"), (True, "[revisão IA – teste]\n")])
def test_aviso_de_credencial_diz_qual_token_revogar_e_leva_o_prefixo_do_modo(sombra, prefixo):
    jira = FakeJira()
    publicar_revisao(jira, config_teste(), contexto(sombra=sombra), saida(resumo="jira-segredo-456"))
    [texto] = textos_dos_comentarios(jira)
    assert texto.startswith(prefixo) and "continha o token do Jira." in texto


def test_a_sombra_do_contexto_decide_a_devolucao():
    jira = FakeJira()
    resultado = publicar_revisao(jira, config_teste(devolver=True, sombra=False), contexto(sombra=True),
                                 saida([achado("grave")]))
    assert resultado == "grave_sem_devolucao" and jira.transicionados == []


@pytest.mark.parametrize("status", [503, 0])
def test_jira_fora_do_ar_ao_comentar_sobe_como_erro_jira(status):
    jira = FakeJira()
    jira.falhas_comentario = {0}
    jira.status_falha_comentario = status
    with pytest.raises(ErroJira) as erro:
        publicar_revisao(jira, config_teste(), contexto(), saida())
    assert erro.value.status == status


def test_segundo_comentario_com_jira_fora_do_ar_ainda_e_devolucao_falhou():
    jira = FakeJira()
    jira.erro_transicao = True
    jira.falhas_comentario = {1}
    jira.status_falha_comentario = 503
    assert publicar_revisao(jira, config_teste(), contexto(), saida([achado("grave")])) == "devolucao_falhou"
    assert len(jira.comentarios) == 1


def test_recusa_400_ao_comentar_continua_falha_de_comentario():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    jira.status_falha_comentario = 400
    with pytest.raises(FalhaComentario):
        publicar_revisao(jira, config_teste(), contexto(), saida())


def test_devolucao_acha_a_transicao_sem_diferenciar_maiusculas():
    assert STATUS_DEVOLUCAO == "Em Desenvolvimento"
    jira = FakeJira()
    jira.lista_transicoes = [{"id": "77", "to": {"name": "EM DESENVOLVIMENTO"}}]
    resposta = saida([achado("grave")])
    assert publicar_revisao(jira, config_teste(devolver=True, sombra=False), contexto(), resposta) == "devolvido"
    assert jira.transicionados == [("PROJ-1", "77")]


def test_projeto_software_comenta_sem_propriedade_e_sem_conferir_jsd_public():
    jira = FakeJira()
    jira.tipo_service_desk = False
    jira.publico = True
    assert publicar_revisao(jira, config_teste(), contexto(), saida()) == "ok"
    assert jira.excluidos == [] and jira.internos == [False]


def test_projeto_service_desk_continua_pedindo_comentario_interno():
    jira = FakeJira()
    publicar_revisao(jira, config_teste(), contexto(), saida())
    assert jira.internos == [True]


def _negritos(no):
    if isinstance(no, dict):
        if no.get("type") == "text" and {"type": "strong"} in no.get("marks", []):
            yield no["text"]
        for filho in no.get("content", []):
            yield from _negritos(filho)


def test_negrito_nao_comeca_nem_termina_com_espaco():
    resposta = saida([achado("grave"), achado("medio")], atende=False, fora_do_escopo=["x"])
    adf = montar_comentario(contexto(), resposta, False)
    negritos = list(_negritos(adf))
    assert "Atende ao chamado:" in negritos
    assert all(texto == texto.strip() for texto in negritos)
    assert "Atende ao chamado: não" in adf_para_texto(adf)


NOME_PDF = "revisao-ia-PROJ-1-abcdef1234.pdf"


def jira_software():
    jira = FakeJira()
    jira.tipo_service_desk = False
    return jira


def publicar_em_pdf(jira, resposta, **campos):
    return publicar_revisao(jira, config_teste(pdf=True), contexto(commit="abcdef1234567890", **campos), resposta)


@pytest.mark.parametrize("achados", [[], [achado("medio", problema="borda X")]])
def test_com_pdf_ligado_anexa_o_pdf_antes_do_comentario_curto(achados):
    jira = jira_software()
    assert publicar_em_pdf(jira, saida(achados)) == "ok"
    [(chave, nome, conteudo)] = jira.anexos
    assert (chave, nome) == ("PROJ-1", NOME_PDF) and conteudo.startswith(b"%PDF-")
    [texto] = textos_dos_comentarios(jira)
    assert texto.splitlines() == ["Revisão IA · revisão completa", "Resultado: sem achado grave | feature/PROJ-1",
                                  NOME_PDF]
    assert jira.eventos == ["anexo", "comentario"]


def test_com_pdf_ligado_o_grave_continua_devolvendo():
    jira = jira_software()
    assert publicar_em_pdf(jira, saida([achado("grave")])) == "devolvido"
    assert jira.transicionados == [("PROJ-1", "31")]
    assert "Resultado: 1 achado(s) grave(s)" in textos_dos_comentarios(jira)[0]


def publicado(jira, **config):
    resposta = saida([achado("medio")])
    publicar_revisao(jira, config_teste(**config), contexto(), resposta)
    return jira.anexos, jira.comentarios


def test_service_desk_com_pdf_ligado_publica_como_antes():
    assert publicado(FakeJira(), pdf=True) == publicado(FakeJira(), pdf=False)
    assert publicado(FakeJira(), pdf=True)[0][0][1] == "revisao-ia-PROJ-1.md"


def test_pdf_desligado_publica_o_comentario_completo_e_o_md():
    anexos, comentarios = publicado(jira_software(), pdf=False)
    assert anexos[0][1] == "revisao-ia-PROJ-1.md" and "Roteiro de QA" in adf_para_texto(comentarios[0][1])


def test_falha_no_desenho_registra_o_erro_e_publica_como_antes(monkeypatch, caplog):
    def falhar(anexo):
        raise RuntimeError("fonte quebrada")

    monkeypatch.setattr("revisor_ia.anexo_da_revisao.AnexoDaRevisao.conteudo", falhar)
    assert publicado(jira_software(), pdf=True) == publicado(jira_software(), pdf=False)
    [registro] = [registro for registro in caplog.records if registro.name == "revisor_ia"]
    assert registro.levelname == "ERROR" and "PROJ-1" in registro.getMessage() and registro.exc_info


def test_recusa_do_pdf_vira_falha_sem_comentario_e_sem_tentar_o_md():
    jira = jira_software()
    jira.falha_anexo = 413
    with pytest.raises(FalhaComentario):
        publicar_em_pdf(jira, saida([achado("grave")]))
    assert jira.anexos == [] and jira.comentarios == [] and jira.transicionados == []


@pytest.mark.parametrize("status, erro", [(503, ErroJira), (403, FalhaComentario)])
def test_erro_ao_ler_o_tipo_do_projeto_segue_o_tratamento_do_jira(status, erro):
    jira = jira_software()

    def recusar(projeto):
        raise erro_do_jira(status, "recusado")

    jira.service_desk = recusar
    with pytest.raises(erro):
        publicar_em_pdf(jira, saida())
    assert jira.anexos == [] and jira.comentarios == []


@pytest.mark.parametrize("vazamento", ["oauth-segredo-123", "oauth\u200b-segredo-123"])
def test_credencial_na_saida_nao_anexa_o_pdf(vazamento):
    jira = jira_software()
    assert publicar_em_pdf(jira, saida([achado("medio", problema=vazamento)])) == "credencial"
    assert jira.anexos == [] and len(jira.comentarios) == 1


UUID = "0a1b2c3d-1111-2222-3333-444455556666"
LINK = "https://jira.exemplo/rest/api/3/attachment/content/900"


def jira_com_midia():
    jira = jira_software()
    jira.midia = UUID
    return jira


def link_do_pdf(adf):
    nos = [no for bloco in adf["content"] for no in bloco["content"] if no.get("text") == NOME_PDF]
    return [marca.get("attrs", {}).get("href") for no in nos for marca in no["marks"]]


def cartoes(adf):
    return [no["attrs"]["id"] for bloco in adf["content"] if bloco["type"] == "mediaGroup" for no in bloco["content"]]


def avisos_do_log(caplog):
    return [registro.getMessage() for registro in caplog.records if registro.levelname == "WARNING"]


def test_comentario_curto_leva_o_cartao_no_lugar_do_link():
    jira = jira_com_midia()
    assert publicar_em_pdf(jira, saida()) == "ok"
    [(_, adf)] = jira.comentarios
    assert link_do_pdf(adf) == [] and cartoes(adf) == [UUID] and jira.midias_pedidas == ["900"]


@pytest.mark.parametrize("status", [None, 0, 404, 503])
def test_sem_identificador_da_midia_o_comentario_sai_so_com_o_link(status, caplog):
    jira = jira_software()
    jira.status_falha_midia = status
    assert publicar_em_pdf(jira, saida()) == "ok"
    [(_, adf)] = jira.comentarios
    assert link_do_pdf(adf) == [LINK] and cartoes(adf) == []
    [aviso] = avisos_do_log(caplog)
    assert "900" in aviso and "http" not in aviso


@pytest.mark.parametrize("resposta", [None, [], [{}], [{"id": None}]])
def test_sem_id_do_anexo_o_nome_sai_em_negrito(resposta):
    jira = jira_com_midia()
    jira.resposta_do_anexo = resposta
    assert publicar_em_pdf(jira, saida()) == "ok"
    [(_, adf)] = jira.comentarios
    assert link_do_pdf(adf) == [None] and cartoes(adf) == [] and jira.midias_pedidas == []


def test_recusa_do_cartao_gera_um_segundo_envio_so_com_o_link(caplog):
    jira = jira_com_midia()
    jira.falhas_comentario = {0}
    assert publicar_em_pdf(jira, saida([achado("grave")])) == "devolvido"
    [(_, adf)] = jira.comentarios
    assert link_do_pdf(adf) == [LINK] and cartoes(adf) == []
    assert jira.chamadas_comentar == 2 and len(jira.anexos) == 1 and len(avisos_do_log(caplog)) == 1


@pytest.mark.parametrize("midia, falhas, envios", [(UUID, {0, 1}, 2), ("", {0}, 1)])
def test_recusa_sem_cartao_e_definitiva(midia, falhas, envios):
    jira = jira_software()
    jira.midia, jira.falhas_comentario = midia, falhas
    with pytest.raises(FalhaComentario):
        publicar_em_pdf(jira, saida())
    assert jira.chamadas_comentar == envios and jira.comentarios == []


@pytest.mark.parametrize("status, erro", [(0, ErroJira), (429, ErroJira), (503, ErroJira), (200, FalhaComentario)])
def test_sem_recusa_clara_o_comentario_nao_e_reenviado(status, erro):
    """No 200 ilegível, o Jira pode ter gravado o comentário: reenviar o duplicaria."""
    jira = jira_com_midia()
    jira.falhas_comentario, jira.status_falha_comentario = {0}, status
    with pytest.raises(erro):
        publicar_em_pdf(jira, saida())
    assert jira.chamadas_comentar == 1


@pytest.mark.parametrize("service_desk, pdf", [(True, True), (False, False)])
def test_comentario_completo_nao_pede_a_midia_nem_leva_cartao(service_desk, pdf):
    jira = jira_com_midia()
    jira.tipo_service_desk = service_desk
    _, [(_, adf)] = publicado(jira, pdf=pdf)
    assert jira.midias_pedidas == [] and "mediaGroup" not in str(adf) and "attachment" not in str(adf)

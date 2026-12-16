import base64
import html
import struct
import json
import zipfile

import pytest

from conftest import FakeJira, achado, config_teste, saida, textos_dos_comentarios
from revisor_ia import decisao, publicador
from revisor_ia.config import STATUS_DEVOLUCAO
from revisor_ia.constantes import Etapa, Resultado, SituacaoVerificacao
from revisor_ia.jira import ErroJira, adf_para_texto
from revisor_ia.modelos import Metricas
from revisor_ia.preparar_banco import MSG_BANCO_NAO_DEVOLVIDO
from revisor_ia.rodada import Veredito, Vereditos
from revisor_ia.verificador import ResultadoVerificacao
from revisor_ia.publicador import (LIMITE_ANEXO_BYTES, ComentarioPublico, Contexto, FalhaComentario, anexar_evidencias,
                                   comentario_aviso, credencial_vazada, montar_comentario, separar_evidencias,
                                   evidencias_publicaveis, nome_da_evidencia, publicar_revisao,
                                   publicar_teste_usuario)

DEVOLVE = decisao.MSG_SERA_DEVOLVIDO


def contexto(**campos):
    base = dict(chave="PROJ-1", sombra=False, branch="feature/PROJ-1",
                metricas=Metricas(custo_usd=1.234, tokens_entrada=10, tokens_saida=20, cache_leitura=30, passos=8))
    base.update(campos)
    return Contexto(**base)


def rodada_so_de_revisao(jira, config, ctx, resposta):
    """Como o ciclo faz numa rodada só de revisão: publica e, se a revisão reprovar, a decisão fecha."""
    resultado = publicar_revisao(jira, config, ctx, resposta, decisao.aviso_de_devolucao(config, True))
    veredito = Veredito(Etapa.REVISAO, resultado, reprova=resultado == Resultado.GRAVE)
    return decisao.fechar(jira, config, ctx.chave, Vereditos([veredito])) if veredito.reprova else resultado


def test_sem_grave_comenta_roteiro_e_regressao_e_anexa_os_achados():
    jira = FakeJira()
    resposta = saida([achado("medio", problema="borda X"), achado("baixo", problema="nome ruim"), achado("baixo")])
    assert rodada_so_de_revisao(jira, config_teste(), contexto(commit="abcdef1234567890"), resposta) == "ok"
    texto = textos_dos_comentarios(jira)[0]
    for trecho in ("Revisão IA · revisão completa", "sem achado grave", "Roteiro de QA", "Estoque > Produto",
                   "Regressão", "Listagem de produtos", "US$ 1.23", "Branch revisada: feature/PROJ-1",
                   "revisao-ia-PROJ-1-abcdef1234.md"):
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
    assert rodada_so_de_revisao(jira, config_teste(devolver=True, sombra=False), contexto(), resposta) == "devolvido"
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
    rodada_so_de_revisao(jira, config_teste(), contexto(), resposta)
    conteudo = jira.anexos[0][2]
    assert "**src/J.java:36** — sem recorte" in conteudo
    assert "Cenário: usuário da empresa A vê B" in conteudo and "Sugestão: volte o filtro" in conteudo


def test_sem_achado_nao_anexa_nem_cita_anexo():
    jira = FakeJira()
    assert rodada_so_de_revisao(jira, config_teste(), contexto(), saida()) == "ok"
    assert jira.anexos == []
    assert ".md" not in textos_dos_comentarios(jira)[0]


def test_anexa_antes_de_comentar():
    jira = FakeJira()
    rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("medio")]))
    assert jira.eventos == ["anexo", "comentario"]


def test_anexo_recusado_vira_falha_sem_comentario():
    jira = FakeJira()
    jira.falha_anexo = 413
    with pytest.raises(FalhaComentario):
        rodada_so_de_revisao(jira, config_teste(devolver=True), contexto(), saida([achado("grave")]))
    assert jira.comentarios == [] and jira.transicionados == []


@pytest.mark.parametrize("status", [503, 0])
def test_jira_fora_do_ar_ao_anexar_sobe_como_erro_jira(status):
    jira = FakeJira()
    jira.falha_anexo = status
    with pytest.raises(ErroJira):
        rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("medio")]))
    assert jira.comentarios == []


def test_credencial_na_saida_nao_anexa():
    jira = FakeJira()
    rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("medio", problema="oauth-segredo-123")]))
    assert jira.anexos == []


def test_nome_do_anexo_sem_commit_usa_so_a_chave():
    jira = FakeJira()
    rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("medio")]))
    assert jira.anexos[0][1] == "revisao-ia-PROJ-1.md"


@pytest.mark.parametrize("devolver, sombra, aviso", [(False, False, "Devolução automática desligada"),
                                                     (True, True, "Modo sombra")])
def test_grave_nao_devolve_com_flag_desligada_ou_em_sombra(devolver, sombra, aviso):
    jira = FakeJira()
    resposta = saida([achado("grave")])
    resultado = rodada_so_de_revisao(jira, config_teste(devolver=devolver, sombra=sombra), contexto(sombra=sombra),
                                 resposta)
    assert resultado == "grave_sem_devolucao"
    assert jira.transicionados == []
    assert aviso in textos_dos_comentarios(jira)[0]


def test_sombra_usa_o_prefixo_de_teste():
    jira = FakeJira()
    rodada_so_de_revisao(jira, config_teste(sombra=True), contexto(sombra=True), saida())
    assert textos_dos_comentarios(jira)[0].startswith("[revisão IA – teste] · revisão completa")


def test_cabecalho_da_revisao_incremental():
    adf = montar_comentario(contexto(modo="incremental", base_incremento="abcdef1234567890"), saida(), DEVOLVE)
    assert "revisão incremental desde abcdef1234" in adf_para_texto(adf)


def test_corte_omite_o_roteiro_primeiro_e_avisa():
    roteiro = [{"tela": f"Tela {i}", "passos": ["p" * 200], "esperado": "ok"} for i in range(100)]
    adf = montar_comentario(contexto(), saida(roteiro=roteiro), DEVOLVE, limite=10_000)
    texto = adf_para_texto(adf)
    assert tamanho_json(adf) <= 10_000
    assert "passo(s) do roteiro omitido(s) pelo limite do comentário" in texto
    assert "Regressão" in texto


@pytest.mark.parametrize("vazamento", ["oauth-segredo-123", base64.b64encode(b"jira-segredo-456").decode()])
def test_credencial_na_saida_nao_publica_a_revisao(vazamento):
    jira = FakeJira()
    resultado = rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("grave", problema=f"x {vazamento}")]))
    assert resultado == "credencial"
    textos = textos_dos_comentarios(jira)
    assert len(textos) == 1 and "Revisão descartada" in textos[0] and vazamento not in textos[0]
    assert jira.transicionados == []


def test_recusa_do_comentario_interno_vira_falha_sem_reenvio():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    with pytest.raises(FalhaComentario):
        rodada_so_de_revisao(jira, config_teste(), contexto(), saida())
    assert jira.chamadas_comentar == 1 and jira.comentarios == []


def test_comentario_gravado_como_publico_e_excluido():
    jira = FakeJira()
    jira.publico = True
    with pytest.raises(ComentarioPublico):
        rodada_so_de_revisao(jira, config_teste(), contexto(), saida())
    assert jira.excluidos == [("PROJ-1", "0")]


def test_comentario_publico_que_nao_se_exclui_vira_falha_com_o_id():
    jira = FakeJira()
    jira.publico = True

    def recusar(chave, id_comentario):
        raise ErroJira(500, "erro")

    jira.excluir_comentario = recusar
    with pytest.raises(ComentarioPublico, match="comentário 0 como público e a exclusão falhou"):
        rodada_so_de_revisao(jira, config_teste(), contexto(), saida())


def test_devolucao_que_falha_posta_segundo_comentario():
    jira = FakeJira()
    jira.erro_transicao = True
    assert rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("grave")])) == "devolucao_falhou"
    assert "devolva à mão" in textos_dos_comentarios(jira)[1]


def test_segundo_comentario_que_falha_ainda_e_devolucao_falhou():
    jira = FakeJira()
    jira.erro_transicao = True
    jira.falhas_comentario = {1}
    assert rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("grave")])) == "devolucao_falhou"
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
        rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("grave")]))
    assert erro.value.resultado == "devolucao_falhou"
    assert jira.chamadas_comentar == 2 and jira.excluidos == [("PROJ-1", "1")]


def test_sem_transicao_para_o_status_de_volta_e_devolucao_falhou():
    jira = FakeJira()
    jira.lista_transicoes = [{"id": "41", "to": {"name": "Em teste"}}]
    assert rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("grave")])) == "devolucao_falhou"


def test_eixo_do_chamado_aparece_no_comentario():
    resposta = saida(atende=False, faltando=['"exportar em Excel": não há botão'],
                     fora_do_escopo=["mudou a ordenação da listagem"])
    texto = adf_para_texto(montar_comentario(contexto(), resposta, DEVOLVE))
    assert "Atende ao chamado: não" in texto
    assert "Falta do chamado" in texto and "exportar em Excel" in texto
    assert "Fora do escopo" in texto and "mudou a ordenação" in texto


def test_aviso_de_verificacao():
    texto = adf_para_texto(montar_comentario(contexto(verificacao="falhou"), saida(), DEVOLVE))
    assert "verificação dos achados não rodou" in texto


def test_contagem_da_verificacao():
    texto = adf_para_texto(montar_comentario(contexto(verificacao="ok", descartados=2, rebaixados=1), saida(), DEVOLVE))
    assert "Verificação: 2 achado(s) descartado(s) e 1 grave(s) rebaixado(s) para médio." in texto


def tamanho_json(adf):
    return len(json.dumps(adf, ensure_ascii=False))


def graves_numerados(quantidade, tamanho):
    return [achado("grave", arquivo=f"src/A{i}.java", linha=i, problema="g" * tamanho) for i in range(quantidade)]


def test_60_graves_grandes_vao_inteiros_no_anexo_e_o_comentario_nao_corta():
    jira = FakeJira()
    resposta = saida(graves_numerados(60, 1000))
    rodada_so_de_revisao(jira, config_teste(), contexto(), resposta)
    adf = jira.comentarios[0][1]
    assert tamanho_json(adf) <= 30_000
    assert "comentário cortado pelo limite do Jira" not in adf_para_texto(adf)
    conteudo = jira.anexos[0][2]
    for i in range(60):
        assert f"src/A{i}.java:{i}" in conteudo
    assert "g" * 1000 in conteudo


def test_corte_de_regressao_enorme_sem_grave_cabe_no_json():
    resposta = saida([achado("medio")], regressao=["r" * 500 for _ in range(200)])
    adf = montar_comentario(contexto(), resposta, DEVOLVE)
    assert tamanho_json(adf) <= 30_000
    assert "comentário cortado pelo limite do Jira" in adf_para_texto(adf)


def test_2000_medios_vao_todos_no_anexo():
    jira = FakeJira()
    medios = [achado("medio", arquivo=f"src/M{i}.java", linha=i, problema="m") for i in range(2000)]
    rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("grave", arquivo="src/G.java", linha=3)] + medios))
    assert tamanho_json(jira.comentarios[0][1]) <= 30_000
    conteudo = jira.anexos[0][2]
    assert "src/G.java:3" in conteudo and "src/M1999.java:1999" in conteudo


def test_resumo_enorme_cai_no_comentario_minimo_com_o_nome_do_anexo():
    adf = montar_comentario(contexto(), saida([achado("grave")], resumo="r" * 50_000), DEVOLVE)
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
    resultado = rodada_so_de_revisao(jira, config_teste(), contexto(), VAZAMENTOS[nome]())
    assert resultado == "credencial", nome
    textos = textos_dos_comentarios(jira)
    assert len(textos) == 1 and "Revisão descartada" in textos[0]


def test_token_com_caracteres_especiais_codificado_na_url_nao_publica():
    jira = FakeJira()
    resultado = rodada_so_de_revisao(jira, config_teste(jira_token="a/b+c=d&segredo"), contexto(),
                                 saida_com_problema("?t=a%2Fb%2Bc%3Dd%26segredo"))
    assert resultado == "credencial"


def test_saida_normal_sem_credencial_continua_publicada():
    jira = FakeJira()
    resposta = saida([achado("medio", problema="usa Authorization: Bearer abc e o hash 0123456789abcdef"),
                      achado("baixo", problema="renomear segredo para senha")])
    assert rodada_so_de_revisao(jira, config_teste(), contexto(), resposta) == "ok"


def test_comentario_que_falha_com_grave_nao_transiciona():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    with pytest.raises(FalhaComentario):
        rodada_so_de_revisao(jira, config_teste(devolver=True), contexto(), saida([achado("grave")]))
    assert jira.transicionados == []


def test_aviso_de_credencial_que_falha_ao_comentar_levanta_falha():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    with pytest.raises(FalhaComentario):
        rodada_so_de_revisao(jira, config_teste(), contexto(), saida_com_problema(TOKEN_OAUTH))


@pytest.mark.parametrize("status", [503, 0])
def test_jira_fora_do_ar_ao_comentar_sobe_como_erro_jira(status):
    jira = FakeJira()
    jira.falhas_comentario = {0}
    jira.status_falha_comentario = status
    with pytest.raises(ErroJira) as erro:
        rodada_so_de_revisao(jira, config_teste(), contexto(), saida())
    assert erro.value.status == status


def test_segundo_comentario_com_jira_fora_do_ar_ainda_e_devolucao_falhou():
    jira = FakeJira()
    jira.erro_transicao = True
    jira.falhas_comentario = {1}
    jira.status_falha_comentario = 503
    assert rodada_so_de_revisao(jira, config_teste(), contexto(), saida([achado("grave")])) == "devolucao_falhou"
    assert len(jira.comentarios) == 1


def test_recusa_400_ao_comentar_continua_falha_de_comentario():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    jira.status_falha_comentario = 400
    with pytest.raises(FalhaComentario):
        rodada_so_de_revisao(jira, config_teste(), contexto(), saida())


def test_devolucao_acha_a_transicao_sem_diferenciar_maiusculas():
    assert STATUS_DEVOLUCAO == "Em Desenvolvimento"
    jira = FakeJira()
    jira.lista_transicoes = [{"id": "77", "to": {"name": "EM DESENVOLVIMENTO"}}]
    resposta = saida([achado("grave")])
    assert rodada_so_de_revisao(jira, config_teste(devolver=True, sombra=False), contexto(), resposta) == "devolvido"
    assert jira.transicionados == [("PROJ-1", "77")]


def test_projeto_software_comenta_sem_propriedade_e_sem_conferir_jsd_public():
    jira = FakeJira()
    jira.tipo_service_desk = False
    jira.publico = True
    assert rodada_so_de_revisao(jira, config_teste(), contexto(), saida()) == "ok"
    assert jira.excluidos == [] and jira.internos == [False]


def test_projeto_service_desk_continua_pedindo_comentario_interno():
    jira = FakeJira()
    rodada_so_de_revisao(jira, config_teste(), contexto(), saida())
    assert jira.internos == [True]


def _negritos(no):
    if isinstance(no, dict):
        if no.get("type") == "text" and {"type": "strong"} in no.get("marks", []):
            yield no["text"]
        for filho in no.get("content", []):
            yield from _negritos(filho)


def test_negrito_nao_comeca_nem_termina_com_espaco():
    resposta = saida([achado("grave"), achado("medio")], atende=False, fora_do_escopo=["x"])
    adf = montar_comentario(contexto(), resposta, DEVOLVE)
    negritos = list(_negritos(adf))
    assert "Atende ao chamado:" in negritos
    assert all(texto == texto.strip() for texto in negritos)
    assert "Atende ao chamado: não" in adf_para_texto(adf)


def test_publicar_revisao_nunca_transiciona():
    jira = FakeJira()
    config = config_teste(devolver=True)
    r = publicar_revisao(jira, config, contexto(), saida([achado(gravidade="grave")]), DEVOLVE)
    assert r == Resultado.GRAVE
    assert jira.transicionados == []
    assert DEVOLVE in textos_dos_comentarios(jira)[-1]


def test_publicar_revisao_sem_grave_e_ok_e_nao_mostra_o_aviso():
    jira = FakeJira()
    assert publicar_revisao(jira, config_teste(), contexto(), saida(), "AVISO-X") == Resultado.OK
    assert "AVISO-X" not in textos_dos_comentarios(jira)[-1]


def test_com_outras_etapas_na_rodada_a_revisao_diz_que_decide_no_fim():
    jira = FakeJira()
    aviso = decisao.aviso_de_devolucao(config_teste(devolver=True), decide_agora=False)
    publicar_revisao(jira, config_teste(devolver=True), contexto(), saida([achado(gravidade="grave")]), aviso)
    assert decisao.MSG_DECISAO_NO_FIM in textos_dos_comentarios(jira)[-1]
    assert jira.transicionados == []


def test_na_sombra_nao_promete_devolucao_mesmo_com_outras_etapas():
    jira = FakeJira()
    aviso = decisao.aviso_de_devolucao(config_teste(devolver=True, sombra=True), decide_agora=False)
    publicar_revisao(jira, config_teste(), contexto(sombra=True), saida([achado(gravidade="grave")]), aviso)
    texto = textos_dos_comentarios(jira)[-1]
    assert "Modo sombra: o chamado não foi devolvido." in texto and decisao.MSG_DECISAO_NO_FIM not in texto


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


def test_senha_com_aspas_e_barra_dentro_do_trace_json_so_avisa(tmp_path):
    trace = tmp_path / "trace.zip"
    with zipfile.ZipFile(trace, "w") as arquivo:
        arquivo.writestr("trace.trace", json.dumps({"method": "fill", "params": {"value": SENHA_COM_ESCAPE}}))
        arquivo.writestr("report.html", f"<span>{html.escape(SENHA_COM_ESCAPE)}</span>")
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_teste(qa_persona_senha=SENHA_COM_ESCAPE), contexto(), RELATORIO,
                                  comentario_qa(), [trace], False, completo=True, aviso_banco=None,
                                  pasta=tmp_path) == Resultado.CREDENCIAL
    assert jira.anexos == []


def test_senha_de_teste_vazia_e_ignorada():
    assert credencial_vazada({"resumo": "qualquer texto"}, {}, {"persona": ""}) is None


def test_credencial_comum_curta_continua_ignorada():
    assert credencial_vazada({"resumo": "senha abc12"}, {"token": "abc12"}) is None


def _arquivo(tmp_path, nome, tamanho=10):
    caminho = tmp_path / nome
    caminho.write_bytes(b"x" * tamanho)
    return caminho


def test_anexar_evidencias_anexa_com_o_tipo_certo(tmp_path):
    jira = FakeJira()
    caminhos = [_arquivo(tmp_path, "a.PNG"), _arquivo(tmp_path, "b.jpg"), _arquivo(tmp_path, "c.webm"),
                _arquivo(tmp_path, "d.zip"), _arquivo(tmp_path, "e.md")]
    assert anexar_evidencias(jira, "PROJ-1", caminhos, pasta=tmp_path) == []
    assert jira.anexos == [("PROJ-1", "a.PNG", "image/png", 10), ("PROJ-1", "b.jpg", "image/jpeg", 10),
                           ("PROJ-1", "c.webm", "video/webm", 10), ("PROJ-1", "d.zip", "application/zip", 10),
                           ("PROJ-1", "e.md", "text/markdown; charset=utf-8", 10)]


def test_evidencia_grande_nao_anexa_e_volta_na_lista(tmp_path):
    jira = FakeJira()
    grande = _arquivo(tmp_path, "video.webm", LIMITE_ANEXO_BYTES + 1)
    assert anexar_evidencias(jira, "PROJ-1", [grande], pasta=tmp_path) == ["video.webm"]
    assert jira.anexos == []


def test_sufixo_desconhecido_nao_anexa(tmp_path):
    jira = FakeJira()
    assert anexar_evidencias(jira, "PROJ-1", [_arquivo(tmp_path, "x.exe")], pasta=tmp_path) == ["x.exe"]
    assert jira.anexos == []


def test_separar_evidencias_divide_anexaveis_e_recusados(tmp_path):
    ok = _arquivo(tmp_path, "a.png")
    limite = _arquivo(tmp_path, "b.zip", LIMITE_ANEXO_BYTES)
    grande = _arquivo(tmp_path, "c.webm", LIMITE_ANEXO_BYTES + 1)
    exe = _arquivo(tmp_path, "d.exe")
    assert separar_evidencias([ok, limite, grande, exe], pasta=tmp_path) == ([ok, limite], ["c.webm", "d.exe"])


class _JiraQueRecusaArquivos(FakeJira):
    def __init__(self, *recusados, status=413):
        super().__init__()
        self.recusados = set(recusados)
        self.status = status

    def anexar_arquivo(self, chave, nome, dados, tipo):
        if nome in self.recusados:
            raise ErroJira(self.status, "anexo recusado")
        return super().anexar_arquivo(chave, nome, dados, tipo)


def test_evidencia_recusada_pelo_jira_volta_na_lista_e_as_outras_seguem(tmp_path):
    jira = _JiraQueRecusaArquivos("a.png")
    assert anexar_evidencias(jira, "PROJ-1", [_arquivo(tmp_path, "a.png"), _arquivo(tmp_path, "b.png")], pasta=tmp_path) == ["a.png"]
    assert jira.anexos == [("PROJ-1", "b.png", "image/png", 10)]


def test_jira_fora_do_ar_ao_anexar_evidencia_ainda_sobe(tmp_path):
    jira = _JiraQueRecusaArquivos("a.png", status=503)
    with pytest.raises(ErroJira):
        anexar_evidencias(jira, "PROJ-1", [_arquivo(tmp_path, "a.png")], pasta=tmp_path)


def test_evidencia_ausente_nao_derruba_a_separacao(tmp_path):
    ok = _arquivo(tmp_path, "a.png")
    assert separar_evidencias([tmp_path / "sumiu.png", ok], pasta=tmp_path) == ([ok], ["sumiu.png"])


def test_evidencia_ilegivel_na_leitura_volta_na_lista_e_segue(tmp_path):
    jira = FakeJira()
    ilegivel = tmp_path / "pasta.png"
    ilegivel.mkdir()
    ok = _arquivo(tmp_path, "b.png")
    assert anexar_evidencias(jira, "PROJ-1", [ilegivel, tmp_path / "sumiu.zip", ok], pasta=tmp_path) == ["sumiu.zip", "pasta.png"]
    assert jira.anexos == [("PROJ-1", "b.png", "image/png", 10)]


# ---------- publicar_teste_usuario ----------

RELATORIO = "# Teste de usuário — PROJ-1\n\nTudo certo.\n"


def comentario_qa(texto="Teste de usuário: aprovado."):
    return comentario_aviso(False, texto)


def config_qa(**campos):
    return config_teste(qa_persona_senha="persona-123", qa_admin_senha="admin-456", banco_senha="banco-789",
                        banco_leitura_senha="leitura-000", **campos)


def test_teste_aprovado_anexa_relatorio_e_evidencias_e_comenta(tmp_path):
    jira = FakeJira()
    print_ = _arquivo(tmp_path, "falhou.png")
    resultado = publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [print_], False,
                                       completo=True, aviso_banco=None, pasta=tmp_path)
    assert resultado == Resultado.TESTE_OK
    assert jira.anexos == [("PROJ-1", "falhou.png", "image/png", 10), ("PROJ-1", "relatorio-qa-PROJ-1.md", RELATORIO)]
    assert jira.eventos == ["anexo", "anexo", "comentario"]
    assert "Teste de usuário: aprovado." in textos_dos_comentarios(jira)[0]
    assert jira.transicionados == []


def test_evidencia_recusada_pelo_jira_nao_derruba_a_publicacao_e_vai_no_comentario(tmp_path):
    jira = _JiraQueRecusaArquivos("a.png", "c.webm")
    evidencias = [_arquivo(tmp_path, "a.png"), _arquivo(tmp_path, "b.png"), _arquivo(tmp_path, "c.webm")]
    resultado = publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), evidencias, False,
                                       completo=True, aviso_banco=None, pasta=tmp_path)
    assert resultado == Resultado.TESTE_OK
    assert [anexo[1] for anexo in jira.anexos] == ["b.png", "relatorio-qa-PROJ-1.md"]
    [texto] = textos_dos_comentarios(jira)
    assert "Teste de usuário: aprovado." in texto
    assert texto.index("aprovado") < texto.index("a.png, c.webm")
    assert "b.png" not in texto


def test_senha_no_nome_da_evidencia_so_avisa(tmp_path):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(),
                                  [_arquivo(tmp_path, "persona-123.png")], False, completo=True,
                                  aviso_banco=None, pasta=tmp_path) == Resultado.CREDENCIAL
    assert jira.anexos == []


def test_sem_evidencia_recusada_o_comentario_vai_como_veio(tmp_path):
    jira = FakeJira()
    publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, completo=True,
                           aviso_banco=None, pasta=tmp_path)
    assert textos_dos_comentarios(jira) == [adf_para_texto(comentario_qa())]


def test_evidencias_de_pastas_diferentes_com_o_mesmo_nome_nao_colidem(tmp_path):
    (tmp_path / "admin").mkdir()
    (tmp_path / "permissoes").mkdir()
    evidencias = [_arquivo(tmp_path / "admin", "x.png"), _arquivo(tmp_path / "permissoes", "x.png")]
    jira = FakeJira()
    publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), evidencias, False,
                           completo=True, aviso_banco=None, pasta=tmp_path)
    assert [anexo[1] for anexo in jira.anexos] == ["admin__x.png", "permissoes__x.png", "relatorio-qa-PROJ-1.md"]


def test_evidencia_fora_da_pasta_da_rodada_nem_e_lida_nem_anexada(tmp_path):
    rodada = tmp_path / "rodada"
    rodada.mkdir()
    fora = tmp_path / "segredo.md"
    fora.write_text("digitou persona-123", encoding="utf-8")
    ok = _arquivo(rodada, "a.png")
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(),
                                  [fora, rodada / ".." / "segredo.md", ok], False, completo=True, aviso_banco=None,
                                  pasta=rodada) == Resultado.TESTE_OK
    assert [anexo[1] for anexo in jira.anexos] == ["a.png", "relatorio-qa-PROJ-1.md"]


def test_recusadas_e_nao_anexadas_usam_o_nome_relativo_a_pasta(tmp_path):
    (tmp_path / "admin").mkdir()
    vazou = tmp_path / "admin" / "c.md"
    vazou.write_text("digitou persona-123", encoding="utf-8")
    grande = _arquivo(tmp_path / "admin", "v.webm", LIMITE_ANEXO_BYTES + 1)
    config = config_qa()
    assert evidencias_publicaveis([vazou, grande], config.credenciais(), config.credenciais_teste(),
                                  pasta=tmp_path) == ([], ["admin__v.webm", "admin__c.md"])
    jira = _JiraQueRecusaArquivos("admin__a.png")
    assert anexar_evidencias(jira, "PROJ-1", [_arquivo(tmp_path / "admin", "a.png")], pasta=tmp_path) ==         ["admin__a.png"]


@pytest.mark.parametrize("relativo, esperado", [
    ("admin/x.png", "admin__x.png"), ("admin\\x.png", "admin__x.png"), ("./x.png", "x.png"),
    ("admin//sub/./x.png", "admin__sub__x.png"), ("admin/../permissoes/x.png", "permissoes__x.png"),
])
def test_nome_da_evidencia_troca_a_barra_por_dois_sublinhados(relativo, esperado):
    assert nome_da_evidencia(relativo) == esperado


@pytest.mark.parametrize("devolver, sombra", [(True, False), (True, True), (False, False)])
def test_teste_que_reprova_publica_sem_transicionar(tmp_path, devolver, sombra):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(devolver=devolver), contexto(sombra=sombra), RELATORIO,
                                  comentario_qa(), [], True, completo=True, aviso_banco=None,
                                  pasta=tmp_path) == Resultado.TESTE_REPROVADO
    assert jira.transicionados == []
    assert len(jira.comentarios) == 1


def test_senha_da_persona_no_relatorio_so_avisa(tmp_path):
    jira = FakeJira()
    resultado = publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO + "login com persona-123\n",
                                       comentario_qa(), [_arquivo(tmp_path, "a.png")], True, completo=True, aviso_banco=None, pasta=tmp_path)
    assert resultado == Resultado.CREDENCIAL
    assert jira.anexos == [] and jira.transicionados == []
    [texto] = textos_dos_comentarios(jira)
    assert "senha da persona de teste" in texto and "persona-123" not in texto


def test_credencial_com_banco_nao_devolvido_poe_o_aviso_do_banco_no_comentario(tmp_path):
    jira = FakeJira()
    aviso = MSG_BANCO_NAO_DEVOLVIDO.format(master="206.1", atual="206.3")
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO + "persona-123", comentario_qa(), [],
                                  True, completo=True, aviso_banco=aviso, pasta=tmp_path) == Resultado.CREDENCIAL
    [texto] = textos_dos_comentarios(jira)
    assert "senha da persona de teste" in texto and "persona-123" not in texto
    assert texto.index("senha da persona de teste") < texto.index(aviso)
    assert jira.anexos == [] and jira.transicionados == []


def test_token_do_jira_no_comentario_so_avisa(tmp_path):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa("vi jira-segredo-456"),
                                  [], False, completo=True, aviso_banco=None, pasta=tmp_path) == Resultado.CREDENCIAL
    assert jira.anexos == []
    assert "jira-segredo-456" not in textos_dos_comentarios(jira)[0]


def test_senha_dentro_de_evidencia_de_texto_ou_zip_so_avisa(tmp_path):
    md = tmp_path / "passos.md"
    md.write_text("digitou admin-456", encoding="utf-8")
    trace = tmp_path / "trace.zip"
    with zipfile.ZipFile(trace, "w") as arquivo:
        arquivo.writestr("trace.trace", '{"method":"fill","params":{"value":"banco-789"}}')
    for evidencia in (md, trace):
        jira = FakeJira()
        assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [evidencia],
                                      False, completo=True, aviso_banco=None, pasta=tmp_path) == Resultado.CREDENCIAL
        assert jira.anexos == []


def test_comentario_do_teste_publico_sobe(tmp_path):
    jira = FakeJira()
    jira.publico = True
    with pytest.raises(ComentarioPublico):
        publicar_teste_usuario(jira, config_qa(devolver=True), contexto(), RELATORIO, comentario_qa(), [], True, completo=True, aviso_banco=None, pasta=tmp_path)
    assert jira.transicionados == []


def _zip_com_deflate_corrompido(caminho):
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as arquivo:
        arquivo.writestr("trace.trace", "x" * 5000)
    dados = bytearray(caminho.read_bytes())
    tamanho_nome, tamanho_extra = struct.unpack("<HH", dados[26:30])
    inicio = 30 + tamanho_nome + tamanho_extra
    dados[inicio:inicio + 4] = b"\xff\xff\xff\xff"  # BTYPE=11: bloco inválido, o zlib recusa
    caminho.write_bytes(bytes(dados))
    return caminho


def test_zip_com_deflate_corrompido_nao_derruba_e_nao_vai(tmp_path):
    corrompido = _zip_com_deflate_corrompido(tmp_path / "trace.zip")
    with pytest.raises(Exception) as erro, zipfile.ZipFile(corrompido) as arquivo:
        arquivo.read("trace.trace")
    assert not isinstance(erro.value, zipfile.BadZipFile)
    ok = _arquivo(tmp_path, "a.png")
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [corrompido, ok],
                                  False, completo=True, aviso_banco=None, pasta=tmp_path) == Resultado.TESTE_OK
    assert [anexo[1] for anexo in jira.anexos] == ["a.png", "relatorio-qa-PROJ-1.md"]


def test_md_ilegivel_nao_vai_sem_ser_conferido(tmp_path):
    ilegivel = tmp_path / "passos.md"
    ilegivel.mkdir()
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [ilegivel],
                                  False, completo=True, aviso_banco=None, pasta=tmp_path) == Resultado.TESTE_OK
    assert [anexo[1] for anexo in jira.anexos] == ["relatorio-qa-PROJ-1.md"]


def test_evidencias_publicaveis_lista_as_recusadas(tmp_path):
    config = config_qa()
    ok_png = _arquivo(tmp_path, "a.png")
    ok_md = tmp_path / "b.md"
    ok_md.write_text("passos sem senha", encoding="utf-8")
    vazou = tmp_path / "c.md"
    vazou.write_text("digitou persona-123", encoding="utf-8")
    ilegivel = tmp_path / "d.md"
    ilegivel.mkdir()
    corrompido = _zip_com_deflate_corrompido(tmp_path / "e.zip")
    grande = _arquivo(tmp_path, "f.webm", LIMITE_ANEXO_BYTES + 1)
    exe = _arquivo(tmp_path, "g.exe")
    caminhos = [ok_png, ok_md, vazou, ilegivel, corrompido, grande, exe, tmp_path / "sumiu.zip"]
    publicaveis, recusadas = evidencias_publicaveis(caminhos, config.credenciais(), config.credenciais_teste(),
                                                  pasta=tmp_path)
    assert publicaveis == [ok_png, ok_md]
    assert sorted(recusadas) == ["c.md", "d.md", "e.zip", "f.webm", "g.exe", "sumiu.zip"]


def test_zip_acima_do_limite_de_anexo_nem_e_aberto(tmp_path, monkeypatch):
    grande = tmp_path / "trace.zip"
    with zipfile.ZipFile(grande, "w") as arquivo:
        arquivo.writestr("trace.trace", "x" * 100)
    aberturas = []
    original = zipfile.ZipFile

    def zip_vigiado(*args, **kwargs):
        aberturas.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(publicador, "LIMITE_ANEXO_BYTES", 10)
    monkeypatch.setattr(publicador.zipfile, "ZipFile", zip_vigiado)
    assert evidencias_publicaveis([grande], {}, pasta=tmp_path) == ([], ["trace.zip"])
    jira = FakeJira()
    publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [grande], False, completo=True, aviso_banco=None, pasta=tmp_path)
    assert aberturas == []
    assert [anexo[1] for anexo in jira.anexos] == ["relatorio-qa-PROJ-1.md"]


def _vigiar_membros_lidos(monkeypatch):
    lidos = []
    original = zipfile.ZipFile.open

    def open_vigiado(self, nome, *args, **kwargs):
        lidos.append(getattr(nome, "filename", nome))
        return original(self, nome, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", open_vigiado)
    return lidos


def _trace_com_print_grande(caminho, senha):
    with zipfile.ZipFile(caminho, "w") as arquivo:
        arquivo.writestr("resources/tela.png", b"\x89PNG" + b"\0" * 2_000_000)
        arquivo.writestr("resources/tela.JPEG", b"\xff\xd8" + b"\0" * 1000)
        arquivo.writestr("video.webm", b"\x1a\x45" + b"\0" * 1000)
        arquivo.writestr("trace.trace", json.dumps({"method": "fill", "params": {"value": senha}}))
    return caminho


def test_senha_no_trace_e_achada_sem_ler_print_nem_video_do_zip(tmp_path, monkeypatch):
    trace = _trace_com_print_grande(tmp_path / "trace.zip", "persona-123")
    lidos = _vigiar_membros_lidos(monkeypatch)
    config = config_qa()
    assert evidencias_publicaveis([trace], config.credenciais(), config.credenciais_teste(),
                                  pasta=tmp_path) == ([], ["trace.zip"])
    assert lidos == ["trace.trace"]
    lidos.clear()
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config, contexto(), RELATORIO, comentario_qa(), [trace], False,
                                  completo=True, aviso_banco=None, pasta=tmp_path) == Resultado.CREDENCIAL
    assert lidos == ["trace.trace"]
    assert jira.anexos == []


def test_limite_do_zip_conta_tambem_os_prints(tmp_path, monkeypatch):
    trace = _trace_com_print_grande(tmp_path / "trace.zip", "sem-senha")
    lidos = _vigiar_membros_lidos(monkeypatch)
    monkeypatch.setattr(publicador, "LIMITE_ZIP_DESCOMPACTADO", 1_000_000)
    assert evidencias_publicaveis([trace], {}, pasta=tmp_path) == ([], ["trace.zip"])
    assert lidos == []


def test_zip_limpo_com_print_vai_sem_o_print_ser_lido(tmp_path, monkeypatch):
    trace = _trace_com_print_grande(tmp_path / "trace.zip", "sem-senha")
    lidos = _vigiar_membros_lidos(monkeypatch)
    config = config_qa()
    assert evidencias_publicaveis([trace], config.credenciais(), config.credenciais_teste(),
                                  pasta=tmp_path) == ([trace], [])
    assert lidos == ["trace.trace"]


def test_zip_bomb_com_tamanho_declarado_menor_que_o_conteudo_nao_vai(tmp_path):
    bomba = tmp_path / "trace.zip"
    with zipfile.ZipFile(bomba, "w", zipfile.ZIP_DEFLATED) as arquivo:
        arquivo.writestr("trace.trace", "x" * 5000)
    dados = bytearray(bomba.read_bytes())
    central = dados.index(b"PK\x01\x02")
    dados[22:26] = struct.pack("<I", 10)  # file_size no cabeçalho local
    dados[central + 24:central + 28] = struct.pack("<I", 10)  # e no diretório central
    bomba.write_bytes(bytes(dados))
    with zipfile.ZipFile(bomba) as arquivo:
        assert arquivo.getinfo("trace.trace").file_size == 10
    assert evidencias_publicaveis([bomba], {}, pasta=tmp_path) == ([], ["trace.zip"])


def test_zip_com_membro_do_meio_corrompido_nao_vai(tmp_path):
    corrompido = _zip_com_deflate_corrompido(tmp_path / "trace.zip")
    with zipfile.ZipFile(corrompido, "a") as arquivo:
        arquivo.writestr("depois.trace", "sem senha")
    assert evidencias_publicaveis([corrompido], {}, pasta=tmp_path) == ([], ["trace.zip"])


def test_senha_em_uma_de_duas_evidencias_descarta_a_publicacao(tmp_path):
    limpo = tmp_path / "a.zip"
    with zipfile.ZipFile(limpo, "w") as arquivo:
        arquivo.writestr("trace.trace", '{"method":"click"}')
    vazou = tmp_path / "b.zip"
    with zipfile.ZipFile(vazou, "w") as arquivo:
        arquivo.writestr("trace.trace", '{"method":"fill","params":{"value":"admin-456"}}')
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [limpo, vazou], False,
                                  completo=True, aviso_banco=None, pasta=tmp_path) == Resultado.CREDENCIAL
    assert jira.anexos == []
    [texto] = textos_dos_comentarios(jira)
    assert "admin-456" not in texto


def test_credencial_reportada_segue_a_ordem_das_credenciais(tmp_path):
    primeira = tmp_path / "a.md"
    primeira.write_text("digitou admin-456", encoding="utf-8")
    segunda = tmp_path / "b.md"
    segunda.write_text("digitou persona-123", encoding="utf-8")
    config = config_qa()
    jira = FakeJira()
    publicar_teste_usuario(jira, config, contexto(), RELATORIO, comentario_qa(), [primeira, segunda], False,
                           completo=True, aviso_banco=None, pasta=tmp_path)
    jira_invertido = FakeJira()
    publicar_teste_usuario(jira_invertido, config, contexto(), RELATORIO, comentario_qa(), [segunda, primeira],
                           False, completo=True, aviso_banco=None, pasta=tmp_path)
    assert textos_dos_comentarios(jira) == textos_dos_comentarios(jira_invertido)


def test_teste_incompleto_sem_devolucao_nao_e_ok(tmp_path):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False,
                                  completo=False, aviso_banco=None, pasta=tmp_path) == Resultado.TESTE_INCOMPLETO
    assert len(jira.comentarios) == 1 and jira.transicionados == []


def test_teste_incompleto_que_reprova_continua_reprovado(tmp_path):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(devolver=True), contexto(), RELATORIO, comentario_qa(), [], True,
                                  completo=False, aviso_banco=None, pasta=tmp_path) == Resultado.TESTE_REPROVADO


def test_completo_e_obrigatorio_e_so_por_nome(tmp_path):
    jira = FakeJira()
    with pytest.raises(TypeError):
        publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, aviso_banco=None, pasta=tmp_path)
    with pytest.raises(TypeError):
        publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, True,
                               aviso_banco=None, pasta=tmp_path)
    with pytest.raises(TypeError):
        publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, completo=True,
                               pasta=tmp_path)
    with pytest.raises(TypeError):
        publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, completo=True,
                               aviso_banco=None)
    assert jira.anexos == [] and jira.comentarios == []


def test_aplicar_verificacao_soma_os_custos_e_guarda_o_que_mudou():
    ctx = contexto(metricas=Metricas())
    verificacao = ResultadoVerificacao(saida(), Metricas(custo_usd=0.25, passos=3), SituacaoVerificacao.OK,
                                       descartados=2, rebaixados=1)
    ctx.aplicar_verificacao(Metricas(custo_usd=0.5, passos=8), verificacao)
    assert (ctx.metricas.custo_usd, ctx.metricas.passos) == (0.75, 11)
    assert (ctx.verificacao, ctx.descartados, ctx.rebaixados) == (SituacaoVerificacao.OK, 2, 1)

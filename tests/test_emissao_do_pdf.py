"""O PDF do cliente do gatilho ao anexo, pelo ciclo do serviço."""
import io
import os

import pytest
from pypdf import PdfReader

from conftest import (Banco, FakeJira, RedigirFalso, RepoTeste, RevisarFalso, VerificarFalso, achado, ciclo_de_teste,
                      config_teste, historico, saida_revisao, textos_dos_comentarios)
from revisor_ia.config import STATUS_PRODUCAO, STATUS_TESTE
from revisor_ia.erros import ComentarioPublico, FalhaComentario, FalhaRevisao, LimiteUso, TetoPassos
from revisor_ia.modelos import Metricas, RegistroRevisao
from revisor_ia.redator import Redacao
from revisor_ia.revisor import ResultadoRevisao
from revisor_ia.texto_do_cliente import TextoDoCliente

D1 = "2026-12-14T10:00:00.000-0300"
TEXTO = TextoDoCliente("Desconto na nota", ("O desconto aparece na nota.",), "Vendas › Notas", ())


class JiraPorStatus(FakeJira):
    """Responde à busca conforme o status procurado na JQL."""

    def __init__(self):
        super().__init__()
        self.tipo_service_desk = False
        self.em_teste, self.em_producao = [], []
        self.buscas = []

    def buscar(self, jql, campos):
        self.busca = self.em_producao if STATUS_PRODUCAO in jql else self.em_teste
        self.buscas.append(STATUS_PRODUCAO if STATUS_PRODUCAO in jql else STATUS_TESTE)
        return super().buscar(jql, campos)


class Cenario:
    def __init__(self, tmp_path):
        self.repo = RepoTeste(tmp_path)
        self.repo.branch("feature/PROJ-1")
        self.repo.escrever("src/NotaService.java", "class NotaService {}\n")
        self.repo.commit("PROJ-1")
        self.repo.master()
        self.jira, self.banco = JiraPorStatus(), Banco(":memory:")
        self.jira.em_producao = ["PROJ-1"]
        self.jira.historicos["PROJ-1"] = [{"created": D1, "items": [
            {"field": "status", "fromString": "Em Teste", "toString": STATUS_PRODUCAO}]}]
        self.worktree = str(tmp_path / "wt")
        self.revisar = RevisarFalso(ResultadoRevisao(saida_revisao(), Metricas()))

    def ciclo(self, redigir, **config):
        return ciclo_de_teste(config_teste(**{"pdf": True, **config}), self.banco, self.jira, self.repo.git,
                              self.revisar, VerificarFalso(), redigir=redigir, caminho_worktree=self.worktree,
                              arquivo_bloqueio=self.worktree + ".bloqueado", remover_orfaos=lambda: None)

    def gravados(self):
        return [tuple(linha) for linha in self.banco.con.execute("SELECT chave, resultado, custo_usd FROM pdfs")]


@pytest.fixture
def cenario(tmp_path):
    return Cenario(tmp_path)


def redigir_ok(cenario, texto=TEXTO):
    return RedigirFalso(Redacao(texto, Metricas(custo_usd=0.4)), cenario.worktree)


def test_ida_para_producao_anexa_o_pdf_e_comenta_uma_vez_so(cenario):
    redigir = redigir_ok(cenario)
    executor = cenario.ciclo(redigir)
    executor.executar()
    executor.executar()
    [(chave, nome, conteudo)] = cenario.jira.anexos
    assert (chave, nome) == ("PROJ-1", "alteracoes-PROJ-1.pdf")
    pagina = PdfReader(io.BytesIO(conteudo)).pages[0].extract_text()
    assert "O desconto aparece na nota." in pagina and "14/12/2026" in pagina
    assert cenario.gravados() == [("PROJ-1", "ok", 0.4)]
    assert cenario.jira.eventos == ["anexo", "comentario"]
    assert cenario.jira.transicionados == [] and cenario.revisar.prompts == []


def test_redator_recebe_o_diff_e_le_a_worktree_com_a_config_do_master(cenario):
    redigir = redigir_ok(cenario)
    cenario.ciclo(redigir).executar()
    [(prompt, nome)] = redigir.pedidos
    assert "class NotaService" in prompt and "Descrição de PROJ-1" in prompt
    assert nome.startswith("revisor-agente-pdf-proj-1-") and redigir.worktree_existia == [True]


def test_desligado_nem_procura_a_ida_para_producao(cenario):
    redigir = redigir_ok(cenario)
    cenario.ciclo(redigir, pdf=False).executar()
    assert cenario.jira.buscas == [STATUS_TESTE] and redigir.pedidos == [] and cenario.jira.anexos == []


def test_projeto_service_desk_nao_recebe_pdf_nem_gasta_cota(cenario, caplog):
    cenario.jira.tipo_service_desk = True
    redigir = redigir_ok(cenario)
    cenario.ciclo(redigir).executar()
    assert redigir.pedidos == [] and cenario.jira.anexos == [] and cenario.gravados() == []
    assert any("service desk" in mensagem for mensagem in caplog.messages)


def test_revisoes_saem_antes_dos_pdfs(cenario):
    cenario.jira.em_teste = ["PROJ-1"]
    cenario.jira.historicos["PROJ-1"] = historico("2026-12-14T09:00:00.000-0300") + cenario.jira.historicos["PROJ-1"]
    cenario.ciclo(redigir_ok(cenario)).executar()
    assert cenario.jira.eventos == ["anexo", "comentario", "anexo", "comentario"]
    revisao, cliente = [nome for _, nome, _ in cenario.jira.anexos]
    assert revisao.startswith("revisao-ia-PROJ-1-") and revisao.endswith(".pdf")
    assert cliente == "alteracoes-PROJ-1.pdf"
    assert cenario.banco.ja_revisado("PROJ-1", "2026-12-14T09:00:00.000-0300")


def test_sombra_anexa_com_a_marca_de_teste(cenario):
    cenario.ciclo(redigir_ok(cenario), sombra=True).executar()
    assert cenario.jira.anexos[0][1] == "teste-alteracoes-PROJ-1.pdf"


def test_branch_ja_mesclada_usa_o_diff_do_merge(cenario):
    cenario.repo.mesclar("feature/PROJ-1")
    redigir = redigir_ok(cenario)
    cenario.ciclo(redigir).executar()
    assert "class NotaService" in redigir.pedidos[0][0] and cenario.gravados() == [("PROJ-1", "ok", 0.4)]


def test_diff_vazio_avisa_e_nao_chama_o_claude(cenario):
    cenario.repo.branch("feature/PROJ-2")
    cenario.repo.master()
    cenario.jira.em_producao = ["PROJ-2"]
    cenario.jira.historicos["PROJ-2"] = cenario.jira.historicos["PROJ-1"]
    redigir = redigir_ok(cenario)
    cenario.ciclo(redigir).executar()
    [aviso] = textos_dos_comentarios(cenario.jira)
    assert "PDF das alterações não gerado" in aviso and "sem diferença" in aviso
    assert redigir.pedidos == [] and cenario.gravados() == [("PROJ-2", "diff_vazio", 0.0)]


def test_sem_branch_avisa_sobre_o_pdf_e_nao_sobre_a_revisao(cenario):
    cenario.jira.em_producao = ["PROJ-9"]
    cenario.jira.historicos["PROJ-9"] = cenario.jira.historicos["PROJ-1"]
    cenario.ciclo(redigir_ok(cenario)).executar()
    [aviso] = textos_dos_comentarios(cenario.jira)
    assert "branch não encontrada" in aviso and "Revisão não rodou" not in aviso
    assert cenario.gravados() == [("PROJ-9", "sem_branch", 0.0)]


def test_branch_ambigua_diz_quais_sao(cenario):
    cenario.repo.branch("bugfix/PROJ-1-outra")
    cenario.repo.escrever("src/C.java", "class C {}\n")
    cenario.repo.commit("outra")
    cenario.repo.master()
    cenario.ciclo(redigir_ok(cenario)).executar()
    [aviso] = textos_dos_comentarios(cenario.jira)
    assert "bugfix/PROJ-1-outra" in aviso and cenario.gravados() == [("PROJ-1", "branch_ambigua", 0.0)]


@pytest.mark.parametrize("frase, resultado", [("Mudou o NotaService", "texto_barrado"),
                                              ("Veja jira-segredo-456", "credencial")])
def test_texto_barrado_nao_anexa_avisa_sem_repetir_o_trecho_e_grava_o_custo(cenario, frase, resultado):
    texto = TextoDoCliente("Título", (frase,), "Vendas", ())
    cenario.ciclo(redigir_ok(cenario, texto)).executar()
    [aviso] = textos_dos_comentarios(cenario.jira)
    assert cenario.jira.anexos == [] and cenario.gravados() == [("PROJ-1", resultado, 0.4)]
    assert "PDF das alterações não gerado" in aviso
    assert "NotaService" not in aviso and "jira-segredo-456" not in aviso


def test_trecho_barrado_vai_para_o_log_e_a_credencial_nao(cenario, caplog):
    cenario.ciclo(redigir_ok(cenario, TextoDoCliente("T", ("Mudou o NotaService",), "V", ()))).executar()
    assert any("NotaService" in mensagem for mensagem in caplog.messages)
    caplog.clear()
    cenario.banco.con.execute("DELETE FROM pdfs")
    cenario.ciclo(redigir_ok(cenario, TextoDoCliente("T", ("Veja jira-segredo-456",), "V", ()))).executar()
    assert any("token do Jira" in mensagem for mensagem in caplog.messages) and "jira-segredo-456" not in caplog.text


@pytest.mark.parametrize("erro, resultado", [(FalhaRevisao("quebrou", Metricas(custo_usd=0.3)), "falha"),
                                             (TetoPassos(Metricas(custo_usd=0.3)), "teto_passos")])
def test_agente_que_nao_conclui_avisa_e_grava_o_custo(cenario, erro, resultado):
    cenario.ciclo(RedigirFalso(erro)).executar()
    assert cenario.gravados() == [("PROJ-1", resultado, 0.3)] and len(cenario.jira.comentarios) == 1


def test_limite_de_uso_interrompe_o_ciclo_registra_e_nao_marca_o_pdf(cenario):
    with pytest.raises(LimiteUso):
        cenario.ciclo(RedigirFalso(LimiteUso("cheio"))).executar()
    assert cenario.gravados() == [] and cenario.banco.ultimo_ciclo_ok() is None
    assert [linha["chave"] for linha in cenario.banco.con.execute("SELECT chave FROM limites")] == ["PROJ-1"]


def test_anexo_recusado_desiste_na_terceira_vez_e_avisa_do_pdf(cenario):
    cenario.jira.falha_anexo = 413
    executor = cenario.ciclo(redigir_ok(cenario))
    for _ in range(3):
        with pytest.raises(FalhaComentario):
            executor.executar()
    executor.executar()
    assert cenario.gravados() == [("PROJ-1", "erro_repetido", 0.0)]
    [aviso] = textos_dos_comentarios(cenario.jira)
    assert "PDF das alterações não gerado: o mesmo erro se repetiu em 3 ciclos" in aviso


def test_aviso_que_sai_publico_bloqueia_o_servico(cenario, monkeypatch):
    respostas = iter([False, True])
    monkeypatch.setattr(cenario.jira, "service_desk", lambda projeto: next(respostas))
    cenario.jira.publico = True
    with pytest.raises(ComentarioPublico):
        cenario.ciclo(RedigirFalso(TetoPassos(Metricas()))).executar()
    assert os.path.exists(cenario.worktree + ".bloqueado")


UUID = "0a1b2c3d-1111-2222-3333-444455556666"
SEM_GRAVE, COM_GRAVE = "Resultado: sem achado grave", "Resultado: 1 achado(s) grave(s)"
SEM_REVISAO = "Resultado: sem revisão anterior"


def gravar_revisao(cenario, data, resultado, *achados):
    cenario.banco.registrar_revisao(RegistroRevisao("PROJ-1", data, resultado, "feature/PROJ-1", "c1", "m1",
                                                    "completa", saida_revisao(achados)))


def comentario_da_producao(cenario, **config):
    cenario.ciclo(redigir_ok(cenario), **config).executar()
    [texto] = textos_dos_comentarios(cenario.jira)
    return texto.splitlines()


@pytest.mark.parametrize("resultado, achados, frase", [("ok", [achado("medio")], SEM_GRAVE),
                                                       ("devolvido", [achado("grave")], COM_GRAVE)])
def test_comentario_da_producao_traz_o_resultado_da_ultima_revisao(cenario, resultado, achados, frase):
    gravar_revisao(cenario, "d0", "devolvido", achado("grave"), achado("grave"))
    gravar_revisao(cenario, "d1", resultado, *achados)
    assert comentario_da_producao(cenario) == [
        "Revisão IA · revisão completa", f"{frase} | feature/PROJ-1", "alteracoes-PROJ-1.pdf"]


def test_sem_revisao_gravada_o_comentario_da_producao_diz_isso(cenario):
    assert comentario_da_producao(cenario, sombra=True) == [
        "[revisão IA – teste] · revisão completa", f"{SEM_REVISAO} | feature/PROJ-1", "teste-alteracoes-PROJ-1.pdf"]


def test_comentario_da_producao_leva_o_cartao_do_pdf(cenario):
    cenario.jira.midia = UUID
    cenario.ciclo(redigir_ok(cenario)).executar()
    [(_, adf)] = cenario.jira.comentarios
    assert [bloco["type"] for bloco in adf["content"]] == ["heading", "paragraph", "mediaGroup"]
    assert adf["content"][-1]["content"][0]["attrs"]["id"] == UUID


def test_recusa_do_cartao_na_producao_reenvia_so_com_o_link(cenario):
    cenario.jira.midia, cenario.jira.falhas_comentario = UUID, {0}
    cenario.ciclo(redigir_ok(cenario)).executar()
    [(_, adf)] = cenario.jira.comentarios
    [no] = adf["content"][-1]["content"]
    assert no["text"] == "alteracoes-PROJ-1.pdf" and no["marks"][0]["type"] == "link"
    assert cenario.jira.chamadas_comentar == 2 and len(cenario.jira.anexos) == 1


@pytest.mark.parametrize("midia, status", [("", 400), (UUID, 400), (UUID, 200), (UUID, 503), (UUID, 0)])
def test_comentario_que_falha_nao_repete_o_pdf_nem_a_redacao(cenario, midia, status, caplog):
    cenario.jira.midia, cenario.jira.status_falha_comentario = midia, status
    cenario.jira.falhas_comentario = {0, 1}
    redigir = redigir_ok(cenario)
    executor = cenario.ciclo(redigir)
    executor.executar()
    executor.executar()
    assert len(cenario.jira.anexos) == 1 and len(redigir.pedidos) == 1 and cenario.jira.comentarios == []
    assert cenario.gravados() == [("PROJ-1", "ok", 0.4)] and cenario.banco.ultimo_ciclo_ok() is not None
    assert any("PROJ-1" in registro.getMessage() and registro.levelname == "WARNING" for registro in caplog.records)


def test_comentario_da_producao_que_sai_publico_e_excluido_e_bloqueia_o_servico(cenario, monkeypatch):
    respostas = iter([False, True])
    monkeypatch.setattr(cenario.jira, "service_desk", lambda projeto: next(respostas))
    cenario.jira.publico = True
    with pytest.raises(ComentarioPublico):
        cenario.ciclo(redigir_ok(cenario)).executar()
    assert os.path.exists(cenario.worktree + ".bloqueado") and cenario.jira.excluidos == [("PROJ-1", "0")]


def test_revisao_anterior_ilegivel_falha_antes_de_anexar(cenario):
    """Depois do anexo, a falha faria o ciclo seguinte anexar o PDF de novo."""
    gravar_revisao(cenario, "d1", "ok")
    cenario.banco.con.execute("UPDATE revisoes SET saida_json = '{'")
    with pytest.raises(ValueError):
        cenario.ciclo(redigir_ok(cenario)).executar()
    assert cenario.jira.anexos == []

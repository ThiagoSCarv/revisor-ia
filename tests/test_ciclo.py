import json
import os

import pytest

from conftest import Banco, FakeJira, RepoTeste, RevisarFalso, VerificarFalso, achado, ciclo_de_teste, config_teste, \
    historico, saida, saida_revisao, textos_dos_comentarios
from revisor_ia.dominio import SaidaRevisao
from revisor_ia.modelos import Metricas
from revisor_ia.erros import (ComentarioPublico, ErroJira, FalhaComentario, FalhaRevisao, LimiteUso, TetoPassos,
                              erro_do_jira)
from revisor_ia.revisor import ResultadoRevisao
from revisor_ia.trava import trava
from revisor_ia.verificador import ResultadoVerificacao

D1 = "2026-12-14T10:00:00.000-0300"
D2 = "2026-12-14T11:00:00.000-0300"


@pytest.fixture
def cenario(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-1")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("PROJ-1")
    repo.master()
    jira = FakeJira()
    jira.busca = ["PROJ-1"]
    jira.historicos["PROJ-1"] = historico(D1)
    return repo, jira, Banco(":memory:"), str(tmp_path / "wt")


def ciclo(cenario, revisar, verificar=None, agora=None, remover_orfaos=lambda: None, **config):
    repo, jira, banco, caminho = cenario
    extra = {"agora": agora} if agora else {}
    return ciclo_de_teste(config_teste(**config), banco, jira, repo.git, revisar, verificar or VerificarFalso(),
                          caminho_worktree=caminho, arquivo_bloqueio=caminho + ".bloqueado",
                          remover_orfaos=remover_orfaos, **extra)


def resultado_ok(resposta=None):
    return ResultadoRevisao(SaidaRevisao.de_dict(resposta or saida([achado("medio", problema="borda")])),
                            Metricas(custo_usd=0.5, passos=8))


def test_inativo_nao_faz_nada(cenario):
    _, jira, banco, _ = cenario
    ciclo(cenario, RevisarFalso(resultado_ok()), ativo=False).executar()
    assert jira.comentarios == [] and banco.ultimo_ciclo_ok() is None


def test_revisao_ok_comenta_registra_e_nao_repete(cenario):
    _, jira, banco, caminho = cenario
    revisar = RevisarFalso(resultado_ok(), caminho)
    executor = ciclo(cenario, revisar)
    executor.executar()
    executor.executar()
    assert len(revisar.prompts) == 1 and revisar.worktree_existia == [True]
    assert len(jira.comentarios) == 1 and len(jira.anexos) == 1 and "borda" in jira.anexos[0][2]
    assert jira.anexos[0][1] == f"revisao-ia-PROJ-1-{banco.ultima_revisao_base('PROJ-1').commit[:10]}.md"
    assert banco.ja_revisado("PROJ-1", D1) and banco.ultimo_ciclo_ok() is not None
    assert banco.ultima_revisao_base("PROJ-1").resultado == "ok"


def test_erro_do_jira_nao_avanca_a_janela(cenario):
    _, jira, banco, _ = cenario
    jira.erro_busca = True
    with pytest.raises(ErroJira):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert banco.ultimo_ciclo_ok() is None
    assert banco.con.execute("SELECT ok FROM ciclos").fetchall()[0]["ok"] == 0


def test_limite_de_uso_nao_marca_nao_comenta_e_falha_o_ciclo(cenario):
    _, jira, banco, _ = cenario
    with pytest.raises(LimiteUso):
        ciclo(cenario, RevisarFalso(LimiteUso("usage limit reached"))).executar()
    assert not banco.ja_revisado("PROJ-1", D1) and jira.comentarios == []
    assert banco.con.execute("SELECT COUNT(*) FROM limites").fetchone()[0] == 1
    assert banco.ultimo_ciclo_ok() is None


def test_branch_nao_encontrada_comenta_e_marca(cenario):
    _, jira, banco, _ = cenario
    jira.busca = ["PROJ-2"]
    jira.historicos["PROJ-2"] = historico(D1)
    revisar = RevisarFalso(resultado_ok())
    ciclo(cenario, revisar).executar()
    assert "branch não encontrada" in textos_dos_comentarios(jira)[0]
    assert banco.ja_revisado("PROJ-2", D1) and revisar.prompts == []


def test_branch_ambigua_comenta_e_registra_sem_devolver(cenario):
    repo, jira, banco, _ = cenario
    repo.branch("bugfix/PROJ-1-outra")
    repo.escrever("src/C.java", "class C {}\n")
    repo.commit("outra")
    repo.master()
    revisar = RevisarFalso(resultado_ok())
    ciclo(cenario, revisar).executar()
    texto = textos_dos_comentarios(jira)[0]
    assert "mais de uma branch aberta" in texto
    assert "feature/PROJ-1" in texto and "bugfix/PROJ-1-outra" in texto
    assert banco.con.execute("SELECT resultado FROM revisoes").fetchone()[0] == "branch_ambigua"
    assert jira.transicionados == [] and revisar.prompts == []


def test_diff_so_com_lock_nao_chama_o_claude(cenario):
    repo, jira, banco, _ = cenario
    repo.branch("feature/PROJ-3")
    repo.escrever("package-lock.json", "{}\n")
    repo.commit("lock")
    repo.master()
    jira.busca = ["PROJ-3"]
    jira.historicos["PROJ-3"] = historico(D1)
    revisar = RevisarFalso(resultado_ok())
    ciclo(cenario, revisar).executar()
    texto = textos_dos_comentarios(jira)[0]
    assert "diff vazio" in texto and "package-lock.json" in texto and revisar.prompts == []


def test_retrabalho_sem_mudanca_repete_sem_chamar_o_claude(cenario):
    _, jira, banco, _ = cenario
    revisar = RevisarFalso(resultado_ok())
    executor = ciclo(cenario, revisar)
    executor.executar()
    jira.historicos["PROJ-1"] = historico(D1, D2)
    executor.executar()
    assert len(revisar.prompts) == 1
    textos = textos_dos_comentarios(jira)
    assert len(textos) == 2 and "Nada mudou desde a revisão anterior" in textos[1]
    assert len(jira.anexos) == 2 and "borda" in jira.anexos[1][2]


def test_retrabalho_com_mudanca_e_incremental(cenario):
    repo, jira, banco, _ = cenario
    revisar = RevisarFalso(resultado_ok())
    executor = ciclo(cenario, revisar)
    executor.executar()
    repo.ir("feature/PROJ-1")
    repo.escrever("src/C.java", "class C {}\n")
    repo.commit("correção")
    repo.master()
    jira.historicos["PROJ-1"] = historico(D1, D2)
    executor.executar()
    assert "INCREMENTAL" in revisar.prompts[1] and "class C" in revisar.prompts[1]
    assert "revisão incremental desde" in textos_dos_comentarios(jira)[1]


def test_teto_de_passos_comenta_e_nao_serve_de_base(cenario):
    _, jira, banco, _ = cenario
    ciclo(cenario, RevisarFalso(TetoPassos(Metricas(passos=40, custo_usd=2.0)))).executar()
    assert "teto de passos" in textos_dos_comentarios(jira)[0]
    assert banco.ja_revisado("PROJ-1", D1) and banco.ultima_revisao_base("PROJ-1") is None


def test_falha_ao_comentar_nao_marca(cenario):
    _, jira, banco, _ = cenario
    jira.falhas_comentario = {0}
    with pytest.raises(FalhaComentario):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert not banco.ja_revisado("PROJ-1", D1)


def test_comentario_publico_bloqueia_o_servico_ate_apagarem_a_trava(cenario):
    _, jira, banco, caminho = cenario
    jira.publico = True
    revisar = RevisarFalso(resultado_ok())
    executor = ciclo(cenario, revisar)
    with pytest.raises(ComentarioPublico):
        executor.executar()
    assert os.path.exists(caminho + ".bloqueado")
    assert "PROJ-1" in open(caminho + ".bloqueado", encoding="utf-8").read()
    assert not banco.ja_revisado("PROJ-1", D1) and banco.ultimo_ciclo_ok() is None
    executor.executar()
    assert jira.chamadas_comentar == 1 and len(revisar.prompts) == 1
    os.remove(caminho + ".bloqueado")
    jira.publico = False
    executor.executar()
    assert banco.ja_revisado("PROJ-1", D1)


def test_comentario_publico_para_o_ciclo_antes_do_proximo_chamado(cenario):
    _, jira, _, _ = cenario
    jira.busca = ["PROJ-1", "PROJ-2"]
    jira.historicos["PROJ-2"] = historico(D2)
    jira.publico = True
    with pytest.raises(ComentarioPublico):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert jira.chamadas_comentar == 1


def test_aviso_de_erro_repetido_publico_bloqueia_o_servico(cenario):
    _, jira, _, caminho = cenario
    jira.falhas_comentario = {0, 1, 2}
    jira.publico = True
    executor = ciclo(cenario, RevisarFalso(resultado_ok()))
    for _ in range(2):
        with pytest.raises(FalhaComentario):
            executor.executar()
    with pytest.raises(ComentarioPublico):
        executor.executar()
    assert os.path.exists(caminho + ".bloqueado")


def test_saida_com_credencial_nao_e_gravada(cenario):
    _, jira, banco, _ = cenario
    ciclo(cenario, RevisarFalso(resultado_ok(saida(resumo="oauth-segredo-123")))).executar()
    linha = banco.con.execute("SELECT resultado, saida_json FROM revisoes").fetchone()
    assert (linha["resultado"], linha["saida_json"]) == ("credencial", None)


def test_revisao_sem_lista_de_impacto_nem_aviso_no_comentario(cenario):
    _, jira, _, _ = cenario
    revisar = RevisarFalso(resultado_ok())
    ciclo(cenario, revisar).executar()
    assert len(revisar.prompts) == 1 and "<impacto>" not in revisar.prompts[0]
    assert "impacto" not in textos_dos_comentarios(jira)[0]


def test_verificacao_que_refuta_o_grave_nao_devolve(cenario):
    _, jira, banco, _ = cenario
    com_grave = saida([achado("grave", problema="falso grave")])
    verificar = VerificarFalso(ResultadoVerificacao(saida_revisao(), Metricas(custo_usd=0.25), "ok", descartados=1))
    ciclo(cenario, RevisarFalso(resultado_ok(com_grave)), verificar=verificar).executar()
    assert verificar.saidas_recebidas == [SaidaRevisao.de_dict(com_grave)]
    assert jira.transicionados == []
    texto = textos_dos_comentarios(jira)[0]
    assert "falso grave" not in texto and "1 achado(s) descartado(s)" in texto and "US$ 0.75" in texto
    assert banco.ultima_revisao_base("PROJ-1").resultado == "ok"


def test_trava_impede_segunda_execucao(tmp_path):
    caminho = str(tmp_path / "trava")
    with trava(caminho) as primeira:
        with trava(caminho) as segunda:
            assert (primeira, segunda) == (True, False)


def dois_chamados(cenario):
    repo, jira, banco, _ = cenario
    repo.branch("feature/PROJ-2")
    repo.escrever("src/D.java", "class D {}\n")
    repo.commit("PROJ-2")
    repo.master()
    jira.busca = ["PROJ-1", "PROJ-2"]
    jira.historicos["PROJ-2"] = historico(D1)


class RevisarQueQuebraNoPrimeiro(RevisarFalso):
    def __call__(self, config, prompt, nome):
        if "proj-1" in nome:
            self.prompts.append(prompt)
            raise RuntimeError("quebrou")
        return super().__call__(config, prompt, nome)


def test_erro_local_nao_trava_o_chamado_seguinte_mas_falha_o_ciclo(cenario):
    _, jira, banco, _ = cenario
    dois_chamados(cenario)
    revisar = RevisarQueQuebraNoPrimeiro(resultado_ok())
    with pytest.raises(RuntimeError, match="quebrou"):
        ciclo(cenario, revisar).executar()
    assert banco.ja_revisado("PROJ-2", D1) and not banco.ja_revisado("PROJ-1", D1)
    assert banco.ultimo_ciclo_ok() is None and banco.tentativas("PROJ-1", D1) == 1


def test_erro_do_git_num_chamado_nao_trava_o_seguinte(cenario, monkeypatch):
    from revisor_ia.preparador import Preparador
    from revisor_ia.git import ErroGit
    _, jira, banco, _ = cenario
    dois_chamados(cenario)
    original = Preparador.preparar

    def preparar(preparador, chave, anterior, *args, **opcoes):
        if chave == "PROJ-1":
            raise ErroGit("git quebrou")
        return original(preparador, chave, anterior, *args, **opcoes)

    monkeypatch.setattr(Preparador, "preparar", preparar)
    with pytest.raises(ErroGit):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert banco.ja_revisado("PROJ-2", D1) and not banco.ja_revisado("PROJ-1", D1)


def test_erro_do_docker_para_o_ciclo_inteiro(cenario):
    from revisor_ia.erros import ErroDocker
    _, jira, banco, _ = cenario
    dois_chamados(cenario)
    revisar = RevisarFalso(ErroDocker("daemon parado"))
    with pytest.raises(ErroDocker):
        ciclo(cenario, revisar).executar()
    assert len(revisar.prompts) == 1 and not banco.ja_revisado("PROJ-2", D1)
    assert banco.tentativas("PROJ-1", D1) == 0


def test_erro_5xx_do_jira_para_o_ciclo_inteiro(cenario):
    _, jira, banco, _ = cenario
    dois_chamados(cenario)
    jira.chamado = lambda chave: (_ for _ in ()).throw(erro_do_jira(503, "fora"))
    with pytest.raises(ErroJira):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert banco.tentativas("PROJ-1", D1) == 0 and not banco.ja_revisado("PROJ-2", D1)


def test_falha_repetida_para_de_gastar_cota_depois_de_tres_ciclos(cenario):
    _, jira, banco, _ = cenario
    jira.falhas_comentario = set(range(50))
    revisar = RevisarFalso(resultado_ok())
    executor = ciclo(cenario, revisar)
    for _ in range(3):
        with pytest.raises(FalhaComentario):
            executor.executar()
    assert len(revisar.prompts) == 3
    linha = banco.con.execute("SELECT resultado, saida_json FROM revisoes").fetchone()
    assert (linha["resultado"], linha["saida_json"]) == ("erro_repetido", None)
    executor.executar()
    assert len(revisar.prompts) == 3 and banco.ultima_revisao_base("PROJ-1") is None


def test_erro_repetido_avisa_no_chamado_quando_o_jira_deixa(cenario):
    _, jira, banco, _ = cenario
    executor = ciclo(cenario, RevisarFalso(resultado_ok()))
    jira.falhas_comentario = {0, 1}
    for _ in range(2):
        with pytest.raises(FalhaComentario):
            executor.executar()
    with pytest.raises(FalhaComentario):
        jira.falhas_comentario = {2}
        executor.executar()
    assert "o mesmo erro se repetiu em 3 ciclos" in textos_dos_comentarios(jira)[0]


def test_ciclo_bloqueado_nao_registra_ciclo_nem_remove_orfaos(cenario):
    _, jira, banco, caminho = cenario
    open(caminho + ".bloqueado", "w", encoding="utf-8").close()
    chamadas = []
    ciclo(cenario, RevisarFalso(resultado_ok()), remover_orfaos=lambda: chamadas.append(1)).executar()
    assert banco.con.execute("SELECT COUNT(*) FROM ciclos").fetchone()[0] == 0 and chamadas == []


def test_ciclo_ativo_remove_orfaos_antes_de_revisar(cenario):
    chamadas = []
    ciclo(cenario, RevisarFalso(resultado_ok()), remover_orfaos=lambda: chamadas.append(1)).executar()
    assert chamadas == [1]


def test_worktree_removida_depois_de_excecao_no_revisar(cenario):
    _, _, _, caminho = cenario
    with pytest.raises(RuntimeError):
        ciclo(cenario, RevisarFalso(RuntimeError("quebrou"), caminho)).executar()
    assert not os.path.exists(caminho)


def test_inicio_do_ciclo_e_tomado_antes_da_busca(cenario):
    from datetime import datetime, timezone
    _, _, banco, _ = cenario
    t1, t2 = datetime(2026, 12, 14, 13, 0, tzinfo=timezone.utc), datetime(2026, 12, 14, 13, 5, tzinfo=timezone.utc)
    horas = [t1, t2]
    ciclo(cenario, RevisarFalso(resultado_ok()), agora=lambda: horas.pop(0) if len(horas) > 1 else horas[0]).executar()
    assert banco.ultimo_ciclo_ok() == t1


def test_limite_de_uso_do_verificador_nao_marca_e_falha_o_ciclo(cenario):
    _, jira, banco, _ = cenario
    with pytest.raises(LimiteUso):
        ciclo(cenario, RevisarFalso(resultado_ok()), verificar=VerificarFalso(LimiteUso("limit reached"))).executar()
    assert not banco.ja_revisado("PROJ-1", D1) and jira.comentarios == []
    assert banco.con.execute("SELECT COUNT(*) FROM limites").fetchone()[0] == 1


def test_trava_e_liberada_depois_do_with(tmp_path):
    caminho = str(tmp_path / "trava")
    with trava(caminho) as primeira:
        assert primeira is True
    with trava(caminho) as segunda:
        assert segunda is True


def test_jira_fora_do_ar_ao_comentar_para_o_ciclo_sem_contar_tentativa(cenario):
    _, jira, banco, _ = cenario
    dois_chamados(cenario)
    jira.falhas_comentario = {0}
    jira.status_falha_comentario = 503
    with pytest.raises(ErroJira):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert banco.tentativas("PROJ-1", D1) == 0 and not banco.ja_revisado("PROJ-1", D1)
    assert not banco.ja_revisado("PROJ-2", D1) and jira.chamadas_comentar == 1
    assert banco.ultimo_ciclo_ok() is None


def test_comentario_publico_no_aviso_de_devolucao_falhou_bloqueia_e_marca_o_chamado(cenario):
    _, jira, banco, caminho = cenario
    jira.erro_transicao = True
    original = jira.comentar

    def comentar(chave, adf, interno=True):
        resposta = original(chave, adf, interno)
        jira.publico = True
        return resposta

    jira.comentar = comentar
    revisar = RevisarFalso(resultado_ok(saida([achado("grave", problema="quebra")])))
    executor = ciclo(cenario, revisar)
    with pytest.raises(ComentarioPublico):
        executor.executar()
    assert os.path.exists(caminho + ".bloqueado")
    assert banco.ja_revisado("PROJ-1", D1) and banco.ultima_revisao_base("PROJ-1").resultado == "devolucao_falhou"
    assert jira.chamadas_comentar == 2 and jira.excluidos == [("PROJ-1", "1")] and banco.ultimo_ciclo_ok() is None
    os.remove(caminho + ".bloqueado")
    jira.publico = False
    executor.executar()
    assert len(revisar.prompts) == 1 and jira.chamadas_comentar == 2


def test_janela_usa_o_horario_depois_do_fetch(cenario):
    from datetime import datetime, timedelta, timezone
    repo, jira, banco, _ = cenario
    t0 = datetime(2026, 12, 14, 13, 0, tzinfo=timezone.utc)
    banco.registrar_ciclo(t0, t0, True)
    relogio = [t0 + timedelta(minutes=5)]

    class GitLento:
        def __call__(self, *args):
            if args[0] == "fetch":
                relogio[0] += timedelta(minutes=20)
            return repo.git(*args)

        def __getattr__(self, nome):
            return getattr(repo.git, nome)

    executor = ciclo_de_teste(config_teste(), banco, jira, GitLento(), RevisarFalso(resultado_ok()), VerificarFalso(),
                              caminho_worktree=cenario[3], arquivo_bloqueio=cenario[3] + ".bloqueado",
                              remover_orfaos=lambda: None, agora=lambda: relogio[0])
    executor.executar()
    assert '"-30m"' in jira.ultima_jql


def test_ciclo_busca_so_as_chaves_do_filtro(cenario):
    _, jira, _, _ = cenario
    ciclo(cenario, RevisarFalso(resultado_ok()), so_chaves=("PROJ-1",)).executar()
    assert "AND key in (PROJ-1) ORDER BY" in jira.ultima_jql


def test_ciclo_busca_so_o_software_configurado(cenario):
    _, jira, _, _ = cenario
    ciclo(cenario, RevisarFalso(resultado_ok()), software="KDS Desktop").executar()
    assert '"Software" = "KDS Desktop"' in jira.ultima_jql


def linha_gravada(banco):
    [linha] = banco.con.execute("SELECT * FROM revisoes").fetchall()
    return {nome: linha[nome] for nome in ("chave", "data_transicao", "resultado", "branch", "commit_revisado",
                                           "merge_base", "modo", "saida_json", "custo_usd", "passos")}


def linha_esperada(repo, resultado, branch=None, **campos):
    preparada = {"branch": branch, "commit_revisado": repo.head(branch) if branch else None,
                 "merge_base": repo.head("master") if branch else None, "modo": "completa" if branch else None}
    return {"chave": "PROJ-1", "data_transicao": D1, "resultado": resultado, "saida_json": None, "custo_usd": 0.0,
            "passos": 0, **preparada, **campos}


def test_sem_branch_grava_a_linha_sem_preparo_e_comenta_o_texto_inteiro(cenario):
    repo, jira, banco, _ = cenario
    jira.busca = ["PROJ-2"]
    jira.historicos["PROJ-2"] = historico(D1)
    ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert textos_dos_comentarios(jira) == [
        "Revisão IA\nRevisão não rodou: branch não encontrada (feature/, bugfix/ ou hotfix/PROJ-2)."]
    assert linha_gravada(banco) == linha_esperada(repo, "sem_branch", chave="PROJ-2")


def test_branch_ambigua_grava_a_linha_sem_preparo_e_comenta_o_texto_inteiro(cenario):
    repo, jira, banco, _ = cenario
    repo.branch("hotfix/PROJ-1")
    repo.escrever("src/C.java", "class C {}\n")
    repo.commit("outra", data="2020-01-01T00:00:00")
    repo.master()
    ciclo(cenario, RevisarFalso(resultado_ok()), sombra=True).executar()
    assert textos_dos_comentarios(jira) == [
        "[revisão IA – teste]\nRevisão não rodou: mais de uma branch aberta com a chave do chamado (feature/PROJ-1, "
        "hotfix/PROJ-1). Deixe só uma (apague ou mescle as outras) e mova o chamado de novo para teste."]
    assert linha_gravada(banco) == linha_esperada(repo, "branch_ambigua")


def so_com_lock(repo):
    repo.ir("feature/PROJ-1")
    (repo.origem / "src/B.java").unlink()
    repo.escrever("package-lock.json", "{}\n")
    repo.corrigir_ultimo_commit()
    repo.master()


def test_diff_vazio_grava_a_linha_com_o_preparo_e_comenta_o_texto_inteiro(cenario):
    repo, jira, banco, _ = cenario
    so_com_lock(repo)
    ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert textos_dos_comentarios(jira) == [
        "Revisão IA\nRevisão não rodou: diff vazio. O diff só tinha arquivos que não entram na revisão: "
        "package-lock.json."]
    assert linha_gravada(banco) == linha_esperada(repo, "diff_vazio", "feature/PROJ-1")


def test_teto_de_passos_grava_as_metricas_e_comenta_o_texto_inteiro(cenario):
    repo, jira, banco, _ = cenario
    ciclo(cenario, RevisarFalso(TetoPassos(Metricas(passos=40, custo_usd=2.0)))).executar()
    assert textos_dos_comentarios(jira) == [
        "Revisão IA\nRevisão não concluiu: teto de passos atingido (40 passos, custo equivalente US$ 2.00)."]
    assert linha_gravada(banco) == linha_esperada(repo, "teto_passos", "feature/PROJ-1", custo_usd=2.0, passos=40)


def test_falha_do_agente_grava_as_metricas_comenta_e_registra_o_motivo_no_log(cenario, caplog):
    repo, jira, banco, _ = cenario
    ciclo(cenario, RevisarFalso(FalhaRevisao("código 1: quebrou", Metricas(passos=3, custo_usd=0.5)))).executar()
    assert textos_dos_comentarios(jira) == [
        "Revisão IA\nRevisão falhou: o agente não devolveu um resultado válido em 3 tentativas. O chamado segue sem "
        "revisão."]
    assert linha_gravada(banco) == linha_esperada(repo, "falha", "feature/PROJ-1", custo_usd=0.5, passos=3)
    assert "revisão de PROJ-1 falhou: código 1: quebrou" in caplog.messages


def test_erro_repetido_grava_a_linha_sem_preparo(cenario):
    repo, _, banco, _ = cenario
    executor = ciclo(cenario, RevisarFalso(RuntimeError("quebrou")))
    for _ in range(3):
        with pytest.raises(RuntimeError):
            executor.executar()
    assert linha_gravada(banco) == linha_esperada(repo, "erro_repetido")


def test_revisao_grava_a_soma_das_metricas_e_a_saida_da_verificacao(cenario):
    repo, _, banco, _ = cenario
    verificada = saida_revisao(resumo="verificada")
    verificar = VerificarFalso(ResultadoVerificacao(verificada, Metricas(custo_usd=0.25, passos=2), "ok"))
    ciclo(cenario, RevisarFalso(resultado_ok()), verificar=verificar).executar()
    linha = linha_gravada(banco)
    assert json.loads(linha.pop("saida_json")) == verificada.para_dict()
    esperada = linha_esperada(repo, "ok", "feature/PROJ-1", custo_usd=0.75, passos=10)
    esperada.pop("saida_json")
    assert linha == esperada


def test_comentario_leva_as_branches_ignoradas_e_os_arquivos_fora_do_corte(cenario):
    repo, jira, _, _ = cenario
    repo.branch("bugfix/PROJ-1")
    repo.escrever("src/V.java", "class V {}\n")
    repo.commit("velha")
    repo.master()
    repo.mesclar("bugfix/PROJ-1")
    repo.ir("feature/PROJ-1")
    repo.escrever("src/Z.java", "x" * 300_001)
    repo.commit("grande")
    repo.master()
    ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    texto = textos_dos_comentarios(jira)[0]
    assert "bugfix/PROJ-1" in texto and "1 arquivo(s)" in texto


def test_duas_falhas_locais_no_ciclo_relancam_a_primeira(cenario):
    _, jira, banco, _ = cenario
    dois_chamados(cenario)

    def chamado(chave):
        raise RuntimeError(f"quebrou {chave}")

    jira.chamado = chamado
    with pytest.raises(RuntimeError, match="^quebrou PROJ-1$"):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert (banco.tentativas("PROJ-1", D1), banco.tentativas("PROJ-2", D1)) == (1, 1)


def test_orfaos_saem_antes_do_horario_de_inicio(cenario):
    from datetime import datetime, timezone
    eventos = []

    def agora():
        eventos.append("agora")
        return datetime(2026, 12, 14, 13, 0, tzinfo=timezone.utc)

    ciclo(cenario, RevisarFalso(resultado_ok()), agora=agora,
          remover_orfaos=lambda: eventos.append("orfaos")).executar()
    assert eventos == ["orfaos", "agora", "agora", "agora"]


def test_bloqueio_que_nao_grava_vira_falha_local_e_segue_a_fila(cenario):
    _, jira, banco, caminho = cenario
    dois_chamados(cenario)
    jira.publico = True
    executor = ciclo_de_teste(config_teste(), banco, jira, cenario[0].git, RevisarFalso(resultado_ok()),
                              VerificarFalso(), caminho_worktree=caminho, remover_orfaos=lambda: None,
                              arquivo_bloqueio=caminho + ".nao-existe/BLOQUEADO")
    with pytest.raises(FileNotFoundError):
        executor.executar()
    assert (banco.tentativas("PROJ-1", D1), banco.tentativas("PROJ-2", D1)) == (1, 1)


@pytest.mark.parametrize("sombra, devolver, transicoes", [
    (True, True, []), (False, False, []), (False, True, [("PROJ-1", "31")])])
def test_grave_so_devolve_fora_da_sombra_e_com_a_devolucao_ligada(cenario, sombra, devolver, transicoes):
    _, jira, _, _ = cenario
    ciclo(cenario, RevisarFalso(resultado_ok(saida([achado("grave")]))), sombra=sombra, devolver=devolver).executar()
    assert jira.transicionados == transicoes
    assert textos_dos_comentarios(jira)[0].startswith("[revisão IA – teste]") is sombra


def test_arquivo_de_segredo_nao_chega_ao_agente(cenario):
    repo, _, _, caminho = cenario
    repo.ir("feature/PROJ-1")
    repo.escrever("config/app.properties", "senha=abc\n")
    repo.commit("segredo")
    repo.master()
    presentes = []

    class RevisarQueOlha(RevisarFalso):
        def __call__(self, config, prompt, nome):
            presentes.append(os.path.exists(os.path.join(caminho, "config/app.properties")))
            return super().__call__(config, prompt, nome)

    revisar = RevisarQueOlha(resultado_ok())
    ciclo(cenario, revisar, arquivos_segredo=("config/*.properties",)).executar()
    assert presentes == [False] and "senha=abc" not in revisar.prompts[0]


def test_aviso_recusado_deixa_o_chamado_na_fila(cenario):
    _, jira, banco, _ = cenario
    jira.falhas_comentario = {0}
    with pytest.raises(FalhaComentario):
        ciclo(cenario, RevisarFalso(TetoPassos(Metricas()))).executar()
    assert not banco.ja_revisado("PROJ-1", D1)


def test_nomes_dos_containers_levam_a_chave_e_o_da_verificacao_deriva_do_da_revisao(cenario):
    nomes = []

    class RevisarQueAnota(RevisarFalso):
        def __call__(self, config, prompt, nome):
            nomes.append(nome)
            return super().__call__(config, prompt, nome)

    class VerificarQueAnota(VerificarFalso):
        def __call__(self, config, chamado, preparo, saida, nome):
            nomes.append(nome)
            return super().__call__(config, chamado, preparo, saida, nome)

    ciclo(cenario, RevisarQueAnota(resultado_ok()), verificar=VerificarQueAnota()).executar()
    assert nomes[0].startswith("revisor-agente-proj-1-") and nomes[1] == f"{nomes[0]}-verificacao"

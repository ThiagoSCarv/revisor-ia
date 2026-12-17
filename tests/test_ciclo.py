import os
from datetime import UTC

import pytest
from conftest import (
    BancadaFalsa,
    FakeJira,
    RepoTeste,
    RevisarFalso,
    VerificarFalso,
    achado,
    config_qa,
    config_teste,
    historico,
    saida,
    textos_dos_comentarios,
)
from test_etapa_teste_usuario import BLOQUEANTE, montar_teste
from test_relatorio_qa import saida_teste

from revisor_ia import ciclo as ciclo_modulo
from revisor_ia.agente import ErroDocker, LimiteUso, TetoPassos
from revisor_ia.banco import Banco
from revisor_ia.ciclo import Ciclo, trava
from revisor_ia.constantes import Etapa, ResultadoTeste
from revisor_ia.decisao import MSG_DECISAO_NO_FIM
from revisor_ia.etapa_revisao import EtapaRevisao
from revisor_ia.etapa_teste_usuario import Destino, EtapaTesteUsuario, PublicacaoDoTeste
from revisor_ia.jira import ErroJira
from revisor_ia.modelos import Metricas
from revisor_ia.publicador import ComentarioPublico, FalhaComentario
from revisor_ia.revisor import RevisaoDoAgente
from revisor_ia.rodada import Veredito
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


def ciclo(cenario, revisar, verificar=None, agora=None, remover_orfaos=lambda: None, etapas=None,
          testar_usuario=None, devolver_pendentes=None, **config):
    repo, jira, banco, caminho = cenario
    configuracao = config_teste(**config)
    executores = {Etapa.REVISAO: EtapaRevisao(configuracao, banco, jira, repo.git, revisar,
                                              verificar or VerificarFalso(), caminho)}
    if testar_usuario is not None:
        executores[Etapa.TESTE_USUARIO] = testar_usuario
    extra = {"agora": agora} if agora else {}
    if devolver_pendentes is not None:
        extra["devolver_pendentes"] = devolver_pendentes
    if etapas is not None:
        extra["classificar"] = lambda *_: etapas
    return Ciclo(configuracao, banco, jira, repo.git, executores, arquivo_bloqueio=caminho + ".bloqueado",
                 remover_orfaos=remover_orfaos, **extra)


class EtapaTesteFalsa:
    """Etapa de teste de usuário de mentira: guarda a rodada que recebeu e devolve o veredito dado."""

    def __init__(self, reprova=False, completo=True, erro=None, gravado=None):
        self.reprova, self.completo, self.erro = reprova, completo, erro
        self.veredito_gravado = gravado
        self.rodadas = []

    def __call__(self, rodada):
        self.rodadas.append((rodada.decide_agora, list(rodada.vereditos)))
        if self.erro:
            raise self.erro
        resultado = ResultadoTeste.TESTE_REPROVADO if self.reprova else ResultadoTeste.TESTE_OK
        return Veredito(Etapa.TESTE_USUARIO, resultado, self.reprova, self.completo)

    def gravado(self, pendente):
        return self.veredito_gravado


def decisao_da_rodada(banco, chave="PROJ-1"):
    linha = banco.con.execute("SELECT decisao FROM rodadas WHERE chave = ?", (chave,)).fetchone()
    return linha and linha[0]


def resultado_ok(resposta=None):
    return RevisaoDoAgente(resposta or saida([achado("medio", problema="borda")]),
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
    assert banco.rodada_fechada("PROJ-1", D1) and banco.ultimo_ciclo_ok() is not None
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
    assert not banco.rodada_fechada("PROJ-1", D1) and jira.comentarios == []
    assert banco.con.execute("SELECT COUNT(*) FROM limites").fetchone()[0] == 1
    assert banco.ultimo_ciclo_ok() is None


def test_branch_nao_encontrada_comenta_e_marca(cenario):
    _, jira, banco, _ = cenario
    jira.busca = ["PROJ-2"]
    jira.historicos["PROJ-2"] = historico(D1)
    revisar = RevisarFalso(resultado_ok())
    ciclo(cenario, revisar).executar()
    assert "branch não encontrada" in textos_dos_comentarios(jira)[0]
    assert banco.rodada_fechada("PROJ-2", D1) and revisar.prompts == []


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
    assert decisao_da_rodada(banco) == "branch_ambigua"
    assert banco.con.execute("SELECT COUNT(*) FROM revisoes").fetchone()[0] == 0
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
    assert banco.rodada_fechada("PROJ-1", D1) and banco.ultima_revisao_base("PROJ-1") is None


def test_falha_ao_comentar_nao_marca(cenario):
    _, jira, banco, _ = cenario
    jira.falhas_comentario = {0}
    with pytest.raises(FalhaComentario):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert not banco.rodada_fechada("PROJ-1", D1)


def test_comentario_publico_bloqueia_o_servico_ate_apagarem_a_trava(cenario):
    _, jira, banco, caminho = cenario
    jira.publico = True
    revisar = RevisarFalso(resultado_ok())
    executor = ciclo(cenario, revisar)
    with pytest.raises(ComentarioPublico):
        executor.executar()
    assert os.path.exists(caminho + ".bloqueado")
    with open(caminho + ".bloqueado", encoding="utf-8") as arquivo:
        assert "PROJ-1" in arquivo.read()
    assert not banco.rodada_fechada("PROJ-1", D1) and banco.ultimo_ciclo_ok() is None
    executor.executar()
    assert jira.chamadas_comentar == 1 and len(revisar.prompts) == 1
    os.remove(caminho + ".bloqueado")
    jira.publico = False
    executor.executar()
    assert banco.rodada_fechada("PROJ-1", D1)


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
    verificar = VerificarFalso(ResultadoVerificacao(saida(), Metricas(custo_usd=0.25), "ok", descartados=1))
    ciclo(cenario, RevisarFalso(resultado_ok(com_grave)), verificar=verificar).executar()
    assert verificar.saidas_recebidas == [com_grave]
    assert jira.transicionados == []
    texto = textos_dos_comentarios(jira)[0]
    assert "falso grave" not in texto and "1 achado(s) descartado(s)" in texto and "US$ 0.75" in texto
    assert banco.ultima_revisao_base("PROJ-1").resultado == "ok"


def test_trava_impede_segunda_execucao(tmp_path):
    caminho = str(tmp_path / "trava")
    with trava(caminho) as primeira, trava(caminho) as segunda:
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
    assert banco.rodada_fechada("PROJ-2", D1) and not banco.rodada_fechada("PROJ-1", D1)
    assert banco.ultimo_ciclo_ok() is None and banco.tentativas("PROJ-1", D1) == 1


def test_erro_do_git_num_chamado_nao_trava_o_seguinte(cenario, monkeypatch):
    from revisor_ia import preparador
    _, jira, banco, _ = cenario
    dois_chamados(cenario)
    original = preparador.preparar

    def preparar(git, chave, anterior, *args, **opcoes):
        if chave == "PROJ-1":
            raise preparador.ErroGit("git quebrou")
        return original(git, chave, anterior, *args, **opcoes)

    monkeypatch.setattr(preparador, "preparar", preparar)
    with pytest.raises(preparador.ErroGit):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert banco.rodada_fechada("PROJ-2", D1) and not banco.rodada_fechada("PROJ-1", D1)


def test_erro_do_docker_para_o_ciclo_inteiro(cenario):
    _, jira, banco, _ = cenario
    dois_chamados(cenario)
    revisar = RevisarFalso(ErroDocker("daemon parado"))
    with pytest.raises(ErroDocker):
        ciclo(cenario, revisar).executar()
    assert len(revisar.prompts) == 1 and not banco.rodada_fechada("PROJ-2", D1)
    assert banco.tentativas("PROJ-1", D1) == 0


def test_erro_5xx_do_jira_para_o_ciclo_inteiro(cenario):
    _, jira, banco, _ = cenario
    dois_chamados(cenario)
    jira.chamado = lambda chave: (_ for _ in ()).throw(ErroJira(503, "fora"))
    with pytest.raises(ErroJira):
        ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert banco.tentativas("PROJ-1", D1) == 0 and not banco.rodada_fechada("PROJ-2", D1)


def test_falha_repetida_para_de_gastar_cota_depois_de_tres_ciclos(cenario):
    _, jira, banco, _ = cenario
    jira.falhas_comentario = set(range(50))
    revisar = RevisarFalso(resultado_ok())
    executor = ciclo(cenario, revisar)
    for _ in range(3):
        with pytest.raises(FalhaComentario):
            executor.executar()
    assert len(revisar.prompts) == 3
    assert decisao_da_rodada(banco) == "erro_repetido"
    assert banco.con.execute("SELECT COUNT(*) FROM revisoes").fetchone()[0] == 0
    executor.executar()
    assert len(revisar.prompts) == 3 and banco.ultima_revisao_base("PROJ-1") is None


def test_erro_repetido_avisa_no_chamado_quando_o_jira_deixa(cenario):
    _, jira, banco, _ = cenario
    executor = ciclo(cenario, RevisarFalso(resultado_ok()))
    jira.falhas_comentario = {0, 1}
    for _ in range(2):
        with pytest.raises(FalhaComentario):
            executor.executar()
    jira.falhas_comentario = {2}
    with pytest.raises(FalhaComentario):
        executor.executar()
    assert "o mesmo erro se repetiu em 3 ciclos" in textos_dos_comentarios(jira)[0]


def test_ciclo_bloqueado_nao_registra_ciclo_nem_remove_orfaos(cenario):
    _, jira, banco, caminho = cenario
    open(caminho + ".bloqueado", "w", encoding="utf-8").close()
    chamadas = []
    ciclo(cenario, RevisarFalso(resultado_ok()), remover_orfaos=lambda: chamadas.append(1)).executar()
    assert banco.con.execute("SELECT COUNT(*) FROM ciclos").fetchone()[0] == 0 and chamadas == []


def test_o_banco_pendente_so_e_devolvido_depois_de_remover_os_orfaos(cenario, monkeypatch):
    chamadas = []
    monkeypatch.setattr(ciclo_modulo.erp_qa, "limpar_sobras", lambda git: chamadas.append("sobras"))
    ciclo(cenario, RevisarFalso(resultado_ok()), remover_orfaos=lambda: chamadas.append("orfaos"),
          devolver_pendentes=lambda: chamadas.append("devolver")).executar()
    assert chamadas == ["orfaos", "sobras", "devolver"]


def test_ciclo_bloqueado_nao_devolve_o_banco_pendente(cenario):
    chamadas = []
    open(cenario[3] + ".bloqueado", "w", encoding="utf-8").close()
    ciclo(cenario, RevisarFalso(resultado_ok()), devolver_pendentes=lambda: chamadas.append(1)).executar()
    assert chamadas == []


def test_revisao_e_teste_de_verdade_devolvem_o_chamado_uma_vez(cenario, tmp_path, monkeypatch):
    repo, jira, banco, caminho = cenario
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    pasta = tmp_path / "base" / "trabalho" / "qa" / "proj-1-20261214100000" / "teste"
    (pasta / "admin").mkdir(parents=True)
    (pasta / "admin" / "erro.png").write_bytes(b"png")
    configuracao = config_qa()
    bancada = BancadaFalsa(montar_teste(pasta, saida_teste(achados=[BLOQUEANTE]), saida_teste()))
    executores = {
        Etapa.REVISAO: EtapaRevisao(configuracao, banco, jira, repo.git, RevisarFalso(resultado_ok()),
                                    VerificarFalso(), caminho),
        Etapa.TESTE_USUARIO: EtapaTesteUsuario(bancada, PublicacaoDoTeste(configuracao, Destino(jira, banco))),
    }
    Ciclo(configuracao, banco, jira, repo.git, executores, arquivo_bloqueio=caminho + ".bloqueado",
          remover_orfaos=lambda: None).executar()
    assert jira.transicionados == [("PROJ-1", "31")] and decisao_da_rodada(banco) == "devolvido"
    assert banco.teste_da_rodada("PROJ-1", D1) == "teste_reprovado"


def test_ciclo_ativo_remove_orfaos_antes_de_revisar(cenario):
    chamadas = []
    ciclo(cenario, RevisarFalso(resultado_ok()), remover_orfaos=lambda: chamadas.append(1)).executar()
    assert chamadas == [1]


def test_ciclo_ativo_limpa_a_worktree_do_erp_de_rodada_interrompida(cenario, tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    repo = cenario[0]
    sobra = tmp_path / "base" / "trabalho" / "qa" / "proj-1-20261214100000"
    repo.git("worktree", "add", "--detach", str(sobra / "erp"), repo.head("master"))
    ciclo(cenario, RevisarFalso(resultado_ok())).executar()
    assert not sobra.exists()
    assert str(sobra) not in repo.git("worktree", "list")


def test_worktree_removida_depois_de_excecao_no_revisar(cenario):
    _, _, _, caminho = cenario
    with pytest.raises(RuntimeError):
        ciclo(cenario, RevisarFalso(RuntimeError("quebrou"), caminho)).executar()
    assert not os.path.exists(caminho)


def test_inicio_do_ciclo_e_tomado_antes_da_busca(cenario):
    from datetime import datetime
    _, _, banco, _ = cenario
    t1, t2 = datetime(2026, 12, 14, 13, 0, tzinfo=UTC), datetime(2026, 12, 14, 13, 5, tzinfo=UTC)
    horas = [t1, t2]
    ciclo(cenario, RevisarFalso(resultado_ok()), agora=lambda: horas.pop(0) if len(horas) > 1 else horas[0]).executar()
    assert banco.ultimo_ciclo_ok() == t1


def test_limite_de_uso_do_verificador_nao_marca_e_falha_o_ciclo(cenario):
    _, jira, banco, _ = cenario
    with pytest.raises(LimiteUso):
        ciclo(cenario, RevisarFalso(resultado_ok()), verificar=VerificarFalso(LimiteUso("limit reached"))).executar()
    assert not banco.rodada_fechada("PROJ-1", D1) and jira.comentarios == []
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
    assert banco.tentativas("PROJ-1", D1) == 0 and not banco.rodada_fechada("PROJ-1", D1)
    assert not banco.rodada_fechada("PROJ-2", D1) and jira.chamadas_comentar == 1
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
    assert decisao_da_rodada(banco) == "devolucao_falhou" and banco.ultima_revisao_base("PROJ-1").resultado == "grave"
    assert jira.chamadas_comentar == 2 and jira.excluidos == [("PROJ-1", "1")] and banco.ultimo_ciclo_ok() is None
    os.remove(caminho + ".bloqueado")
    jira.publico = False
    executor.executar()
    assert len(revisar.prompts) == 1 and jira.chamadas_comentar == 2


def test_janela_usa_o_horario_depois_do_fetch(cenario):
    from datetime import datetime, timedelta
    repo, jira, banco, _ = cenario
    t0 = datetime(2026, 12, 14, 13, 0, tzinfo=UTC)
    banco.registrar_ciclo(t0, t0, True)
    relogio = [t0 + timedelta(minutes=5)]

    class GitLento:
        def __call__(self, *args):
            if args[0] == "fetch":
                relogio[0] += timedelta(minutes=20)
            return repo.git(*args)

        def __getattr__(self, nome):
            return getattr(repo.git, nome)

    git = GitLento()
    revisao = EtapaRevisao(config_teste(), banco, jira, git, RevisarFalso(resultado_ok()), VerificarFalso(),
                           cenario[3])
    executor = Ciclo(config_teste(), banco, jira, git, {Etapa.REVISAO: revisao},
                     arquivo_bloqueio=cenario[3] + ".bloqueado", remover_orfaos=lambda: None,
                     agora=lambda: relogio[0])
    executor.executar()
    assert '"-30m"' in jira.ultima_jql


def test_ciclo_busca_so_as_chaves_do_filtro(cenario):
    _, jira, _, _ = cenario
    ciclo(cenario, RevisarFalso(resultado_ok()), so_chaves=("PROJ-1",)).executar()
    assert "AND key in (PROJ-1) ORDER BY" in jira.ultima_jql


class MsvcrtFalso:
    LK_NBLCK = 2
    LK_UNLCK = 0

    def __init__(self):
        self.travados = set()
        self.chamadas = []

    def locking(self, fd, modo, tamanho):
        chave = os.fstat(fd).st_ino
        self.chamadas.append((modo, tamanho, os.lseek(fd, 0, os.SEEK_CUR)))
        if modo == self.LK_UNLCK:
            self.travados.discard(chave)
        elif chave in self.travados:
            raise PermissionError(13, "Permission denied")
        else:
            self.travados.add(chave)


def test_trava_segunda_vez_nao_obtem_no_windows(tmp_path, monkeypatch):
    falso = MsvcrtFalso()
    monkeypatch.setattr(ciclo_modulo, "msvcrt", falso)
    caminho = str(tmp_path / "trava")
    with (
        trava(caminho, ciclo_modulo.travar_msvcrt, ciclo_modulo.destravar_msvcrt) as primeira,
        trava(caminho, ciclo_modulo.travar_msvcrt, ciclo_modulo.destravar_msvcrt) as segunda,
    ):
        assert (primeira, segunda) == (True, False)
    with trava(caminho, ciclo_modulo.travar_msvcrt, ciclo_modulo.destravar_msvcrt) as terceira:
        assert terceira is True
    assert all(tamanho == 1 and posicao == 0 for _, tamanho, posicao in falso.chamadas)
    assert falso.travados == set()


def test_trava_escolhe_o_mecanismo_da_plataforma():
    if ciclo_modulo.fcntl is not None:
        assert ciclo_modulo.TRAVAR is ciclo_modulo.travar_fcntl
    else:
        assert ciclo_modulo.TRAVAR is ciclo_modulo.travar_msvcrt


def test_ciclo_sem_caminhos_usa_os_locais_da_base(monkeypatch, tmp_path):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path))
    revisao = EtapaRevisao(config_teste(), Banco(":memory:"), FakeJira(), None)
    executor = Ciclo(config_teste(), Banco(":memory:"), FakeJira(), None, {Etapa.REVISAO: revisao})
    assert revisao.caminho_worktree == os.path.join(str(tmp_path), "trabalho", "wt")
    assert executor.arquivo_bloqueio == os.path.join(str(tmp_path), "dados", "BLOQUEADO")


def test_ciclo_sem_base_usa_os_caminhos_do_container():
    revisao = EtapaRevisao(config_teste(), Banco(":memory:"), FakeJira(), None)
    executor = Ciclo(config_teste(), Banco(":memory:"), FakeJira(), None, {Etapa.REVISAO: revisao})
    assert (revisao.caminho_worktree, executor.arquivo_bloqueio) == ("/trabalho/wt", "/dados/BLOQUEADO")


def test_trava_no_windows_so_trata_contencao_como_nao_obtida(tmp_path, monkeypatch):
    class MsvcrtComErroDeDisco(MsvcrtFalso):
        def locking(self, fd, modo, tamanho):
            raise OSError(5, "Input/output error")

    monkeypatch.setattr(ciclo_modulo, "msvcrt", MsvcrtComErroDeDisco())
    with (
        pytest.raises(OSError, match="Input/output error"),
        trava(str(tmp_path / "trava"), ciclo_modulo.travar_msvcrt, ciclo_modulo.destravar_msvcrt),
    ):
        pass


# ---------- rodada com etapas independentes ----------

def test_rodada_so_de_teste_nao_revisa_e_decide_pelo_teste(cenario):
    _, jira, banco, _ = cenario
    revisar, testar = RevisarFalso(resultado_ok()), EtapaTesteFalsa(reprova=True)
    ciclo(cenario, revisar, etapas=(Etapa.TESTE_USUARIO,), testar_usuario=testar, devolver=True).executar()
    assert revisar.prompts == [] and testar.rodadas == [(True, [])]
    assert jira.transicionados == [("PROJ-1", "31")] and decisao_da_rodada(banco) == "devolvido"
    assert banco.con.execute("SELECT COUNT(*) FROM revisoes").fetchone()[0] == 0


def test_revisao_e_teste_grave_na_revisao_espera_o_teste_e_devolve_uma_vez(cenario):
    _, jira, banco, _ = cenario
    revisar = RevisarFalso(resultado_ok(saida([achado("grave", problema="perde dado")])))
    testar = EtapaTesteFalsa()
    ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO), testar_usuario=testar,
          devolver=True).executar()
    [(decide_agora, anteriores)] = testar.rodadas
    assert decide_agora is False and [v.etapa for v in anteriores] == [Etapa.REVISAO] and anteriores[0].reprova
    textos = textos_dos_comentarios(jira)
    assert MSG_DECISAO_NO_FIM in textos[0] and "reprovado por revisão de código" in textos[-1]
    assert jira.transicionados == [("PROJ-1", "31")] and decisao_da_rodada(banco) == "devolvido"
    assert banco.ultima_revisao_base("PROJ-1").resultado == "grave"


def test_teste_que_falha_deixa_a_rodada_aberta_e_a_revisao_nao_roda_de_novo(cenario):
    _, jira, banco, _ = cenario
    revisar = RevisarFalso(resultado_ok())
    testar = EtapaTesteFalsa(erro=RuntimeError("ERP não subiu"))
    executor = ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO), testar_usuario=testar)
    with pytest.raises(RuntimeError):
        executor.executar()
    assert not banco.rodada_fechada("PROJ-1", D1) and banco.tentativas("PROJ-1", D1) == 1
    testar.erro = None
    executor.executar()
    assert len(revisar.prompts) == 1 and len(testar.rodadas) == 2
    assert decisao_da_rodada(banco) == "ok" and len(jira.comentarios) == 1


def _desistir(cenario, revisar, **config):
    etapa = EtapaTesteFalsa(erro=RuntimeError("host 10.0.0.1 recusou"))
    executor = ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO), testar_usuario=etapa, **config)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            executor.executar()
    return executor


def test_teste_que_nunca_termina_com_grave_na_revisao_devolve_na_ultima_tentativa(cenario):
    _, jira, banco, _ = cenario
    revisar = RevisarFalso(resultado_ok(saida([achado("grave")])))
    executor = _desistir(cenario, revisar, devolver=True)
    assert jira.transicionados == [("PROJ-1", "31")] and decisao_da_rodada(banco) == "devolvido"
    aviso = textos_dos_comentarios(jira)[-1]
    assert "RuntimeError" in aviso and "10.0.0.1" not in aviso and "será devolvido" in aviso
    assert len(revisar.prompts) == 1
    executor.executar()
    assert len(jira.transicionados) == 1 and len(revisar.prompts) == 1


def test_teste_que_nunca_termina_sem_grave_fecha_sem_devolver(cenario):
    _, jira, banco, _ = cenario
    _desistir(cenario, RevisarFalso(resultado_ok()), devolver=True)
    assert jira.transicionados == [] and decisao_da_rodada(banco) == "erro_repetido"
    assert "A rodada não terminou" in textos_dos_comentarios(jira)[-1]
    assert banco.ultima_revisao_base("PROJ-1").resultado == "ok"


def test_teste_que_nunca_termina_com_grave_na_sombra_nao_devolve(cenario):
    _, jira, banco, _ = cenario
    _desistir(cenario, RevisarFalso(resultado_ok(saida([achado("grave")]))), devolver=True, sombra=True)
    assert jira.transicionados == [] and decisao_da_rodada(banco) == "grave_sem_devolucao"
    assert "Modo sombra" in textos_dos_comentarios(jira)[-1]


def test_etapa_sem_executor_falha_a_rodada_sem_publicar(cenario):
    _, jira, banco, _ = cenario
    revisar = RevisarFalso(resultado_ok())
    with pytest.raises(ValueError, match="teste_usuario"):
        ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO)).executar()
    assert revisar.prompts == [] and jira.comentarios == [] and not banco.rodada_fechada("PROJ-1", D1)


def test_comentario_da_decisao_recusado_nao_impede_a_devolucao(cenario):
    _, jira, banco, _ = cenario
    jira.falhas_comentario = {1}  # 0 é o comentário da revisão; 1, o da decisão
    revisar = RevisarFalso(resultado_ok(saida([achado("grave")])))
    ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO), testar_usuario=EtapaTesteFalsa(),
          devolver=True).executar()
    assert jira.transicionados == [("PROJ-1", "31")] and decisao_da_rodada(banco) == "devolvido"


def test_retomada_sem_branch_com_grave_gravado_ainda_devolve(cenario, monkeypatch):
    from revisor_ia import preparador
    _, jira, banco, _ = cenario
    revisar = RevisarFalso(resultado_ok(saida([achado("grave")])))
    testar = EtapaTesteFalsa(erro=RuntimeError("ERP não subiu"))
    executor = ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO), testar_usuario=testar,
                     devolver=True)
    with pytest.raises(RuntimeError):
        executor.executar()

    def sem_branch(*_args, **_opcoes):
        raise preparador.BranchNaoEncontrada()

    monkeypatch.setattr(preparador, "preparar", sem_branch)
    executor.executar()
    assert jira.transicionados == [("PROJ-1", "31")] and decisao_da_rodada(banco) == "devolvido"
    aviso = textos_dos_comentarios(jira)[-1]
    assert "branch não encontrada" in aviso and "será devolvido" in aviso


def test_decisao_com_gravados_que_sai_publica_deixa_a_rodada_aberta_e_bloqueia(cenario, monkeypatch):
    from revisor_ia import preparador
    _, jira, banco, caminho = cenario
    revisar = RevisarFalso(resultado_ok(saida([achado("grave")])))
    testar = EtapaTesteFalsa(erro=RuntimeError("ERP não subiu"))
    executor = ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO), testar_usuario=testar,
                     devolver=True)
    with pytest.raises(RuntimeError):
        executor.executar()
    testar.veredito_gravado = Veredito(Etapa.TESTE_USUARIO, ResultadoTeste.TESTE_REPROVADO, reprova=True)

    def sem_branch(*_args, **_opcoes):
        raise preparador.BranchNaoEncontrada()

    monkeypatch.setattr(preparador, "preparar", sem_branch)
    jira.publico = True
    with pytest.raises(ComentarioPublico):
        executor.executar()
    assert not banco.rodada_fechada("PROJ-1", D1) and jira.transicionados == []
    assert os.path.exists(caminho + ".bloqueado")


def test_aviso_de_desistencia_que_sai_publico_bloqueia_o_servico(cenario, monkeypatch):
    from revisor_ia import preparador
    _, jira, banco, caminho = cenario

    def git_quebrado(*_args, **_opcoes):
        raise preparador.ErroGit("git quebrou")

    monkeypatch.setattr(preparador, "preparar", git_quebrado)
    executor = ciclo(cenario, RevisarFalso(resultado_ok()))
    for _ in range(2):
        with pytest.raises(preparador.ErroGit):
            executor.executar()
    jira.publico = True
    with pytest.raises(ComentarioPublico):
        executor.executar()
    assert decisao_da_rodada(banco) == "erro_repetido"
    assert os.path.exists(caminho + ".bloqueado")


def test_desistencia_com_grave_e_devolucao_que_falha_registra_devolucao_falhou(cenario):
    _, jira, banco, _ = cenario
    jira.erro_transicao = True
    _desistir(cenario, RevisarFalso(resultado_ok(saida([achado("grave")]))), devolver=True)
    assert decisao_da_rodada(banco) == "devolucao_falhou" and jira.transicionados == []
    assert "será devolvido" not in textos_dos_comentarios(jira)[-1]


def test_etapas_padrao_so_a_revisao_com_o_teste_desligado():
    assert ciclo_modulo.etapas_padrao(config_teste(), None, None) == (Etapa.REVISAO,)


def test_etapas_padrao_revisao_e_depois_o_teste_com_ele_ligado():
    assert ciclo_modulo.etapas_padrao(config_qa(), None, None) == (Etapa.REVISAO, Etapa.TESTE_USUARIO)

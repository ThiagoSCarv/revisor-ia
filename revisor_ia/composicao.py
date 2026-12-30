"""Raiz de composição: monta os objetos do serviço e da calibragem a partir da configuração."""
import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from typing import Any

from .agente import AgenteDocker, remover_orfaos
from .analise import AbrirWorktree, Agentes, AnaliseNaWorktree, AnaliseRegistrada
from .atendimento import Atendimento, AvisosVigiados, FalhasLocais, Fila, TrabalhoVigiado
from .avisos import Avisos
from .bloqueio import Bloqueio
from .calibragem import Banca, Calibragem, Ensaio, SelecaoDaBranch, carimbo_utc
from .ciclo import Ciclo, DiarioDeCiclos, Liberacao, agora_utc
from .conferencia_do_texto import ConferenciaDoTexto
from .config import ARQUIVO_BLOQUEIO, DIR_CALIBRAGEM, DIR_CLONE, DIR_WORKTREE, Configuracao
from .constantes import Resultado
from .credenciais import ConferenciaDeCredenciais
from .emissao_do_pdf import (EmissaoDoPdf, EntregaDoPdf, EtapasDoPdf, LevantamentoDoPdf, ProducaoDoTexto,
                             RedacaoConferida, RedacaoNaWorktree, RedacaoRegistrada)
from .esquema import abrir
from .git import Git, ambiente_git, buscar
from .historico import HistoricoDeCiclos
from .jira import ClienteJira
from .laudo import Amostra, GravacaoDosLaudos, LaudosConferidos
from .limites import LimitesDeUso
from .montagem_do_pdf import MontagemDoPdf
from .parecer import Conclusao, Relator
from .passagem import Passagem
from .passagem_do_pdf import PassagemDoPdf
from .pdfs import Pdfs
from .preparador import Preparador
from .publicador import PublicacaoRevisao
from .redator import Redator
from .revisao_do_chamado import EtapasDaRevisao, Levantamento, RevisaoDoChamado
from .revisoes import Revisoes
from .revisor import Revisor
from .segredos import Segredos
from .tentativas import TentativasDoChamado
from .verificador import Verificador
from .vigia import IDA_PARA_PRODUCAO, Recorte, pendentes
from .worktree import Worktree

log = logging.getLogger("revisor_ia")


@dataclass(frozen=True)
class Adaptadores:
    """O que fala com o mundo de fora do processo; é o que os testes trocam."""

    conexao: sqlite3.Connection
    jira: Any
    git: Git
    revisor: Revisor
    verificador: Verificador
    redator: Redator
    remover_orfaos: Callable[[], None] = remover_orfaos
    agora: Callable[[], datetime] = agora_utc
    caminho_worktree: str = DIR_WORKTREE
    arquivo_bloqueio: str = ARQUIVO_BLOQUEIO


def adaptadores_de(config: Configuracao, caminho_banco: str) -> Adaptadores:
    agente = AgenteDocker(config)
    return Adaptadores(conexao=abrir(caminho_banco),
                       jira=ClienteJira(config.jira_url, config.jira_email, config.jira_token),
                       git=Git(DIR_CLONE, ambiente_git(config.bitbucket_token)),
                       revisor=Revisor(agente), verificador=Verificador(agente), redator=Redator(agente))


def montar_ciclo(config: Configuracao, adaptadores: Adaptadores) -> Ciclo:
    bloqueio = Bloqueio(adaptadores.arquivo_bloqueio)
    diario = DiarioDeCiclos(HistoricoDeCiclos(adaptadores.conexao), adaptadores.agora)
    fila = Fila(_atendimento(config, adaptadores, bloqueio))
    fila_de_pdfs = Fila(_atendimento_dos_pdfs(config, adaptadores, bloqueio))

    def atender_pendentes() -> None:
        buscar(adaptadores.git)
        fila.atender(_passagens(config, adaptadores))
        fila_de_pdfs.atender(_passagens_do_pdf(config, adaptadores))

    return Ciclo(Liberacao(config.ativo, bloqueio),
                 (adaptadores.remover_orfaos, partial(diario.acompanhar, atender_pendentes)))


def _passagens(config: Configuracao, adaptadores: Adaptadores) -> list[Passagem]:
    revisoes = Revisoes(adaptadores.conexao)
    encontrados = pendentes(adaptadores.jira, HistoricoDeCiclos(adaptadores.conexao), revisoes, adaptadores.agora(),
                            Recorte(config.projeto, config.software, config.so_chaves))
    return [Passagem(revisoes, pendente) for pendente in encontrados]


def _passagens_do_pdf(config: Configuracao, adaptadores: Adaptadores) -> list[PassagemDoPdf]:
    if not _anexa_pdf(config, adaptadores.jira):
        return []
    pdfs = Pdfs(adaptadores.conexao)
    encontrados = pendentes(adaptadores.jira, HistoricoDeCiclos(adaptadores.conexao), pdfs, adaptadores.agora(),
                            Recorte(config.projeto, config.software, config.so_chaves, IDA_PARA_PRODUCAO))
    return [PassagemDoPdf(pdfs, pendente) for pendente in encontrados]


def _anexa_pdf(config: Configuracao, jira: Any) -> bool:
    """Num projeto service desk o cliente veria o anexo no portal antes de o time conferir o texto."""
    if not config.pdf:
        return False
    if not jira.service_desk(config.projeto):
        return True
    log.warning("REVISOR_PDF não vale em projeto service desk: nenhum PDF é gerado para %s", config.projeto)
    return False


def _atendimento_dos_pdfs(config: Configuracao, adaptadores: Adaptadores,
                          bloqueio: Bloqueio) -> Atendimento[PassagemDoPdf]:
    avisos = Avisos(adaptadores.jira, config.sombra)
    entrega = EntregaDoPdf(adaptadores.jira, MontagemDoPdf(Revisoes(adaptadores.conexao), config.sombra))
    emissao = EmissaoDoPdf(EtapasDoPdf(_producao_do_texto(config, adaptadores), entrega), avisos)
    falhas = FalhasLocais(TentativasDoChamado(adaptadores.conexao), AvisosVigiados(avisos, bloqueio))
    return Atendimento(TrabalhoVigiado(emissao, bloqueio), falhas)


def _producao_do_texto(config: Configuracao, adaptadores: Adaptadores) -> ProducaoDoTexto:
    selecao = SelecaoDaBranch(adaptadores.git, Preparador(adaptadores.git, Segredos(config.arquivos_segredo)))
    na_worktree = RedacaoNaWorktree(_abrir_worktree(config, adaptadores), adaptadores.redator)
    registrada = RedacaoRegistrada(na_worktree, LimitesDeUso(adaptadores.conexao))
    conferencia = ConferenciaDoTexto(ConferenciaDeCredenciais(config.para_credenciais()))
    return ProducaoDoTexto(LevantamentoDoPdf(adaptadores.jira, selecao), RedacaoConferida(registrada, conferencia))


def _atendimento(config: Configuracao, adaptadores: Adaptadores, bloqueio: Bloqueio) -> Atendimento[Passagem]:
    avisos = Avisos(adaptadores.jira, config.sombra)
    levantamento = Levantamento(adaptadores.jira, Preparador(adaptadores.git, Segredos(config.arquivos_segredo)))
    relator = Relator(config.sombra, _analise(config, adaptadores))
    conclusao = Conclusao(relator, PublicacaoRevisao(adaptadores.jira, config))
    revisao = RevisaoDoChamado(EtapasDaRevisao(levantamento, conclusao), avisos)
    falhas = FalhasLocais(TentativasDoChamado(adaptadores.conexao), AvisosVigiados(avisos, bloqueio))
    return Atendimento(TrabalhoVigiado(revisao, bloqueio), falhas)


def _analise(config: Configuracao, adaptadores: Adaptadores) -> AnaliseRegistrada:
    na_worktree = AnaliseNaWorktree(_abrir_worktree(config, adaptadores), _agentes(adaptadores))
    return AnaliseRegistrada(na_worktree, LimitesDeUso(adaptadores.conexao))


def _abrir_worktree(config: Configuracao, adaptadores: Adaptadores) -> AbrirWorktree:
    worktree = Worktree(adaptadores.git, Segredos(config.arquivos_segredo))
    return partial(worktree.aberta, caminho=adaptadores.caminho_worktree)


def _agentes(adaptadores: Adaptadores) -> Agentes:
    return Agentes(adaptadores.revisor, adaptadores.verificador)


def montar_calibragem(config: Configuracao, adaptadores: Adaptadores, dir_saida: str = DIR_CALIBRAGEM,
                      carimbo: Callable[[], str] = carimbo_utc) -> Callable[[str], Resultado]:
    """Devolve a função que calibra um chamado; ela mede só os agentes e não recebe por onde publicar."""
    preparador = Preparador(adaptadores.git, Segredos(config.arquivos_segredo))
    selecao = SelecaoDaBranch(adaptadores.git, preparador)
    banca = Banca(adaptadores.jira, Ensaio(_abrir_worktree(config, adaptadores), _agentes(adaptadores)))
    conferencia = ConferenciaDeCredenciais(config.para_credenciais())
    gravacao = GravacaoDosLaudos(Revisoes(adaptadores.conexao), dir_saida)
    calibragem = Calibragem(banca, LaudosConferidos(conferencia, gravacao))

    def calibrar(chave: str) -> Resultado:
        preparo = selecao.preparar(chave)
        return calibragem.calibrar(Amostra(chave, preparo, f"{chave}-{config.effort}-{carimbo()}.json"))

    return calibrar

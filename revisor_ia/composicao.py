"""Raiz de composição: monta os objetos do serviço e da calibragem a partir da configuração."""
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from typing import Any

from .agente import AgenteDocker, remover_orfaos
from .analise import AbrirWorktree, Agentes, AnaliseNaWorktree, AnaliseRegistrada
from .atendimento import Atendimento, AvisosVigiados, FalhasLocais, Fila, RevisaoVigiada
from .avisos import Avisos
from .bloqueio import Bloqueio
from .calibragem import Banca, Calibragem, Ensaio, SelecaoDaBranch, carimbo_utc
from .ciclo import Ciclo, DiarioDeCiclos, Liberacao, agora_utc
from .config import ARQUIVO_BLOQUEIO, DIR_CALIBRAGEM, DIR_CLONE, DIR_WORKTREE, Configuracao
from .constantes import Resultado
from .credenciais import ConferenciaDeCredenciais
from .esquema import abrir
from .git import Git, ambiente_git, buscar
from .historico import HistoricoDeCiclos
from .jira import ClienteJira
from .laudo import Amostra, GravacaoDosLaudos, LaudosConferidos
from .limites import LimitesDeUso
from .parecer import Conclusao, Relator
from .passagem import Passagem
from .preparador import Preparador
from .publicador import PublicacaoRevisao
from .revisao_do_chamado import EtapasDaRevisao, Levantamento, RevisaoDoChamado
from .revisoes import Revisoes
from .revisor import Revisor
from .segredos import Segredos
from .tentativas import TentativasDoChamado
from .verificador import Verificador
from .vigia import Recorte, pendentes
from .worktree import Worktree


@dataclass(frozen=True)
class Adaptadores:
    """O que fala com o mundo de fora do processo; é o que os testes trocam."""

    conexao: sqlite3.Connection
    jira: Any
    git: Git
    revisor: Revisor
    verificador: Verificador
    remover_orfaos: Callable[[], None] = remover_orfaos
    agora: Callable[[], datetime] = agora_utc
    caminho_worktree: str = DIR_WORKTREE
    arquivo_bloqueio: str = ARQUIVO_BLOQUEIO


def adaptadores_de(config: Configuracao, caminho_banco: str) -> Adaptadores:
    agente = AgenteDocker(config)
    return Adaptadores(conexao=abrir(caminho_banco),
                       jira=ClienteJira(config.jira_url, config.jira_email, config.jira_token),
                       git=Git(DIR_CLONE, ambiente_git(config.bitbucket_token)),
                       revisor=Revisor(agente), verificador=Verificador(agente))


def montar_ciclo(config: Configuracao, adaptadores: Adaptadores) -> Ciclo:
    bloqueio = Bloqueio(adaptadores.arquivo_bloqueio)
    diario = DiarioDeCiclos(HistoricoDeCiclos(adaptadores.conexao), adaptadores.agora)
    fila = Fila(_atendimento(config, adaptadores, bloqueio))

    def atender_pendentes() -> None:
        buscar(adaptadores.git)
        fila.atender(_passagens(config, adaptadores))

    return Ciclo(Liberacao(config.ativo, bloqueio),
                 (adaptadores.remover_orfaos, partial(diario.acompanhar, atender_pendentes)))


def _passagens(config: Configuracao, adaptadores: Adaptadores) -> list[Passagem]:
    revisoes = Revisoes(adaptadores.conexao)
    encontrados = pendentes(adaptadores.jira, HistoricoDeCiclos(adaptadores.conexao), revisoes, adaptadores.agora(),
                            Recorte(config.projeto, config.software, config.so_chaves))
    return [Passagem(revisoes, pendente) for pendente in encontrados]


def _atendimento(config: Configuracao, adaptadores: Adaptadores, bloqueio: Bloqueio) -> Atendimento:
    avisos = Avisos(adaptadores.jira, config.sombra)
    levantamento = Levantamento(adaptadores.jira, Preparador(adaptadores.git, Segredos(config.arquivos_segredo)))
    relator = Relator(config.sombra, _analise(config, adaptadores))
    conclusao = Conclusao(relator, PublicacaoRevisao(adaptadores.jira, config))
    revisao = RevisaoDoChamado(EtapasDaRevisao(levantamento, conclusao), avisos)
    falhas = FalhasLocais(TentativasDoChamado(adaptadores.conexao), AvisosVigiados(avisos, bloqueio))
    return Atendimento(RevisaoVigiada(revisao, bloqueio), falhas)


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

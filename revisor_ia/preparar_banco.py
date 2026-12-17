"""Prepara o banco do ERP para subir a branch e o devolve no fim.

Antes de subir o ERP da branch, as linhas de CF_VERSAO_ERP acima da versão da master são apagadas, para que os
blocos novos do AtualizarErp rodem. Se esse reset falhar, vira achado e a rodada segue sem ele. No fim (mesmo com
erro ou Ctrl-C), a versão do banco é lida de novo e ele volta à master, ou à versão de outra branch em que estava
antes da rodada. O fim só apaga linhas de versões desta branch (analise.novas): se acima do alvo houver linha de
outra versão, de outro ERP ligado no mesmo banco, nada é apagado. Sem a versão do início, nada é apagado.
Quando a devolução não acontece, vira aviso em falha_ao_devolver, nunca silêncio.
"""

import contextlib
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Protocol

from .banco_erp import TABELA_VERSAO, BancoErp, LinhaVersao, SemLinhaDaMaster, VersaoAlheia
from .migracao import AnaliseMigracao, acima_de
from .modelos import DevolucaoPendente

log = logging.getLogger("revisor_ia")

VERSAO_DESCONHECIDA = "desconhecida"
SEM_RESET = "o banco não foi resetado para a versão da master antes de subir a branch"
MSG_RESET_FALHOU = ("O reset do banco do ERP para a versão da master ({master}) falhou ({erro}), por isso "
                    f"{SEM_RESET}.")

MSG_BANCO_NAO_DEVOLVIDO = (
    "ATENÇÃO: o banco do ERP NÃO voltou para a versão da master ({master}); a versão atual dele é {atual}. "
    f"Corrija à mão: em {TABELA_VERSAO}, ache o maior ID_VERSAO_ERP das linhas com VERSAO = '{{master}}' e "
    "apague as linhas de ID_VERSAO_ERP maior que ele. Até isso ser feito, o ERP de outras branches sobe com as "
    "migrações desta."
)
MSG_BANCO_NAO_VOLTOU_AO_INICIO = (
    "ATENÇÃO: o banco do ERP NÃO voltou para a versão em que estava antes da rodada ({inicio}, de outra branch); a "
    f"versão atual dele é {{atual}}. Corrija à mão: em {TABELA_VERSAO}, ache o maior ID_VERSAO_ERP das linhas com "
    "VERSAO = '{inicio}' e apague as linhas de ID_VERSAO_ERP maior que ele. Até isso ser feito, o ERP de outras "
    "branches sobe com as migrações desta."
)
MSG_VERSAO_ALHEIA = (
    "ATENÇÃO: o banco do ERP NÃO foi devolvido para a versão {alvo}: acima da última linha com VERSAO = '{alvo}' "
    f"em {TABELA_VERSAO} há versões que não são desta branch ({{alheias}}), de outro ERP ligado no mesmo banco ou "
    "de uma rodada anterior. Nada foi apagado. Corrija à mão: apague só as linhas acima da última com "
    "VERSAO = '{alvo}' que tenham VERSAO desta branch ({novas}). Até isso ser feito, o ERP de outras branches "
    "sobe com as migrações desta."
)
MSG_INICIO_DESCONHECIDO = (
    "ATENÇÃO: o banco do ERP NÃO foi devolvido: a versão dele antes da rodada não pôde ser lida, e no fim ele está "
    f"na versão {{atual}}. Sem saber até onde voltar, nada foi apagado. Corrija à mão: em {TABELA_VERSAO}, apague "
    "só as linhas acima da versão em que o banco estava antes da rodada que tenham VERSAO desta branch ({novas}). "
    "Até isso ser feito, o ERP de outras branches sobe com as migrações desta."
)


@dataclass
class PreparoBanco:
    """Estado do banco do ERP na rodada.

    versao_inicial: versão vista antes de subir o ERP (a da master depois do reset); None se não foi lida.
    blocos_rodam: os blocos novos da branch tinham como rodar na subida (banco na master, abaixo dela ou numa
    versão nova da branch); é o que dá sentido ao conferir_versao.
    devolucao_tentada: o fim tentou apagar (apagou linhas, achou versão alheia, ou falhou ao ler ou apagar).
    """
    analise: AnaliseMigracao
    resetou: bool = False
    excluidas_antes: list[LinhaVersao] = field(default_factory=list)
    excluidas_depois: list[LinhaVersao] = field(default_factory=list)
    achados: list[str] = field(default_factory=list)
    falha_ao_devolver: str | None = None
    versao_inicial: str | None = None
    blocos_rodam: bool = False
    devolucao_tentada: bool = False

    def descrever_analise(self) -> list[str]:
        return self.analise.descrever()

    def devolucao(self, chave: str, data_transicao: str) -> DevolucaoPendente | None:
        """O que a devolução precisa depois de um crash; None sem a versão do início (aí o fim nunca apaga)."""
        if self.versao_inicial is None:
            return None
        return DevolucaoPendente(chave, data_transicao, self.analise.versao_master, tuple(self.analise.novas),
                                 self.versao_inicial)


class Pendencia(Protocol):
    """Quem guarda, fora da memória, que o banco ainda não voltou: a devolução sobrevive a um crash."""

    def anotar(self, preparo: PreparoBanco) -> None: ...

    def esquecer(self) -> None: ...


class _SemPendencia:
    """Sem anotação: um crash no meio deixa a devolução por fazer à mão (o comportamento da B4)."""

    def anotar(self, preparo: PreparoBanco) -> None:
        pass

    def esquecer(self) -> None:
        pass


SEM_PENDENCIA = _SemPendencia()


def _versoes(linhas: list[LinhaVersao]) -> str:
    return ", ".join(linha.versao for linha in linhas) or "nenhuma"


def _achados_da_idempotencia(idempotencia: dict | None) -> list[str]:
    if idempotencia is None:
        return [f"A verificação de idempotência dos blocos novos do AtualizarErp não rodou, por isso {SEM_RESET}."]
    falhas = []
    if not idempotencia.get("idempotente"):
        falhas.append("não são idempotentes")
    if not idempotencia.get("mysql_e_oracle"):
        falhas.append("não têm as variantes MySQL e Oracle")
    if not falhas:
        return []
    motivos = "; ".join(f"{motivo.get('versao', '?')}: {motivo.get('motivo', '')}"
                        for motivo in idempotencia.get("motivos") or [])
    achado = f"Os blocos novos do AtualizarErp {' e '.join(falhas)}, por isso {SEM_RESET}."
    return [f"{achado} Motivos: {motivos}." if motivos else achado]


def _motivos_para_nao_resetar(analise: AnaliseMigracao, idempotencia: dict | None) -> list[str]:
    achados = []
    if analise.problema:
        achados.append(f"O banco não foi resetado para a versão da master antes de subir a branch: {analise.problema}")
    return achados + _achados_da_idempotencia(idempotencia)


def _de_outra_branch(preparo: PreparoBanco) -> bool:
    """O banco começou acima da master numa versão que não é desta branch."""
    inicio = preparo.versao_inicial
    return (inicio is not None and acima_de(inicio, preparo.analise.versao_master)
            and inicio not in preparo.analise.novas)


def _alvo_da_devolucao(preparo: PreparoBanco, atual: str) -> str | None:
    """Versão até onde o fim apaga, ou None se não há o que apagar.

    Banco que começou numa versão de outra branch volta só até ela; nos outros casos volta à master, se o fim
    passou dela. Quem garante que só linhas da branch saem é o `permitidas` do excluir_acima_de.
    """
    analise = preparo.analise
    inicio = preparo.versao_inicial
    if inicio is not None and _de_outra_branch(preparo):  # _de_outra_branch já exige a versão inicial
        return inicio if atual != inicio and (atual in analise.novas or acima_de(atual, inicio)) else None
    master = analise.versao_master
    return master if atual in analise.novas or acima_de(atual, master) else None


def _sem_versao_inicial(preparo: PreparoBanco, banco: BancoErp) -> None:
    """Sem a versão do início não dá para saber até onde voltar: nunca apaga; avisa se o fim passou da master."""
    analise = preparo.analise
    try:
        atual = banco.versao_atual()
    except BaseException as erro:
        _avisar_sem_versao_inicial(preparo, VERSAO_DESCONHECIDA)
        if not isinstance(erro, Exception):  # Ctrl-C: avisa e continua subindo
            raise
        return
    if atual in analise.novas or acima_de(atual, analise.versao_master):
        _avisar_sem_versao_inicial(preparo, atual)


def _avisar_sem_versao_inicial(preparo: PreparoBanco, atual: str) -> None:
    preparo.falha_ao_devolver = MSG_INICIO_DESCONHECIDO.format(atual=atual, novas=", ".join(preparo.analise.novas))
    log.warning("%s", preparo.falha_ao_devolver)


def _devolver(preparo: PreparoBanco, banco: BancoErp) -> None:
    """Decide pelo estado do fim: só apaga linhas de versões da branch (analise.novas); nunca grava versão."""
    if preparo.versao_inicial is None:  # só sem reset: o reset grava a master como versão inicial
        _sem_versao_inicial(preparo, banco)
        return
    master = preparo.analise.versao_master
    alvo: str | None = preparo.versao_inicial if _de_outra_branch(preparo) else master
    try:
        atual = banco.versao_atual()
        alvo = _alvo_da_devolucao(preparo, atual)
        if alvo is None:
            log.info("Banco do ERP na versão %s no fim, fora das migrações da branch: nada a devolver",
                     atual or VERSAO_DESCONHECIDA)
            return
        preparo.devolucao_tentada = True
        preparo.excluidas_depois = banco.excluir_acima_de(alvo, permitidas=set(preparo.analise.novas))
        log.info("Banco do ERP devolvido à versão %s; linhas excluídas: %s", alvo,
                 _versoes(preparo.excluidas_depois))
    except VersaoAlheia as erro:
        preparo.falha_ao_devolver = MSG_VERSAO_ALHEIA.format(alvo=alvo, alheias=", ".join(erro.versoes),
                                                             novas=", ".join(preparo.analise.novas))
        log.warning("%s", preparo.falha_ao_devolver)
    except BaseException as erro:
        preparo.devolucao_tentada = True
        interrompido = not isinstance(erro, Exception)
        atual = VERSAO_DESCONHECIDA
        if not interrompido:  # com Ctrl-C não vale esperar outra ida ao banco: a versão fica desconhecida
            with contextlib.suppress(Exception):
                atual = banco.versao_atual() or VERSAO_DESCONHECIDA
        if alvo == master:
            preparo.falha_ao_devolver = MSG_BANCO_NAO_DEVOLVIDO.format(master=master, atual=atual)
        else:
            preparo.falha_ao_devolver = MSG_BANCO_NAO_VOLTOU_AO_INICIO.format(inicio=alvo, atual=atual)
        log.warning("%s (erro: %s)", preparo.falha_ao_devolver, type(erro).__name__)
        if interrompido:
            raise


def _ler_versao_inicial(preparo: PreparoBanco, banco: BancoErp) -> None:
    """Sem reset, os blocos novos só rodam se o banco estiver na master, abaixo dela ou numa versão nova da branch."""
    analise = preparo.analise
    master = analise.versao_master
    try:
        atual = banco.versao_atual()
    except Exception as erro:
        preparo.achados.append(f"Não foi possível ler a versão do banco do ERP antes de subir a branch "
                               f"({type(erro).__name__}): não dá para saber se os blocos novos vão rodar nem até "
                               f"onde voltar, por isso no fim o banco não é devolvido à versão da master ({master}) "
                               "automaticamente.")
        return
    preparo.versao_inicial = atual
    preparo.blocos_rodam = atual in analise.novas or not acima_de(atual, master)
    if preparo.blocos_rodam:
        log.info("Banco do ERP na versão %s: os blocos novos vão rodar e ele será devolvido à %s no fim",
                 atual or VERSAO_DESCONHECIDA, master)
    else:
        preparo.achados.append(f"O banco está na versão {atual}, acima da master ({master}) e fora das migrações "
                               "da branch: os blocos novos só rodam se algum partir dessa versão, e no fim o banco "
                               "volta a ela, sem apagar a versão da outra branch.")


def _resetar(preparo: PreparoBanco, banco: BancoErp) -> None:
    """Erro no reset vira achado e a rodada segue sem ele; só Ctrl-C (BaseException) continua subindo.

    O excluir_acima_de faz rollback ao falhar, mas um commit que cai no meio pode ter apagado: por isso a versão
    é lida de novo (_ler_versao_inicial) em vez de presumir o banco intacto.
    """
    master = preparo.analise.versao_master
    falha = None
    try:
        preparo.excluidas_antes = banco.excluir_acima_de(master)
    except SemLinhaDaMaster:
        falha = (f"O banco não tem linha da versão da master ({master}) em {TABELA_VERSAO}, por isso não foi "
                 "resetado para a versão da master antes de subir a branch.")
    except Exception as erro:
        falha = MSG_RESET_FALHOU.format(master=master, erro=type(erro).__name__)
    if falha:  # uma saída só para as duas falhas
        preparo.achados.append(falha)
        log.warning("%s", falha)
        return
    preparo.resetou = preparo.blocos_rodam = True
    preparo.versao_inicial = master
    log.info("Banco do ERP voltou à versão %s para a branch; linhas excluídas: %s", master,
             _versoes(preparo.excluidas_antes))


@contextmanager
def banco_preparado(analise: AnaliseMigracao, banco: BancoErp, idempotencia: dict | None,
                    pendencia: Pendencia = SEM_PENDENCIA) -> Iterator[PreparoBanco]:
    """`pendencia` é anotada antes do `yield` e esquecida só depois de o banco ser devolvido sem aviso: uma
    devolução interrompida (Ctrl-C, Stop) ou que falhou deixa a anotação para
    `devolucao_pendente.devolver_pendentes`."""
    preparo = PreparoBanco(analise)
    if not analise.novas:  # sem bloco novo o banco nem é tocado; colisão com a master ainda vira achado
        if analise.problema:
            preparo.achados.append(f"Problema na numeração do AtualizarErp: {analise.problema}")
        yield preparo
        return
    preparo.achados = _motivos_para_nao_resetar(analise, idempotencia)
    if not preparo.achados:
        _resetar(preparo, banco)
    if not preparo.resetou:
        _ler_versao_inicial(preparo, banco)
    try:
        pendencia.anotar(preparo)
        yield preparo
    finally:
        _devolver(preparo, banco)
        if preparo.falha_ao_devolver is None:  # devolução que falhou fica anotada para o próximo ciclo
            pendencia.esquecer()


def devolver_anotada(devolucao: DevolucaoPendente, banco: BancoErp) -> str | None:
    """A devolução de uma rodada interrompida, com as mesmas regras do fim de `banco_preparado`. Devolve o aviso de
    `falha_ao_devolver`, ou None se o banco voltou ou não tinha o que devolver."""
    analise = AnaliseMigracao(devolucao.versao_master, list(devolucao.novas), None, "")
    preparo = PreparoBanco(analise, versao_inicial=devolucao.versao_inicial)
    _devolver(preparo, banco)
    return preparo.falha_ao_devolver


def conferir_versao(preparo: PreparoBanco, banco: BancoErp) -> str | None:
    novas = preparo.analise.novas
    if not novas:
        return None
    esperada = novas[-1]
    if not preparo.blocos_rodam:
        if not _de_outra_branch(preparo):  # sem leitura do início não dá para saber se rodaram
            return None
        try:
            atual = banco.versao_atual()
        except Exception:
            return None
        if atual not in novas:  # nenhum bloco desta branch partiu da versão da outra
            return None
        preparo.blocos_rodam = True  # um bloco da branch rodou por cima da versão de outra branch
        return _divergencia(atual, esperada)
    try:
        atual = banco.versao_atual()
    except Exception as erro:
        return (f"Não foi possível ler a versão do banco do ERP depois de subir a branch ({type(erro).__name__}): "
                f"não dá para conferir se as migrações chegaram a {esperada}.")
    return _divergencia(atual, esperada)


def _divergencia(atual: str, esperada: str) -> str | None:
    if atual == esperada:
        return None
    return (f"Depois de subir o ERP da branch, o banco está na versão {atual or VERSAO_DESCONHECIDA}, mas a última "
            f"migração nova do AtualizarErp é {esperada}: algum bloco novo não rodou ou parou no meio.")

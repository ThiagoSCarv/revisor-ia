"""Prepara o banco do ERP para subir a branch e o devolve à versão da master no fim.

Antes de subir o ERP da branch, as linhas de CF_VERSAO_ERP acima da versão da master são apagadas, para que os
blocos novos do AtualizarErp rodem. No fim (mesmo com erro) as linhas criadas pela rodada são apagadas de novo e o
banco volta à versão da master. Se essa devolução falhar, vira aviso em falha_ao_devolver, nunca silêncio.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from .banco_erp import TABELA_VERSAO, BancoErp, LinhaVersao, SemLinhaDaMaster
from .migracao import AnaliseMigracao

log = logging.getLogger("revisor_ia")

VERSAO_DESCONHECIDA = "desconhecida"

MSG_BANCO_NAO_DEVOLVIDO = (
    "ATENÇÃO: o banco do ERP NÃO voltou para a versão da master ({master}); a versão atual dele é {atual}. "
    f"Corrija à mão: em {TABELA_VERSAO}, ache o maior ID_VERSAO_ERP das linhas com VERSAO = '{{master}}' e "
    "apague as linhas de ID_VERSAO_ERP maior que ele. Até isso ser feito, o ERP de outras branches sobe com as "
    "migrações desta."
)


@dataclass
class PreparoBanco:
    analise: AnaliseMigracao
    resetou: bool = False
    excluidas_antes: list[LinhaVersao] = field(default_factory=list)
    excluidas_depois: list[LinhaVersao] = field(default_factory=list)
    achados: list[str] = field(default_factory=list)
    falha_ao_devolver: str | None = None
    devolver_no_fim: bool = False


def _versoes(linhas: list[LinhaVersao]) -> str:
    return ", ".join(linha.versao for linha in linhas) or "nenhuma"


def _achados_da_idempotencia(idempotencia: dict | None) -> list[str]:
    if idempotencia is None:
        return ["A verificação de idempotência dos blocos novos do AtualizarErp não rodou: o banco não foi "
                "preparado para as migrações da branch."]
    falhas = []
    if not idempotencia.get("idempotente"):
        falhas.append("não são idempotentes")
    if not idempotencia.get("mysql_e_oracle"):
        falhas.append("não têm as variantes MySQL e Oracle")
    if not falhas:
        return []
    motivos = "; ".join(f"{motivo.get('versao', '?')}: {motivo.get('motivo', '')}"
                        for motivo in idempotencia.get("motivos") or [])
    achado = (f"Os blocos novos do AtualizarErp {' e '.join(falhas)}, por isso o banco não foi preparado para as "
              "migrações da branch.")
    return [f"{achado} Motivos: {motivos}." if motivos else achado]


def _motivos_para_nao_resetar(analise: AnaliseMigracao, idempotencia: dict | None) -> list[str]:
    achados = []
    if analise.problema:
        achados.append(f"O banco não foi preparado para as migrações da branch: {analise.problema}")
    return achados + _achados_da_idempotencia(idempotencia)


def _devolver(preparo: PreparoBanco, banco: BancoErp) -> None:
    master = preparo.analise.versao_master
    try:
        preparo.excluidas_depois = banco.excluir_acima_de(master)
        log.info("Banco do ERP devolvido à versão %s; linhas excluídas: %s", master,
                 _versoes(preparo.excluidas_depois))
    except BaseException as erro:
        interrompido = not isinstance(erro, Exception)
        atual = VERSAO_DESCONHECIDA
        if not interrompido:  # com Ctrl-C não vale esperar outra ida ao banco: a versão fica desconhecida
            try:
                atual = banco.versao_atual() or VERSAO_DESCONHECIDA
            except Exception:
                pass
        preparo.falha_ao_devolver = MSG_BANCO_NAO_DEVOLVIDO.format(master=master, atual=atual)
        log.warning("%s (erro: %s)", preparo.falha_ao_devolver, type(erro).__name__)
        if interrompido:
            raise


def _banco_na_master(preparo: PreparoBanco, banco: BancoErp) -> bool:
    """Sem reset, os blocos novos só rodam se o banco já estiver na versão da master; aí ele é devolvido no fim."""
    master = preparo.analise.versao_master
    try:
        atual = banco.versao_atual()
    except Exception as erro:
        preparo.achados.append(f"Não foi possível ler a versão do banco do ERP ({type(erro).__name__}): não dá para "
                               f"saber se ele está na versão da master ({master}) nem devolvê-lo a ela no fim.")
        return False
    if atual != master:
        return False
    log.info("Banco do ERP já está na versão %s: os blocos novos vão rodar e ele será devolvido no fim", master)
    return True


def _resetar(preparo: PreparoBanco, banco: BancoErp) -> None:
    master = preparo.analise.versao_master
    sem_linha_da_master = False
    try:
        preparo.excluidas_antes = banco.excluir_acima_de(master)
    except SemLinhaDaMaster:
        sem_linha_da_master = True
    if sem_linha_da_master:
        preparo.achados.append(f"O banco não tem linha da versão da master ({master}) em {TABELA_VERSAO}: o banco "
                               "não foi preparado para as migrações da branch.")
        return
    preparo.resetou = preparo.devolver_no_fim = True
    log.info("Banco do ERP voltou à versão %s para a branch; linhas excluídas: %s", master,
             _versoes(preparo.excluidas_antes))


@contextmanager
def banco_preparado(analise: AnaliseMigracao, banco: BancoErp, idempotencia: dict | None) -> Iterator[PreparoBanco]:
    preparo = PreparoBanco(analise)
    if not analise.novas and analise.problema:  # colisão com a master: sem bloco novo, o banco nem é tocado
        preparo.achados.append(f"Problema na numeração do AtualizarErp: {analise.problema}")
    if analise.novas:
        preparo.achados = _motivos_para_nao_resetar(analise, idempotencia)
        if preparo.achados:
            preparo.devolver_no_fim = _banco_na_master(preparo, banco)
        else:
            _resetar(preparo, banco)
    if not preparo.devolver_no_fim:
        yield preparo
        return
    try:
        yield preparo
    finally:
        _devolver(preparo, banco)


def conferir_versao(preparo: PreparoBanco, banco: BancoErp) -> str | None:
    novas = preparo.analise.novas
    if not novas or not preparo.devolver_no_fim:  # sem isso os blocos novos não tinham como rodar
        return None
    esperada = novas[-1]
    try:
        atual = banco.versao_atual()
    except Exception as erro:
        return (f"Não foi possível ler a versão do banco do ERP depois de subir a branch ({type(erro).__name__}): "
                f"não dá para conferir se as migrações chegaram a {esperada}.")
    if atual == esperada:
        return None
    return (f"Depois de subir o ERP da branch, o banco está na versão {atual or VERSAO_DESCONHECIDA}, mas a última "
            f"migração nova do AtualizarErp é {esperada}: algum bloco novo não rodou ou parou no meio.")

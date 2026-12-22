"""Linha de comando da calibragem: roda o lote de chamados e diz o que aconteceu com cada um."""
import sys
from collections.abc import Callable, Sequence

from .agente import remover_orfaos
from .composicao import Adaptadores, adaptadores_de, montar_calibragem
from .config import (ARQUIVO_BANCO, ARQUIVO_TRAVA, CODIGO_CONFIGURACAO_INVALIDA, CODIGO_LOTE_COM_FALHA, DIR_CLONE,
                     Configuracao, ConfiguracaoInvalida, carregar, exigir_credenciais)
from .erros import BranchAmbigua, BranchNaoEncontrada, ErroDocker, ErroJira, LimiteUso
from .git import ErroGit, ambiente_git, buscar, garantir_clone
from .trava import trava

USO = "uso: python -m revisor_ia.calibrar PROJ-1 PROJ-2 ..."
CODIGO_USO_INVALIDO = 2
CODIGO_LIMITE_USO = 3
CODIGO_TRAVA_OCUPADA = 1

Calibrar = Callable[[str], str]


class LoteParado(Exception):
    """O erro vale para todos os chamados: não adianta seguir para o próximo."""

    def __init__(self, codigo: int):
        super().__init__(codigo)
        self.codigo = codigo


def calibrar_lote(chaves: Sequence[str], calibrar: Calibrar) -> int:
    try:
        falhas = [_falhou(chave, calibrar) for chave in chaves]
    except LoteParado as parada:
        return parada.codigo
    return CODIGO_LOTE_COM_FALHA if any(falhas) else 0


def _falhou(chave: str, calibrar: Calibrar) -> bool:
    try:
        print(f"{chave}: {_desfecho(chave, calibrar)}")
    except (ErroJira, ErroGit) as erro:
        print(f"{chave}: falhou ({_nome_da_falha(erro)})")
        return True
    except LimiteUso as erro:
        print(f"{chave}: limite de uso atingido, calibragem parada ({erro})")
        raise LoteParado(CODIGO_LIMITE_USO) from None
    except ErroDocker as erro:
        print(f"{chave}: Docker falhou, calibragem parada ({erro})")
        raise LoteParado(CODIGO_LOTE_COM_FALHA) from None
    return False


def _desfecho(chave: str, calibrar: Calibrar) -> str:
    try:
        return calibrar(chave)
    except BranchNaoEncontrada:
        return "branch não encontrada"
    except BranchAmbigua as erro:
        return f"mais de uma branch ({erro})"


def _nome_da_falha(erro: ErroJira | ErroGit) -> str:
    return ErroJira.__name__ if isinstance(erro, ErroJira) else type(erro).__name__


def _configuracao() -> Configuracao:
    config = carregar()
    exigir_credenciais(config)
    return config


def _calibrar_com_a_trava(config: Configuracao, adaptadores: Adaptadores, chaves: Sequence[str]) -> int:
    garantir_clone(DIR_CLONE, config.repo_url, ambiente_git(config.bitbucket_token))
    remover_orfaos()
    buscar(adaptadores.git)
    return calibrar_lote(chaves, montar_calibragem(config, adaptadores))


def _avisar_trava_ocupada(*_: object) -> int:
    print("O revisor está no meio de um ciclo: tente de novo em alguns minutos.", file=sys.stderr)
    return CODIGO_TRAVA_OCUPADA


def main(chaves: Sequence[str] | None = None) -> int:
    escolhidas = sys.argv[1:] if chaves is None else chaves
    if not escolhidas:
        print(USO, file=sys.stderr)
        return CODIGO_USO_INVALIDO
    try:
        config = _configuracao()
    except ConfiguracaoInvalida as erro:
        print(f"configuração inválida: {erro}", file=sys.stderr)
        return CODIGO_CONFIGURACAO_INVALIDA
    adaptadores = adaptadores_de(config, ARQUIVO_BANCO)
    with trava(ARQUIVO_TRAVA) as obtida:
        executar = _calibrar_com_a_trava if obtida else _avisar_trava_ocupada
        return executar(config, adaptadores, escolhidas)


if __name__ == "__main__":
    sys.exit(main())

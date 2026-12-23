"""Sobe o painel: `python -m painel`."""
import datetime as dt
import os
import sys
import time
from typing import Callable, Mapping

from .configuracao import Configuracao, ConfiguracaoInvalida
from .fontes import Fonte, fonte_de
from .leitura import LeituraDoLimite, LimiteDaConta, consultar_claude
from .quadro import quadro
from .servidor import ENDERECO, ServidorDoPainel


LerLimite = Callable[[], LeituraDoLimite | None]


def _quadro_de_agora(fonte: Fonte, configuracao: Configuracao, ler_limite: LerLimite) -> dict:
    revisoes, leitura = fonte.revisoes(), ler_limite()
    agora = dt.datetime.now(dt.timezone.utc)
    return quadro(revisoes, agora, configuracao.zera_em, configuracao.dolares_por_ponto, leitura)


def _leitor_do_limite(configuracao: Configuracao) -> LerLimite:
    if not configuracao.le_limite:
        return lambda: None
    return LimiteDaConta(consultar_claude, time.monotonic).atual


def _configurado(ambiente: Mapping[str, str]) -> Configuracao:
    try:
        return Configuracao.de_ambiente(ambiente)
    except ConfiguracaoInvalida as erro:
        sys.exit(f"painel: {erro}")


def principal(ambiente: Mapping[str, str]) -> None:
    configuracao = _configurado(ambiente)
    fonte, ler_limite = fonte_de(configuracao), _leitor_do_limite(configuracao)
    servidor = ServidorDoPainel(configuracao.porta, lambda: _quadro_de_agora(fonte, configuracao, ler_limite))
    print(f"painel em http://{ENDERECO}:{configuracao.porta}", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        servidor.server_close()


if __name__ == "__main__":
    principal(os.environ)

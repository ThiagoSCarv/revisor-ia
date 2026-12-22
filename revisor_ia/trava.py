"""Trava por arquivo: o serviço e a calibragem nunca rodam ao mesmo tempo."""
import fcntl
from contextlib import contextmanager
from typing import IO, Iterator


@contextmanager
def trava(caminho: str) -> Iterator[bool]:
    """Diz se obteve a trava; fechar o arquivo a solta."""
    with open(caminho, "a+", encoding="utf-8") as arquivo:
        yield _obtida(arquivo)


def _obtida(arquivo: IO[str]) -> bool:
    try:
        fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True

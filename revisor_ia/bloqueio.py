"""Bloqueio do serviço: um comentário que saiu público para tudo até alguém corrigir a causa e apagar o arquivo."""
import logging
import os
from contextlib import contextmanager
from typing import Iterator

from .erros import ComentarioPublico

log = logging.getLogger("revisor_ia")


class Bloqueio:
    def __init__(self, arquivo: str):
        self._arquivo = arquivo

    def existe(self) -> bool:
        if not os.path.exists(self._arquivo):
            return False
        log.error("serviço bloqueado por %s: corrija a causa e apague o arquivo", self._arquivo)
        return True

    @contextmanager
    def se_sair_publico(self, chave: str) -> Iterator[None]:
        try:
            yield
        except ComentarioPublico as erro:
            self._gravar(f"{chave}: {erro}\n")
            raise

    def _gravar(self, motivo: str) -> None:
        with open(self._arquivo, "w", encoding="utf-8") as arquivo:
            arquivo.write(motivo)

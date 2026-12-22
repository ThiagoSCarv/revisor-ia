"""Avisos do serviço no chamado, quando não há revisão a publicar."""
from .canal import CanalJira
from .comentario import comentario_aviso
from .dominio import ChaveChamado


class Avisos:
    def __init__(self, jira, sombra: bool):
        self._jira = jira
        self._sombra = sombra

    def avisar(self, chave: str, mensagem: str) -> None:
        canal = CanalJira(self._jira, ChaveChamado(chave))
        canal.comentar(comentario_aviso(self._sombra, mensagem))

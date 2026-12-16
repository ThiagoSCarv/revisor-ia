"""Versões do banco do ERP (tabela CF_VERSAO_ERP do banco de dev compartilhado).

A única escrita permitida é DELETE em CF_VERSAO_ERP: nunca INSERT/UPDATE de versão, nunca DDL. O SQL é o
mesmo no MySQL e no sqlite dos testes; só o marcador de parâmetro muda.
"""

import contextlib
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pymysql

TABELA_VERSAO = "CF_VERSAO_ERP"
TIMEOUT_LEITURA_ESCRITA_S = 60


@dataclass(frozen=True)
class LinhaVersao:
    id: int
    versao: str
    data: str


class SemLinhaDaMaster(Exception):
    pass


class ExclusaoDivergente(Exception):
    pass


class VersaoAlheia(Exception):
    """Acima da versão-alvo há linha de uma versão fora das permitidas: de outra branch ou de outra pessoa."""

    def __init__(self, versoes: list[str]):
        super().__init__(f"Há linhas de versões que não são desta branch acima da versão-alvo: {', '.join(versoes)}; "
                         "nada foi excluído")
        self.versoes = versoes


def _linha(registro) -> LinhaVersao:
    id_versao, versao, data = registro
    return LinhaVersao(int(id_versao), str(versao), "" if data is None else str(data))


class BancoErp:
    def __init__(self, conectar: Callable[[], Any], marcador: str = "%s"):
        self._conectar = conectar
        self._marcador = marcador

    def versao_atual(self) -> str:
        con = self._conectar()
        try:
            cursor = con.cursor()
            cursor.execute(f"SELECT VERSAO FROM {TABELA_VERSAO} ORDER BY ID_VERSAO_ERP DESC LIMIT 1")
            registro = cursor.fetchone()
            return "" if registro is None else str(registro[0])
        finally:
            con.close()

    def linhas_acima_de(self, versao: str) -> list[LinhaVersao]:
        con = self._conectar()
        try:
            cursor = con.cursor()
            return self._listar_acima(cursor, self._id_da_master(cursor, versao))
        finally:
            con.close()

    def excluir_acima_de(self, versao: str, permitidas: set[str] | None = None) -> list[LinhaVersao]:
        """Apaga as linhas acima da última de `versao`.

        Com `permitidas`, só apaga se todas essas linhas forem de versões permitidas; senão sobe VersaoAlheia sem
        apagar nada. A lista, a conferência e o DELETE ficam na mesma conexão e transação.

        Com `permitidas`, o DELETE fica no intervalo listado, então só linhas listadas e conferidas podem ser
        apagadas: uma linha gravada depois da lista fica, e uma linha listada que sumiu faz a contagem divergir
        (ExclusaoDivergente, nada é excluído). Sem `permitidas` (reset inicial, que apaga tudo acima da master),
        uma linha gravada entre a lista e o DELETE faz a contagem divergir.
        """
        con = self._conectar()
        try:
            cursor = con.cursor()
            id_master = self._id_da_master(cursor, versao)
            linhas = self._listar_acima(cursor, id_master)
            if permitidas is not None:
                alheias = list(dict.fromkeys(linha.versao for linha in linhas if linha.versao not in permitidas))
                if alheias:
                    raise VersaoAlheia(alheias)
            if linhas:
                # O id vem de consulta separada: no MySQL o DELETE não pode ler a própria tabela num subselect.
                if permitidas is None:
                    cursor.execute(f"DELETE FROM {TABELA_VERSAO} WHERE ID_VERSAO_ERP > {self._marcador}", (id_master,))
                else:
                    # Só o intervalo conferido: uma linha gravada depois da lista não entra no DELETE.
                    cursor.execute(
                        f"DELETE FROM {TABELA_VERSAO} "
                        f"WHERE ID_VERSAO_ERP > {self._marcador} AND ID_VERSAO_ERP <= {self._marcador}",
                        (id_master, linhas[-1].id),
                    )
                if cursor.rowcount != len(linhas):
                    raise ExclusaoDivergente(
                        f"O DELETE acima da versão {versao} atingiria {cursor.rowcount} linhas, "
                        f"mas {len(linhas)} foram listadas; nada foi excluído"
                    )
            con.commit()
            return linhas
        except BaseException:
            # o erro que importa é o original; o servidor descarta a transação ao fechar a conexão
            with contextlib.suppress(Exception):
                con.rollback()
            raise
        finally:
            con.close()

    def _id_da_master(self, cursor, versao: str) -> int:
        cursor.execute(f"SELECT MAX(ID_VERSAO_ERP) FROM {TABELA_VERSAO} WHERE VERSAO = {self._marcador}", (versao,))
        registro = cursor.fetchone()
        if registro is None or registro[0] is None:
            raise SemLinhaDaMaster(f"Não há linha da versão {versao} em {TABELA_VERSAO}")
        return int(registro[0])

    def _listar_acima(self, cursor, id_master: int) -> list[LinhaVersao]:
        cursor.execute(
            f"SELECT ID_VERSAO_ERP, VERSAO, DATA_ATUALIZACAO FROM {TABELA_VERSAO} "
            f"WHERE ID_VERSAO_ERP > {self._marcador} ORDER BY ID_VERSAO_ERP",
            (id_master,),
        )
        return [_linha(registro) for registro in cursor.fetchall()]


def _contexto_tls_sem_verificar() -> ssl.SSLContext:
    # Igual ao sslMode=REQUIRED do JDBC: TLS obrigatório, certificado e nome do servidor não conferidos.
    # Um SSLContext em ssl= faz o PyMySQL >= 1.2 exigir TLS (falha se o servidor não oferecer; na 1.1 o TLS era
    # opcional, por isso o requirements fixa >= 1.2). Só ssl_verify_cert=False não liga nada sozinho e cairia no
    # modo "preferido", que aceita conexão sem TLS.
    contexto = ssl.create_default_context()
    contexto.check_hostname = False
    contexto.verify_mode = ssl.CERT_NONE
    return contexto


def conectar_pymysql(config, leitura: bool = False) -> Callable[[], Any]:
    usuario = config.banco_leitura_usuario if leitura else config.banco_usuario
    senha = config.banco_leitura_senha if leitura else config.banco_senha

    def conectar():
        return pymysql.connect(
            host=config.banco_host,
            port=config.banco_porta,
            user=usuario,
            password=senha,
            database=config.banco_schema,
            charset="utf8mb4",
            ssl=_contexto_tls_sem_verificar(),
            autocommit=False,
            read_timeout=TIMEOUT_LEITURA_ESCRITA_S,
            write_timeout=TIMEOUT_LEITURA_ESCRITA_S,
        )

    return conectar

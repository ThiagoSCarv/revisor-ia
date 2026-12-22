"""Ponte até a fatia 6: um objeto só com a conexão, que repassa cada chamada ao dono da tabela."""
from datetime import datetime

from .avaliacoes import Avaliacoes
from .esquema import abrir
from .historico import HistoricoDeCiclos
from .limites import LimitesDeUso
from .modelos import RegistroRevisao, RevisaoAnterior
from .resumo import ResumoDoMes
from .revisoes import Revisoes
from .tentativas import TentativasDoChamado


class Banco:
    def __init__(self, caminho: str):
        self.con = abrir(caminho)

    def ultimo_ciclo_ok(self) -> datetime | None:
        return HistoricoDeCiclos(self.con).ultimo_ok()

    def inicio_da_janela(self) -> datetime | None:
        return HistoricoDeCiclos(self.con).inicio_da_janela()

    def registrar_ciclo(self, inicio: datetime, fim: datetime, ok: bool) -> None:
        HistoricoDeCiclos(self.con).registrar(inicio, fim, ok)

    def ja_revisado(self, chave: str, data_transicao: str) -> bool:
        return Revisoes(self.con).ja_feita(chave, data_transicao)

    def ultima_revisao_base(self, chave: str) -> RevisaoAnterior | None:
        return Revisoes(self.con).ultima_base(chave)

    def registrar_revisao(self, registro: RegistroRevisao) -> int:
        return Revisoes(self.con).registrar(registro)

    def registrar_limite(self, chave: str, mensagem: str) -> None:
        LimitesDeUso(self.con).registrar(chave, mensagem)

    def contar_tentativa(self, chave: str, data_transicao: str, erro: str) -> int:
        return TentativasDoChamado(self.con).contar(chave, data_transicao, erro)

    def tentativas(self, chave: str, data_transicao: str) -> int:
        return TentativasDoChamado(self.con).quantidade(chave, data_transicao)

    def registrar_avaliacao(self, revisao_id: int, indice: int, certo: bool) -> None:
        Avaliacoes(self.con).registrar(revisao_id, indice, certo)

    def graves(self) -> list[dict]:
        return Avaliacoes(self.con).graves()

    def resumo_mes(self, ano_mes: str) -> dict:
        return ResumoDoMes(self.con, ano_mes).para_dict()

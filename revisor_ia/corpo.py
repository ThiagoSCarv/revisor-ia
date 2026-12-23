"""Seções do comentário da revisão, montadas a partir do contexto e do recorte da saída que coube."""
from dataclasses import dataclass

from .adf import documento, lista, negrito, paragrafo, texto, titulo
from .config import STATUS_DEVOLUCAO
from .constantes import Gravidade, SituacaoVerificacao
from .contexto import Contexto
from .dominio import Achados, SaidaRevisao

MSG_VERIFICACAO_FALHOU = ("A verificação dos achados não rodou: os graves foram rebaixados para médio e o chamado não "
                          "foi devolvido.")


@dataclass(frozen=True)
class Recorte:
    """Parte da saída que vai para o comentário. No mínimo, ficam só o cabeçalho e a menção ao anexo."""

    achados: Achados
    campos: dict
    roteiro_omitido: int = 0
    avisos: tuple[str, ...] = ()
    minimo: bool = False

    @classmethod
    def de_saida(cls, saida: SaidaRevisao) -> "Recorte":
        return cls(saida.achados, saida.para_dict())


def _frase(conteudo: str) -> dict:
    return paragrafo(texto(conteudo))


def _frases(*candidatas: tuple[object, str]) -> list[dict]:
    return [_frase(conteudo) for condicao, conteudo in candidatas if condicao]


def _resultado(graves: int) -> str:
    return f"Resultado: {graves} achado(s) grave(s)" if graves else "Resultado: sem achado grave"


def _branch(contexto: Contexto) -> str:
    ignoradas = f" (ignoradas: {', '.join(contexto.ignoradas)})" if contexto.ignoradas else ""
    return f"Branch revisada: {contexto.branch}{ignoradas}"


def _tokens(contexto: Contexto) -> str:
    metricas = contexto.metricas
    return (f"Tokens: {metricas.tokens_entrada} de entrada, {metricas.tokens_saida} de saída, "
            f"{metricas.cache_leitura} lidos do cache · custo equivalente US$ {metricas.custo_usd:.2f} · "
            f"{metricas.passos} passos")


def _ressalvas(contexto: Contexto) -> list[dict]:
    julgados = contexto.descartados or contexto.rebaixados
    return _frases(
        (contexto.sem_mudanca, "Nada mudou desde a revisão anterior: o resultado dela se repete."),
        (contexto.arquivos_fora, f"O diff passou do limite e foi cortado: {contexto.arquivos_fora} arquivo(s) "
                                 "ficaram fora do diff enviado e foram lidos sob demanda."),
        (contexto.verificacao == SituacaoVerificacao.FALHOU, MSG_VERIFICACAO_FALHOU),
        (contexto.verificacao == SituacaoVerificacao.OK and julgados,
         f"Verificação: {contexto.descartados} achado(s) descartado(s) e {contexto.rebaixados} "
         "grave(s) rebaixado(s) para médio."))


def _devolucao(contexto: Contexto) -> str:
    if contexto.devolve:
        return f"O chamado será devolvido para {STATUS_DEVOLUCAO}."
    if contexto.sombra:
        return "Modo sombra: o chamado não foi devolvido."
    return "Devolução automática desligada: o chamado não foi devolvido."


def _mencao_ao_anexo(achados: Achados, nome: str) -> list[dict]:
    graves, medios, baixos = (len(achados.de_gravidade(gravidade)) for gravidade in Gravidade)
    contagem = f"Achados técnicos ({graves} grave(s), {medios} médio(s), {baixos} baixo(s)) no anexo "
    return [paragrafo(texto(contagem), negrito(nome), texto("."))] if achados else []


def _lista_com_titulo(nome: str, itens: list[str]) -> list[dict]:
    return [titulo(nome, 4), lista([_frase(item) for item in itens])] if itens else []


def _passo(item: dict) -> dict:
    return paragrafo(negrito(item["tela"]), texto(f" — {'; '.join(item['passos'])}. Esperado: {item['esperado']}"))


def _roteiro(passos: list[dict]) -> list[dict]:
    return [titulo("Roteiro de QA", 4), lista([_passo(item) for item in passos], "orderedList")] if passos else []


class CorpoDoComentario:
    def __init__(self, contexto: Contexto, recorte: Recorte):
        self._contexto = contexto
        self._recorte = recorte

    def documento(self) -> dict:
        return documento(self._cabecalho() + self._chamado() + self._anexo() + self._qa())

    def _graves(self) -> int:
        return len(self._recorte.achados.de_gravidade(Gravidade.GRAVE))

    def _cabecalho(self) -> list[dict]:
        atende = " sim" if self._recorte.campos["atende_chamado"] else " não"
        return [titulo(self._contexto.para_titulo()), paragrafo(negrito(_resultado(self._graves()))),
                _frase(_branch(self._contexto)), _frase(_tokens(self._contexto)), *_ressalvas(self._contexto),
                *(_frase(aviso) for aviso in self._recorte.avisos),
                paragrafo(negrito("Atende ao chamado:"), texto(atende))]

    def _chamado(self) -> list[dict]:
        if self._recorte.minimo:
            return []
        campos = self._recorte.campos
        return [*_lista_com_titulo("Falta do chamado", campos["faltando"]),
                *_lista_com_titulo("Fora do escopo", campos["fora_do_escopo"]), _frase(campos["resumo"])]

    def _anexo(self) -> list[dict]:
        mencao = _mencao_ao_anexo(self._recorte.achados, self._contexto.para_nome_do_anexo())
        return mencao + ([paragrafo(negrito(_devolucao(self._contexto)))] if self._graves() else [])

    def _qa(self) -> list[dict]:
        if self._recorte.minimo or self._graves():
            return []
        omitidos, campos = self._recorte.roteiro_omitido, self._recorte.campos
        omissao = f"{omitidos} passo(s) do roteiro omitido(s) pelo limite do comentário."
        return (_roteiro(campos["roteiro_qa"]) + _frases((omitidos, omissao))
                + _lista_com_titulo("Testar também (risco de regressão)", campos["regressao"]))

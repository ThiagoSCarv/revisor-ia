from dataclasses import replace

import pytest

from revisor_ia.conferencia_do_texto import CodigoNoTexto, ConferenciaDoTexto, CredencialNoTexto
from revisor_ia.constantes import Modo
from revisor_ia.credenciais import ConferenciaDeCredenciais
from revisor_ia.modelos import Metricas
from revisor_ia.preparador import Preparo
from revisor_ia.redator import Redacao
from revisor_ia.texto_do_cliente import TextoDoCliente

DIFF = """diff --git a/src/NotaFiscalService.java b/src/NotaFiscalService.java
--- a/src/NotaFiscalService.java
+++ b/src/NotaFiscalService.java
@@ -1,2 +1,3 @@
 class NotaFiscalService {
-    return total;
+    BigDecimal valorTotal = nota.getTotal();
+    if (x > 0) { y = 1; }
+    select id from nota_item;
+<h:outputText value="Informe o desconto" />
+Informe o desconto antes de emitir a nota
"""
PREPARO = Preparo("feature/PROJ-1", [], "h" * 40, "m" * 40, Modo.COMPLETA, None, DIFF,
                  ["src/NotaFiscalService.java"], ["web/telaGrande.xhtml"], ["Makefile", "lib/gerado.jasper"], "mapa")
METRICAS = Metricas(custo_usd=0.4)
TEXTO = TextoDoCliente("Desconto na nota", ("O desconto aparece na nota.",), "Vendas › Notas", ("Informe o desconto.",))


def conferir(frase, campo="onde_fica"):
    conferencia = ConferenciaDoTexto(ConferenciaDeCredenciais({"token do Jira": "jira-segredo-456"}))
    conferencia.conferir(Redacao(replace(TEXTO, **{campo: frase}), METRICAS), PREPARO)


@pytest.mark.parametrize("frase", [
    "Vendas › Notas › Emitir",
    "Vale para NF-e/NFC-e e/ou boletos de 01/01/2026.",
    "Informe o desconto antes de emitir a nota",
    "O SafeERP envia o eSocial e o aviso no WhatsApp.",
    "O total é conferido ao salvar (R$ 1.234,56).",
])
def test_texto_escrito_para_o_cliente_passa(frase):
    conferir(frase)


@pytest.mark.parametrize("frase", ["veja jira-segredo-456", "veja jira-\u200bsegredo-456", "amlyYS1zZWdyZWRvLTQ1Ng=="])
def test_credencial_barra_o_texto_e_diz_qual_e_sem_o_valor(frase):
    with pytest.raises(CredencialNoTexto) as erro:
        conferir(frase)
    assert (str(erro.value), erro.value.resultado, erro.value.metricas) == ("token do Jira", "credencial", METRICAS)


@pytest.mark.parametrize("frase", [
    "Mudou em src/NotaFiscalService.java.",
    "Mudou em outra/pasta/Arquivo.kt",
    "Mudou em C:\\app\\config.ini",
    "Mudou na telaGrande.xhtml",
    "Mudou no gerado.jasper",
    "Mudou no Outro.java",
])
def test_caminho_ou_nome_de_arquivo_barra_o_texto(frase):
    with pytest.raises(CodigoNoTexto) as erro:
        conferir(frase)
    assert (erro.value.resultado, erro.value.metricas) == ("texto_barrado", METRICAS)


@pytest.mark.parametrize("frase", [
    "A classe NotaFiscalService mudou.",
    "O campo valorTotal mudou.",
    "A tabela nota_item mudou.",
    "Agora if (x >  0) { y = 1; } vale.",
])
def test_trecho_do_diff_barra_o_texto(frase):
    with pytest.raises(CodigoNoTexto):
        conferir(frase)


@pytest.mark.parametrize("campo", ["mudancas", "uso"])
def test_confere_tambem_os_itens_das_listas(campo):
    with pytest.raises(CodigoNoTexto, match="valorTotal"):
        conferir(("Tudo certo.", "O campo valorTotal mudou."), campo)


def test_credencial_vem_antes_do_codigo():
    with pytest.raises(CredencialNoTexto):
        conferir("src/A.java jira-segredo-456")

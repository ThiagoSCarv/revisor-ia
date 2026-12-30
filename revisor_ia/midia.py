"""Identificador do arquivo no serviço de mídia da Atlassian, que o cartão do comentário pede.

A API do Jira não o informa: ele só aparece no endereço para onde o conteúdo do anexo redireciona. Isso não está
documentado e pode mudar; o endereço carrega um token temporário e não pode ir para log, erro nem comentário.
"""
import re

ENDERECO_DA_MIDIA = re.compile(r"https://api\.media\.atlassian\.com/file/"
                               r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/", re.IGNORECASE)


def identificador_da_midia(endereco: str) -> str:
    encontrado = ENDERECO_DA_MIDIA.match(endereco)
    return str(encontrado.group(1)) if encontrado else ""

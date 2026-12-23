# Visual do PDF do cliente

Data: 2026-12-23. Status: design aprovado, a implementar. Complementa a F1 de `2026-12-22-melhorias-futuras.md`.

## Objetivo

O PDF que o cliente recebe sai hoje todo em preto, sem logo, data nem rodapé. Ele passa a ter a marca da Safeware. O
texto, a conferência e o gatilho não mudam.

## Página

A4, margens laterais de 20 mm, fonte DejaVu, como hoje.

| Parte | Como fica |
|---|---|
| Topo | faixa grafite de borda a borda, logo à esquerda, chave do chamado em branco à direita, filete verde-claro embaixo |
| Título | grafite, negrito |
| Títulos de seção | verde-escuro, negrito |
| Tópicos | marcador verde-escuro; a segunda linha do item se alinha à primeira |
| "Onde fica no sistema" | caixa de fundo verde bem claro, com barra verde-clara à esquerda |
| Rodapé | linha cinza fina, data à esquerda e `Página N` à direita |

O topo e o rodapé se repetem em toda página.

| Cor | Valor | Origem |
|---|---|---|
| Grafite | `#2B2E2B` | escolhida para a faixa |
| Verde-claro | `#84BD32` | logo |
| Verde-escuro | `#007E09` | logo |
| Fundo da caixa | `#F2F7EA` | tom claro do verde do logo |

**Logo:** `logosafeware.png`, do repositório do ERP, sem alteração. A palavra "safe" é branca, por isso ele precisa da
faixa escura. O arquivo tem 212 × 60 pixels e pode sair um pouco borrado na impressão; se aparecer um original maior,
basta trocar o arquivo.

**Data:** a da ida do chamado para produção, no formato `dd/mm/aaaa` e no fuso que o Jira informa. Gerar o PDF de novo
não muda a data.

**Modo sombra:** a marca `[revisão IA – teste]` aparece na faixa, antes da chave. O nome do arquivo continua começando
com `teste-`.

## Código

| Arquivo | Responsabilidade |
|---|---|
| `revisor_ia/capa.py` (novo) | `Capa`: chave, sombra e data da transição; monta o nome do arquivo, o texto do topo e a data do rodapé |
| `revisor_ia/folha.py` (novo) | a página com a marca (topo e rodapé, pelos métodos `header` e `footer` do `fpdf2`) e `Folha`, que escreve título, seção, tópico e destaque |
| `revisor_ia/anexo_pdf.py` | só o conteúdo: quais seções existem e em que ordem |
| `revisor_ia/passagem_do_pdf.py` | cria a `Capa`, porque já guarda a chave e a data da transição |
| `revisor_ia/emissao_do_pdf.py` | `EntregaDoPdf` recebe a passagem e pede a capa a ela |
| `revisor_ia/marca/logo-safeware.png` (novo) | o logo; a pasta `revisor_ia/` já entra na imagem do serviço |

Os dois módulos novos entram em `MODULOS_MIGRADOS`, de `tests/test_calistenia.py`.

**Alternativa descartada:** gerar o PDF a partir de HTML. Traria outra biblioteca e abriria espaço para marcação vinda
da branch ou do chamado.

## O que se preserva

- O texto entra como texto puro, sem link nem marcação interpretada.
- `ConferenciaDoTexto` continua antes de o PDF existir.
- O maior texto que o schema aceita cabe em uma página, inclusive em modo sombra. Se faltar espaço, diminuem os
  espaçamentos, e não o texto nem os limites do schema.
- Texto mais longo que isso continua na página seguinte, sem ficar sob a faixa nem sobre o rodapé.
- O PDF não abre conexão: o logo e as fontes são lidos do pacote.

Logo ausente ou ilegível é erro de instalação: a geração falha e segue o tratamento de falha que o ciclo já tem.

## Testes

Escritos antes do código:

- toda página traz o logo, inclusive a segunda;
- o topo traz a chave e, em modo sombra, a marca de teste;
- o rodapé traz a data da transição em `dd/mm/aaaa` e o número da página;
- pelo ciclo do serviço, a data no PDF é a da transição do chamado;
- os testes atuais de texto puro, ordem das seções, uma página e nome do arquivo continuam passando.

A aparência é conferida à vista, com o PDF convertido em imagem: texto curto, maior texto aceito, duas páginas e modo
sombra.

## Fora desta mudança

- Dados de contato da empresa e logo configurável por variável.
- Mudança no prompt, no schema ou nos limites do texto.
- Custo dos PDFs no relatório `mes`.

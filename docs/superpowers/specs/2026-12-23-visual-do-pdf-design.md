# Visual do PDF do cliente

Data: 2026-12-23. Status: implementado. Complementa a F1 de `2026-12-22-melhorias-futuras.md`.

## Objetivo

Antes desta mudança, o PDF do cliente saía todo em preto, sem logo, data nem rodapé. Ele passa a ter a marca da empresa.
O texto, a conferência e o gatilho não mudam.

Em 2026-12-30, o logo e as cores da Safeware deram lugar aos da Unika Sistemas. O PDF da revisão usa o mesmo visual.

## Página

A4, margens laterais de 20 mm, fonte DejaVu, como hoje.

| Parte | Como fica |
|---|---|
| Topo | faixa preta de borda a borda, logo à esquerda, chave do chamado em branco à direita, filete azul embaixo |
| Título | quase preto, negrito |
| Títulos de seção | azul, negrito |
| Tópicos | marcador azul; a segunda linha do item se alinha à primeira |
| "Onde fica no sistema" | caixa de fundo cinza bem claro, com barra azul à esquerda |
| Rodapé | linha cinza fina, data à esquerda e `Página N` à direita |

O topo e o rodapé se repetem em toda página.

| Cor | Valor | Origem |
|---|---|---|
| Faixa do topo | `#0B0B0B` | site da Unika |
| Filete e barra do destaque | `#5A78FF` | site da Unika |
| Títulos de seção e marcadores | `#4A63E6` | site da Unika; mais escuro que o do filete, pelo contraste no fundo branco |
| Título, subtítulo e corpo | `#14161F` | site da Unika |
| Texto do rodapé | `#5B6270` | site da Unika |
| Linha do rodapé | `#E5E7EE` | site da Unika |
| Fundo da caixa | `#EEF0F5` | site da Unika |

**Logo:** desde 2026-12-30, `logo-unika.png`, o oficial do site da Unika Sistemas, sem alteração. As letras são brancas,
por isso ele precisa da faixa escura. O arquivo tem 1042 × 338 pixels e fundo transparente; sai com 10 mm de altura, no
meio da faixa.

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
| `revisor_ia/marca/logo-unika.png` | o logo; a pasta `revisor_ia/` já entra na imagem do serviço |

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

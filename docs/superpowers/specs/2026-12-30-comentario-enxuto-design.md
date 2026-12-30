# Comentário enxuto, no teste e na produção

Data: 2026-12-30. Substitui a seção "O comentário curto" de `2026-12-30-pdf-da-revisao-design.md` e a primeira regra de
"Como fica" de `2026-12-30-pdf-no-comentario-design.md`.

## Objetivo

O comentário que acompanha um PDF tem três partes e nada mais. O PDF do cliente, que hoje só aparece na lista de anexos,
passa a ter o mesmo comentário.

```
Revisão IA · revisão completa
Resultado: sem achado grave | hotfix/PROJ-123
[cartão do PDF]
```

## Na ida para o teste

- Título: o de hoje (`para_titulo`), que muda na revisão incremental e no modo sombra.
- Linha do resultado: `Resultado: ...` em negrito, ` | ` e a branch.
- Cartão do PDF. Sem o cartão, um parágrafo só com o nome do PDF em link; sem o link, o nome em negrito.
- Saem do comentário: ressalvas, "Atende ao chamado", contagem de achados e a frase da devolução. As ressalvas e o
  atendimento continuam no PDF.

## Na ida para produção

- Depois de anexar o PDF do cliente, sai um comentário no mesmo formato, com o título `Revisão IA · revisão completa` (com o
  prefixo de teste no modo sombra).
- O resultado é o da última revisão gravada do chamado (`Revisoes.ultima_base`). Sem revisão gravada:
  `Resultado: sem revisão anterior`. A branch é a que o PDF descreve.
- **O comentário nunca repete nem perde o PDF:** se ele falhar depois do anexo, o log registra e a passagem termina `ok`. Sem
  isso, a tentativa seguinte geraria e anexaria o PDF de novo.
- **Exceção:** o comentário que sai público bloqueia o serviço, como em todo o resto. A segurança vale mais que a repetição: depois do
  desbloqueio manual, o PDF pode ser anexado mais uma vez.
- A recusa clara do cartão gera um segundo envio só com o link, como na revisão.

## O que não muda

O comentário completo com o `.md`, os avisos, os projetos service desk, o conteúdo dos dois PDFs, os gatilhos e a conferência
de credenciais. Nenhuma chamada nova ao agente.

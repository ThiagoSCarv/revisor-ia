# PDF da revisão

**Objetivo:** o chamado revisado em "Para Lançar em Teste" ganha um PDF com a revisão inteira, no visual do PDF do
cliente, e o comentário vira um resumo curto. O PDF do cliente, na ida para "Para Lançar em Produção", não muda.

## Decisões

1. **O PDF substitui o anexo `.md`** e sai em toda revisão publicada, com ou sem achados.
2. **O comentário fica curto:** o que decide o próximo passo. O resto fica no PDF, sem texto repetido nos dois.
3. **A variável é a mesma, `REVISOR_PDF`.** Ausente ou diferente de `true`, vale o comportamento atual: comentário
   completo e anexo `.md`.
4. **Uma falha ao desenhar o PDF não perde a revisão:** o log registra o erro e a publicação cai no comentário completo
   com o anexo `.md`. Recusa do Jira ao anexar segue o tratamento que já existe.
5. **A conferência de credenciais continua antes de tudo**, sobre a saída inteira do agente.

## O comentário curto

Nesta ordem: título (`para_titulo`), resultado em negrito, branch revisada, ressalvas, "Atende ao chamado", a contagem de
achados com o nome do PDF em negrito e, com achado grave, a frase da devolução.

- Com achados: `Achados técnicos (1 grave(s), 2 médio(s), 0 baixo(s)). A revisão completa está no anexo <nome>.`
- Sem achados: `A revisão completa está no anexo <nome>.`

A linha de tokens e custo vai só para o PDF.

## O PDF

- **Nome:** `revisao-ia-<CHAVE>-<commit curto>.pdf`, com o prefixo `teste-` no modo sombra.
- **Topo:** igual ao do PDF do cliente: a chave, com o prefixo de teste no modo sombra.
- **Rodapé:** `commit <commit curto>` no lugar da data; sem commit, `Revisão IA`.
- **Conteúdo, nesta ordem, sem as seções vazias:**
  1. título da revisão e, em destaque, o resultado e se atende ao chamado;
  2. branch revisada e ressalvas;
  3. Resumo;
  4. Falta do chamado;
  5. Fora do escopo;
  6. Achados graves, médios e baixos: arquivo e linha em negrito, problema, cenário e sugestão;
  7. Roteiro de testes, numerado: tela, passos e resultado esperado;
  8. Testar também (risco de regressão);
  9. tokens, custo equivalente e passos.
- Roteiro e regressão aparecem sempre que a revisão os trouxer, também com achado grave: servem para testar a correção.
- Tudo entra como texto puro, sem link nem marcação interpretada, e sem caracteres invisíveis.
- Pode ter várias páginas. Nada é cortado: o limite do comentário do Jira não vale para o anexo.

## Limite conhecido

Em projeto service desk, o cliente vê os anexos no portal, como já acontece com o `.md`. Por isso, nesse tipo de
projeto vale o comportamento atual, mesmo com `REVISOR_PDF=true`.

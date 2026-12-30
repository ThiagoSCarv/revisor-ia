# PDF da revisão dentro do comentário

Data: 2026-12-30. Complementa `2026-12-30-pdf-da-revisao-design.md`.

## Objetivo

Quem lê o comentário da revisão abre o PDF ali mesmo, sem procurar na lista de anexos do chamado.

## Como fica

- O nome do PDF, na frase "A revisão completa está no anexo", vira link para o anexo.
- No fim do comentário entra o cartão do PDF: nó `mediaGroup` com um `media` do tipo `file`.
- Vale só para o comentário curto. O comentário completo com o `.md`, os avisos e o PDF do cliente não mudam.

## De onde vem o identificador

O cartão pede o identificador do arquivo no serviço de mídia da Atlassian, que não é o `id` do anexo. A API não o informa:
`GET /rest/api/3/attachment/content/{id}` responde com um redirecionamento para
`https://api.media.atlassian.com/file/<UUID>/binary?...`, e o UUID é o identificador. Isso não está documentado e pode mudar.

## Regras

1. **O redirecionamento não é seguido.** Segui-lo mandaria a credencial do Jira a outro servidor.
2. **O endereço do redirecionamento não vai para log, erro nem comentário:** ele carrega um token temporário.
3. O UUID só é aceito quando o servidor é `api.media.atlassian.com`, em `https`, e o caminho é `/file/<UUID>/...`.
4. **O cartão nunca impede a revisão de sair:** sem UUID, o comentário sai só com o link. Se o Jira recusar o comentário com o
   cartão, ele é enviado de novo só com o link. Jira fora do ar não gera segundo envio, para não duplicar o comentário.
5. O link usa o endereço configurado do Jira e o `id` do anexo, não um endereço vindo da resposta. Sem `id`, o nome sai em
   negrito, como antes.

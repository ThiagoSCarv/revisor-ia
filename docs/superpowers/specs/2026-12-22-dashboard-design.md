# Dashboard do revisor: consumo do limite e issues

Data: 2026-12-22. Branch de trabalho: `feature/dashboard`, a partir da `main` em `84d4718`.

## Objetivo

Um painel em tela cheia, no monitor da máquina do revisor, que responde:

1. Quanto do limite semanal do Claude já foi gasto, e que parte disso foi o revisor?
2. Quantas issues o revisor achou na semana, por gravidade (grave, médio, baixo)?
3. Qual é a média de issues por tarefa?
4. O que aconteceu em cada revisão e quanto ela gastou?

**Protótipo aprovado:** [`2026-12-22-dashboard-prototipo.html`](2026-12-22-dashboard-prototipo.html), com dados
fictícios. Abra no navegador.

## Estado

Atualizado em 2026-12-23. Cada fatia ganha um plano em `docs/superpowers/plans/`, escrito no início dela, e atualiza esta
tabela ao terminar.

| # | Fatia | Situação |
|---|---|---|
| 0 | Protótipo, teste da leitura do limite e esta spec | feita |
| 1 | Painel no ar com os dados que o banco já tem, lendo o PostgreSQL ([plano](../plans/2026-12-23-dashboard-painel.md)) | feita, no ar com o PostgreSQL |
| 2 | Trocar a conexão para o SQLite na máquina do revisor, `docker compose` e README | a fazer |
| 3 | Gravar a leitura do limite semanal e o resumo do chamado ([plano](../plans/2026-12-22-dashboard-fatia-1-coleta.md), a revisar) | a fazer |

O painel vem antes da coleta por decisão do usuário em 23/12. Até a fatia 3, a tela não mostra o total gasto pela conta
nem a fatia do revisor nesse total, porque o banco não guarda o limite. Mostra o gasto estimado do revisor em % do limite.

## Decisões

| # | Decisão | Quem |
|---|---|---|
| 1 | O gasto aparece em % do limite semanal, não em dólar | usuário |
| 2 | A conta do Claude tem outros usos: a tela separa "Revisor", "Outros usos" e "Livre" | usuário |
| 3 | O painel fica na rede interna, em tela cheia na máquina do revisor, com um monitor | usuário |
| 4 | O servidor só escuta em `127.0.0.1`, porque quem abre o painel é a própria máquina | proposta |
| 5 | O servidor é um serviço à parte, sem socket do Docker e sem credencial | proposta |
| 6 | O gasto de cada revisão é estimado e aparece com "≈" | proposta |
| 7 | US$ 20 de custo equivalem a 1% do limite semanal, sem calibração paga | usuário |
| 8 | O painel lê primeiro o PostgreSQL, com usuário de leitura; depois só a conexão muda para o SQLite | usuário |
| 9 | O painel é um pacote separado (`painel/`), que não importa `revisor_ia` | usuário |
| 10 | Enquanto o acesso for só de leitura, o painel calcula o %; ele passa a vir do banco quando o serviço gravar | proposta |
| 11 | O destaque é o total da semana já gasto pela conta, e os gráficos ficam embaixo da lista de revisões | usuário |
| 12 | Até a fatia 3, o painel lê o total com uma chamada mínima ao `claude` a cada 10 minutos, se `PAINEL_LER_LIMITE=true`. Nesse caso ele usa o login do Claude, exceção à decisão 5 | proposta |

## O que foi testado

Em 2026-12-22, com o Claude Code 2.1.355 e o login de uma máquina de desenvolvimento:

| Formato de saída | Traz o limite semanal? |
|---|---|
| `--output-format json` (o de hoje) | não |
| `--output-format json --verbose` | sim |
| `--output-format stream-json --verbose` | sim |

O dado vem no evento `rate_limit_event`, em `rate_limit_info.unifiedWindows.seven_day`: `utilization` (de 0 a 1) e
`resetsAt` (segundos Unix). Com `--verbose`, a saída vira uma lista de eventos, que `RespostaClaude.de_texto` já aceita.

**Falta testar**, na máquina do revisor:

- com o `CLAUDE_CODE_OAUTH_TOKEN` do serviço (`claude setup-token`), que não estava disponível no teste;
- com a versão do Claude Code da imagem do agente.

O formato do evento não foi conferido na documentação oficial. A leitura é tolerante: campo ausente ou diferente vira
"sem leitura" e nunca derruba a revisão.

## Coleta (fatia 3)

- O comando do agente ganha `--verbose`.
- Cada execução guarda a última leitura do limite numa tabela nova, com o horário, a utilização e o `resetsAt`.
- O resumo do chamado, que a tela mostra e o banco não guarda, vai para outra tabela nova.
- São tabelas novas, sem mudar as existentes: `ESQUEMA` só usa `CREATE TABLE IF NOT EXISTS` e não migra coluna.

## De dólar para % do limite

O que o banco já guarda, por revisão (tabela `revisoes`): tokens de entrada, saída, leitura e gravação de cache, e
`custo_usd`. O valor é em dólar equivalente: o Claude Code calcula com o preço de tabela da API, e não é cobrança. A linha
soma a revisão e a verificação.

| Caminho | Dá o gasto por tarefa? | Avaliação |
|---|---|---|
| Ler o limite antes e depois de cada revisão | mal | a leitura anda de 1 em 1 ponto e inclui os outros usos |
| **Custo da revisão ÷ dólares por ponto** | **sim, estimado** | **escolhido:** o custo é medido por sessão, só do revisor |
| `/usage` do Claude Code, por máquina | não | dá fatias do histórico local, não pontos do limite; o container apaga o dele |
| Conta do Claude só do revisor | sim | o total vira exato; a parte de cada tarefa continua vindo do custo |

A Anthropic não publica quantos dólares valem 1 ponto. O valor vem de medições públicas, sem gastar o limite da conta
(consulta em 22/12/2026, plano Ultra, antigo Max 20x):

| Fonte | Medição | Dólares por ponto |
|---|---|---|
| [Wokey](https://wokey.ai/claude-max-limits) | 13 contas, 14 a 21/12/2026, vários modelos (72% Opus 5.5) | 20,45 |
| [RemakeBench](https://remakebench.com/capacity/plans/claude-max-20x) | 1 conta, setembro de 2026, 96% Opus 5.5 | 21,55 |
| [Atlas ADE, no Tech Bytes](https://techbytes.app/posts/what-a-week-of-claude-code-holds-the-usage-meter/) | 1 conta, outubro de 2026, Opus | 12 a 37, conforme o tipo de token |

**Valor adotado: US$ 20 por ponto.** Uma revisão de US$ 4 vale 0,2%. A tela mostra duas casas e o sinal "≈".

- **Promoção de fim de ano:** de 21/12/2026 19:00 UTC a 04/01/2027 00:00 UTC o uso conta pela metade, segundo sites de
  terceiros. Revisões nesse período usam US$ 40 por ponto.
- O valor fica na configuração, com data de início e fim, para mudar sem alterar código. Outro plano pede outro valor: o
  Max 5x mediu US$ 7,85 e o Pro, US$ 2,13 (Wokey).
- **Precisão:** é estimativa. O limite não pesa os tokens igual ao preço de tabela, então a mistura de tokens do revisor
  pode afastar o valor real. A comparação entre tarefas é mais confiável que o % absoluto.
- As fontes são de terceiros, e a Wokey vende acesso à API. Rever o valor ao mudar de plano, de modelo ou de limite.

## Contas (fatia 1)

- **Semana:** os 7 dias que terminam no `resetsAt`. Até a coleta, o horário vem da configuração: domingo, 18:00 UTC.
- **Total gasto:** a última leitura da semana.
- **Gasto de cada revisão:** `custo_usd` dividido pelos dólares por ponto vigentes na data dela. **Gasto do revisor:** a soma delas, até o total.
- **Outros usos:** total menos revisor. **Fatia do revisor:** revisor dividido pelo total.
- **Sem valor configurado:** a tela mostra "—" no % e, no lugar dele, a parte de cada revisão no custo do revisor.
- **Issues:** achados distintos na semana. A identidade é chave, arquivo e problema, a mesma de `Avaliacoes`: uma revisão
  sem mudança grava de novo a saída anterior e não pode contar em dobro.
- **Média por tarefa:** issues da semana divididas pelas tarefas distintas com revisão concluída.
- **Calibragem dos prompts (`calibrar`):** entra no gasto do revisor e fica fora das issues e da lista.
- **Lacuna:** o custo de execução interrompida pelo limite de uso não é gravado hoje. Ele aparece em "Outros usos".

## Servidor e tela (fatias 1 e 2)

- Biblioteca padrão do Python (`http.server`). Duas rotas de leitura: a página e um JSON com os
  dados da semana. Nenhuma rota escreve.
- Abre o banco só para leitura e nunca pega a trava do ciclo. O driver do PostgreSQL é a única dependência nova e sai com ele.
- No `docker compose`, um serviço `painel` com a imagem do orquestrador, o volume `revisor-dados` somente leitura e a
  porta publicada em `127.0.0.1`. Ele não recebe `revisor.env`.
- Recusa `Host` diferente de `localhost` e `127.0.0.1`, para um site aberto no navegador não ler o painel.
- Texto de chamado e de achado é dado hostil: entra na página só como texto, nunca como HTML.
- A tela busca os dados a cada minuto. Se a busca falhar, mantém os últimos números e mostra desde quando estão parados.
- Sem uso por 2 minutos, volta à semana atual.

## Diferenças em relação ao protótipo

- O total da conta é o destaque, e os gráficos ficam embaixo da lista de revisões.
- Sem a leitura do limite, somem "Outros usos" e a fatia do revisor. No lugar do resumo do chamado aparece a branch.
- O aviso "Dados de exemplo" sai.

## Fora do escopo

Disparar revisão pela tela, login, acesso de outras máquinas e gasto por pessoa.

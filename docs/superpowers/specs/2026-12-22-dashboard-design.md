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

Atualizado em 2026-12-22. Cada fatia ganha um plano em `docs/superpowers/plans/`, escrito no início dela, e atualiza esta
tabela ao terminar.

| # | Fatia | Situação |
|---|---|---|
| 0 | Protótipo, teste da leitura do limite e esta spec | feita |
| 1 | Gravar a leitura do limite semanal e o resumo do chamado | a fazer |
| 2 | Consultas da semana e estimativa do gasto | a fazer |
| 3 | Servidor HTTP e tela | a fazer |
| 4 | Serviço no `docker compose` e README | a fazer |

A fatia 1 vem primeiro porque o histórico do percentual só começa quando ela estiver no ar: o banco de hoje guarda o
custo e os achados, mas não o limite.

## Decisões

| # | Decisão | Quem |
|---|---|---|
| 1 | O gasto aparece em % do limite semanal, não em dólar | usuário |
| 2 | A conta do Claude tem outros usos: a tela separa "Revisor", "Outros usos" e "Livre" | usuário |
| 3 | O painel fica na rede interna, em tela cheia na máquina do revisor, com um monitor | usuário |
| 4 | O servidor só escuta em `127.0.0.1`, porque quem abre o painel é a própria máquina | proposta |
| 5 | O servidor é um serviço à parte, sem socket do Docker e sem credencial | proposta |
| 6 | O gasto de cada revisão é estimado e aparece com "≈" | proposta |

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

## Coleta (fatia 1)

- O comando do agente ganha `--verbose`.
- Cada execução guarda a primeira e a última leitura do limite. Elas vão para uma tabela nova, com o horário, a
  utilização e o `resetsAt`.
- O resumo do chamado, que a tela mostra e o banco não guarda, vai para outra tabela nova.
- São tabelas novas, sem mudar as existentes: `ESQUEMA` só usa `CREATE TABLE IF NOT EXISTS` e não migra coluna.

## Contas (fatia 2)

- **Semana:** os 7 dias que terminam no `resetsAt`. Sem nenhuma leitura, não há semana para mostrar.
- **Total gasto:** a última leitura da semana.
- **Gasto do revisor (estimado):** o Claude informa só o total da conta. O fator `% por dólar` é a soma do que o limite
  subiu durante as revisões, dividida pela soma do custo delas. O gasto de cada revisão é o custo dela vezes o fator. A
  soma do revisor nunca passa do total.
- **Outros usos:** total menos revisor. **Fatia do revisor:** revisor dividido pelo total.
- **Issues:** achados distintos na semana. A identidade é chave, arquivo e problema, a mesma de `Avaliacoes`: uma revisão
  sem mudança grava de novo a saída anterior e não pode contar em dobro.
- **Média por tarefa:** issues da semana divididas pelas tarefas distintas com revisão concluída.
- **Calibragem:** entra no gasto do revisor e fica fora das issues e da lista.

Limites da estimativa:

- Se outra pessoa usa a conta durante uma revisão, o uso dela entra no fator, que fica alto demais.
- No teste, a utilização veio com duas casas (passos de 1%). Uma revisão sozinha pode não mover o número, por isso o
  fator soma várias.
- Enquanto a soma das subidas for menor que 5 pontos, a tela mostra "—" no gasto do revisor, e não um número fraco. O 5 é
  um palpite, a rever com dados reais.
- O custo de execução interrompida pelo limite de uso não é gravado hoje. Esse gasto aparece em "Outros usos".

## Servidor e tela (fatias 3 e 4)

- Biblioteca padrão do Python (`http.server`), sem dependência nova. Duas rotas de leitura: a página e um JSON com os
  dados da semana. Nenhuma rota escreve.
- Abre o SQLite só para leitura e nunca pega a trava do ciclo.
- No `docker compose`, um serviço `painel` com a imagem do orquestrador, o volume `revisor-dados` somente leitura e a
  porta publicada em `127.0.0.1`. Ele não recebe `revisor.env`.
- Recusa `Host` diferente de `localhost` e `127.0.0.1`, para um site aberto no navegador não ler o painel.
- Texto de chamado e de achado é dado hostil: entra na página só como texto, nunca como HTML.
- A tela busca os dados a cada minuto. Se a busca falhar, mantém os últimos números e mostra desde quando estão parados.
- Sem uso por 2 minutos, volta à semana atual.

## Diferenças em relação ao protótipo

- O protótipo separa o gasto em revisão e teste de usuário. O teste de usuário não está na `main` desde a PR #19: a tela
  mostra só a revisão. Se ele voltar, entra como outra parcela.
- O aviso "Dados de exemplo" sai.

## Fora do escopo

Disparar revisão pela tela, login, acesso de outras máquinas e gasto por pessoa.

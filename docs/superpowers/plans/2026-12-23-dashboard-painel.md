# Dashboard ligado ao banco: plano

**Objetivo:** pôr a tela do protótipo no ar com os dados reais, lendo o PostgreSQL agora e o SQLite depois, só com troca
de configuração.

**Spec:** [`2026-12-22-dashboard-design.md`](../specs/2026-12-22-dashboard-design.md). **Tela:**
[`2026-12-22-dashboard-prototipo.html`](../specs/2026-12-22-dashboard-prototipo.html).

**Arquitetura:** pacote `painel/`, na raiz, separado do serviço. Três camadas: fonte (banco) → contas (Python puro) →
servidor HTTP e página. Só a fonte conhece o banco; a página só conhece o JSON.

## Regras para todas as tarefas

- `painel/` não importa `revisor_ia`, e `revisor_ia/` não muda. Teste que lê os `import` de `painel/` garante isso.
- O painel só lê: nenhum `INSERT`, `UPDATE`, `CREATE` ou view. A conexão é aberta em modo somente leitura.
- Repositório público: nenhum host, senha, chave ou texto de chamado real em código, teste, exemplo ou commit.
- Conexão só por variável de ambiente. Erro de banco nunca mostra host, usuário ou senha, nem no log nem na página.
- Texto do banco é hostil: na página entra como texto (`textContent`/`append`), nunca como HTML.
- TDD e object calisthenics do `CLAUDE.md`; módulos novos entram em `MODULOS_MIGRADOS`.
- Dependência nova só em `painel/requirements.txt` (`psycopg[binary]>=3.2,<4`), importada só ao usar o PostgreSQL. Os
  testes rodam sem ela.

## Configuração

| Variável | Padrão | Uso |
|---|---|---|
| `PAINEL_FONTE` | `postgres` | `postgres` ou `sqlite`; outro valor é erro na partida |
| `REVISOR_DB_HOST`, `_PORTA`, `_BANCO`, `_USUARIO`, `_SENHA` | sem padrão | só com `postgres`; faltou, o erro cita o nome da variável |
| `PAINEL_SQLITE` | `/dados/revisor.sqlite` | só com `sqlite`; abre com `mode=ro` |
| `PAINEL_PORTA` | `8090` | o servidor escuta só em `127.0.0.1` |
| `PAINEL_DOLARES_POR_PONTO` | `20` | dólares por 1% do limite |
| `PAINEL_ZERA_EM` | `2026-12-27T18:00:00+00:00` | um horário em que o limite zera; as semanas são blocos de 7 dias a partir dele |

A promoção (de 2026-12-21T19:00Z, inclusive, a 2027-01-04T00:00Z, exclusive) dobra os dólares por ponto e fica numa
constante só.

## Tarefa 1: fontes

**Arquivos:** `painel/__init__.py`, `painel/configuracao.py`, `painel/fontes.py`, `tests/test_painel_fontes.py`.

- `Fonte` (Protocol): `revisoes() -> list[RevisaoGravada]`.
- `RevisaoGravada` (frozen): `id, chave, branch, modo, resultado, saida_json, custo_usd, duracao_ms, criado_em`.
- Um único `SELECT` dessas colunas em `revisoes`, `ORDER BY id`, sem parâmetro, igual nos dois bancos.
- `FonteSqlite(caminho)` e `FontePostgres(conexao)`: abrem e fecham a conexão a cada leitura, com limite de 5 s.
- `fonte_de(configuracao) -> Fonte` é o único lugar que escolhe o banco. Falha de banco vira `FonteIndisponivel`.

Testes: SQLite temporário com a tabela real devolve as linhas; arquivo ausente vira `FonteIndisponivel` e não é criado;
escrita na conexão falha; PostgreSQL com conector falso recebe o mesmo `SELECT` e fecha a conexão mesmo com erro; a
mensagem de erro não contém a senha.

## Tarefa 2: contas

**Arquivos:** `painel/semana.py`, `painel/limite.py`, `painel/quadro.py`, `tests/test_painel_contas.py`.

- `pontos(custo_usd, quando) -> float`: US$ 4 fora da promoção = 0,20; na promoção = 0,10. Custo nulo conta como 0.
- Semana de uma data: exatamente às 18:00Z de domingo já é a semana nova. Datas em ISO com fuso; sem fuso, UTC.
- `quadro(revisoes, agora) -> dict`: as 6 últimas semanas, inclusive as vazias, da mais antiga para a atual.
- Calibragem (`modo == "calibragem"`) soma no gasto do revisor e fica fora da lista, das issues e da média.
- Issues da semana: distintas por chave, arquivo e problema. Média: issues ÷ chaves distintas com `saida_json`; sem
  tarefa, `null`.
- `saida_json` nulo, quebrado ou de formato inesperado: a revisão aparece sem contagem ("—") e não derruba o quadro.

JSON de `GET /api/quadro` (contrato da página):

```json
{"gerado_em": "ISO", "dolares_por_ponto": 20, "promocao": true,
 "semanas": [{"inicio": "ISO", "fim": "ISO", "atual": true, "total_da_conta": null,
   "gasto_revisor": 0.62, "gasto_calibragem": 0.1,
   "issues": {"grave": 1, "medio": 2, "baixo": 0}, "tarefas": 2, "media": 1.5,
   "revisoes": [{"id": 1, "chave": "PROJ-1", "branch": "feature/x", "quando": "ISO", "modo": "completa",
     "resultado": "ok", "duracao_ms": 60000, "gasto": 0.2,
     "issues": [{"gravidade": "grave", "arquivo": "a.py", "linha": 3, "problema": "texto"}]}]}]}
```

`issues` da revisão é `null` quando não há laudo. `total_da_conta` é sempre `null` até existir a coleta do limite.

## Tarefa 3: servidor e página

**Arquivos:** `painel/servidor.py`, `painel/__main__.py`, `painel/pagina.html`, `painel/requirements.txt`,
`painel/painel.env.exemplo`, `tests/test_painel_servidor.py`.

- `http.server.ThreadingHTTPServer`; só `GET /` e `GET /api/quadro`. Outra rota, 404. `Host` diferente de `localhost` e
  `127.0.0.1` (com a porta), 403. `FonteIndisponivel`, 503 com mensagem fixa.
- Página: a do protótipo, com o mesmo visual, trocando `SEMANAS` pelo JSON. Sem CDN nem arquivo externo. Muda só isto:
  - sai "Dados de exemplo"; o aviso da promoção segue `promocao`;
  - sem `total_da_conta`, o destaque é "≈ 0,62% do limite semanal foi o revisor", a barra tem Revisor e "Outros usos e
    livre", e uma linha diz "Total da conta ainda não é medido". Com ele, vale o desenho do protótipo;
  - no lugar do resumo do chamado, que o banco não tem, aparece a branch;
  - calibragem no gasto: linha "inclui ≈ X% de calibragem";
  - eixos dos gráficos se ajustam ao maior valor, e semana vazia não divide por zero;
  - `resultado` vira texto: `ok` Aprovada, `devolvido` Devolvida, `grave_sem_devolucao` Grave, não devolvida,
    `devolucao_falhou` Devolução falhou, `teto_passos` Incompleta, `parcial` Parcial, `falha` e `erro_repetido` Falhou,
    `sem_branch` Sem branch, `diff_vazio` Sem mudança, `branch_ambigua` Branch ambígua, `credencial` Retida. Valor
    desconhecido aparece como veio;
  - busca a cada 60 s sem perder semana, filtro e linha aberta. Se falhar, mantém os números e mostra "Sem conexão desde
    HH:MM".

Testes: as rotas, os três erros, o servidor preso a `127.0.0.1` e a página sem endereço externo.

## Tarefa 4: conferência

1. `ruff check .`, `mypy painel` e `pytest -q`, comparando com a linha de base.
2. Subir com `PAINEL_FONTE=sqlite` e um banco temporário fictício (promoção, calibragem, laudo quebrado, semana vazia,
   texto com `<script>`). Conferir a tela em 1366×768 e 1920×1080, clara e escura, e os totais à mão.
3. README: como abrir, variáveis e como trocar para o SQLite.

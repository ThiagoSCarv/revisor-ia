// Consulta só de leitura ao banco do ERP, para o tester conferir o que a tela gravou.
// Uso: node consultar.mjs "SELECT ..."
// A trava de verdade é o usuário MySQL só de leitura (QA_BANCO_USUARIO) e a transação READ ONLY; a checagem do
// primeiro comando é a primeira barreira, para o tester nem tentar escrever.
import { pathToFileURL } from 'node:url';

export const MAXIMO_DE_LINHAS = 200;
const COMANDOS_PERMITIDOS = ['SELECT', 'WITH', 'SHOW', 'EXPLAIN'];
// Espaços e comentários do começo: "-- ...", "# ..." e "/* ... */". O "/*!" e o "/*+" do MySQL não são tirados:
// o servidor executa o que está dentro deles, então a consulta que começa assim é recusada.
const INICIO_IGNORADO = /^(?:\s+|--[^\n]*(?:\n|$)|#[^\n]*(?:\n|$)|\/\*(?![!+])[\s\S]*?\*\/)*/;
const TIMEOUT_MS = 30000;
const CODIGO_RECUSADA = 2;
const CODIGO_ERRO = 1;

export function primeiroComando(sql) {
  const resto = sql.replace(INICIO_IGNORADO, '');
  const palavra = /^[A-Za-z]+/.exec(resto);
  return palavra ? palavra[0].toUpperCase() : '';
}

export function permitida(sql) {
  return COMANDOS_PERMITIDOS.includes(primeiroComando(sql));
}

export function formatar(linhas) {
  if (!Array.isArray(linhas) || linhas.length <= MAXIMO_DE_LINHAS) {
    return JSON.stringify(linhas, null, 1);
  }
  const cortadas = linhas.length - MAXIMO_DE_LINHAS;
  return `${JSON.stringify(linhas.slice(0, MAXIMO_DE_LINHAS), null, 1)}\n(${cortadas} linhas a mais foram cortadas)`;
}

async function conectar() {
  const mysql = (await import('mysql2/promise')).default;
  return mysql.createConnection({
    host: process.env.QA_BANCO_HOST,
    port: Number(process.env.QA_BANCO_PORTA || 3306),
    database: process.env.QA_BANCO_SCHEMA,
    user: process.env.QA_BANCO_USUARIO,
    password: process.env.QA_BANCO_SENHA,
    multipleStatements: false,
    ssl: { rejectUnauthorized: false },
  });
}

async function consultar(sql) {
  const conexao = await conectar();
  try {
    await conexao.query(`SET SESSION MAX_EXECUTION_TIME = ${TIMEOUT_MS}`);
    await conexao.query('START TRANSACTION READ ONLY');
    const [linhas] = await conexao.query({ sql, timeout: TIMEOUT_MS });
    return linhas;
  } finally {
    await conexao.query('ROLLBACK').catch(() => undefined);
    await conexao.end();
  }
}

async function main(argumentos) {
  const sql = argumentos.join(' ');
  if (!permitida(sql)) {
    console.error(`consulta recusada: só ${COMANDOS_PERMITIDOS.join(', ')}, depois de espaços e comentários`);
    return CODIGO_RECUSADA;
  }
  console.log(formatar(await consultar(sql)));
  return 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = await main(process.argv.slice(2)).catch((erro) => {
    console.error(`erro na consulta: ${erro.message}`);
    return CODIGO_ERRO;
  });
}

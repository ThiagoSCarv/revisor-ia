// Consulta só de leitura ao banco do ERP, para o tester conferir o que a tela gravou.
// Uso: node consultar.mjs "SELECT ..."
// A trava de verdade é o usuário MySQL só de leitura (QA_BANCO_USUARIO) e a transação READ ONLY; a checagem do
// primeiro comando é a primeira barreira, para o tester nem tentar escrever. A transação READ ONLY não impede trava
// de linha (SELECT ... FOR UPDATE), que seguraria as telas do ERP: essas cláusulas são recusadas em qualquer lugar.
// O resultado é lido em fluxo e a leitura para na linha 201, para um SELECT * grande não estourar a memória. Envolver
// a consulta em SELECT * FROM (...) LIMIT 201 não serve: quebra SHOW, EXPLAIN e consulta com ";" ou "--" no fim.
import { pathToFileURL } from 'node:url';

export const MAXIMO_DE_LINHAS = 200;
const COMANDOS_PERMITIDOS = ['SELECT', 'WITH', 'SHOW', 'EXPLAIN'];
const ENTRE_PALAVRAS = String.raw`(?:\s|\/\*[\s\S]*?\*\/)+`;
const TRAVA_DE_LINHA = new RegExp(
  String.raw`\bFOR${ENTRE_PALAVRAS}(?:UPDATE|SHARE)\b|\bLOCK${ENTRE_PALAVRAS}IN${ENTRE_PALAVRAS}SHARE${ENTRE_PALAVRAS}MODE\b`,
  'i',
);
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
  return COMANDOS_PERMITIDOS.includes(primeiroComando(sql)) && !TRAVA_DE_LINHA.test(sql);
}

// Lê do fluxo até MAXIMO_DE_LINHAS + 1: a linha a mais só diz que o resultado foi cortado.
export async function primeirasLinhas(fluxo) {
  const linhas = [];
  for await (const linha of fluxo) {
    linhas.push(linha);
    if (linhas.length > MAXIMO_DE_LINHAS) break;
  }
  return linhas;
}

export function formatar(linhas) {
  if (linhas.length <= MAXIMO_DE_LINHAS) {
    return JSON.stringify(linhas, null, 1);
  }
  const aviso = `(a consulta tem mais de ${MAXIMO_DE_LINHAS} linhas: só as ${MAXIMO_DE_LINHAS} primeiras foram mostradas)`;
  return `${JSON.stringify(linhas.slice(0, MAXIMO_DE_LINHAS), null, 1)}\n${aviso}`;
}

async function conectar() {
  const mysql = (await import('mysql2/promise')).default;
  // O certificado não é conferido: o host é o container de saída da rodada (saida, B-D9), que repassa a conexão
  // ao MySQL, e o nome dele não casa com o do certificado do servidor.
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
    return await primeirasLinhas(conexao.connection.query({ sql, timeout: TIMEOUT_MS }).stream());
  } finally {
    // Fecha sem esperar o resto do resultado; ao cair a conexão, o servidor desfaz a transação.
    conexao.destroy();
  }
}

async function main(argumentos) {
  const sql = argumentos.join(' ');
  if (!permitida(sql)) {
    console.error(`consulta recusada: só ${COMANDOS_PERMITIDOS.join(', ')}, depois de espaços e comentários, `
      + 'e sem FOR UPDATE, FOR SHARE ou LOCK IN SHARE MODE');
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

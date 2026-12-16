// Configuração dos testes que o tester escreve em $QA_PASTA_RODADA/tests. O navegador é visível (headless: false)
// na tela virtual :99, que o noVNC mostra no host. Um teste por vez, para a tela mostrar um navegador só.
// O login fica só no projeto setup (entrar.spec.ts), sem trace, vídeo nem print: o trace grava o que é digitado, e
// a senha num trace.zip faz a conferência de credenciais descartar a publicação inteira. Os casos dependem do setup
// e começam com a sessão que ele grava (a mesma que o MCP do Playwright carrega).
import path from 'node:path';
import { defineConfig } from '@playwright/test';

const pastaDaRodada = process.env.QA_PASTA_RODADA ?? '/rodada';
export default defineConfig({
  testDir: path.join(pastaDaRodada, 'tests'),
  outputDir: path.join(pastaDaRodada, 'resultados'),
  workers: 1,
  fullyParallel: false,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: path.join(pastaDaRodada, 'relatorio-playwright') }]],
  use: {
    baseURL: process.env.QA_ERP_URL,
    headless: false,
    viewport: { width: 1600, height: 900 },
    video: 'retain-on-failure',
    screenshot: 'on',
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'setup',
      testMatch: /entrar\.spec\.ts/,
      use: { trace: 'off', video: 'off', screenshot: 'off' },
    },
    {
      name: 'casos',
      testIgnore: /entrar\.spec\.ts/,
      dependencies: ['setup'],
      use: { storageState: '/tmp/sessao.json' },
    },
  ],
});

// Configuração dos testes que o tester escreve em $QA_PASTA_RODADA/tests. O navegador é visível (headless: false)
// na tela virtual :99, que o noVNC mostra no host. Um teste por vez, para a tela mostrar um navegador só.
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
});

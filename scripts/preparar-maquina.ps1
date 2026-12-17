# Prepara esta máquina para rodar o revisor pelo PyCharm: confere o Git e o Docker, monta as quatro imagens e cria
# os volumes de cache do ERP. Rode de novo depois de atualizar o repositório: o cache do Docker deixa rápido.
# Nunca pede nem grava credencial: o revisor.env é preenchido à mão (README, seção "Rodar pelo PyCharm").
#
# Uso, numa janela do PowerShell na pasta do projeto:
#   powershell -ExecutionPolicy Bypass -File scripts\preparar-maquina.ps1
param(
    [string]$ClaudeCodeVersao = '2.1.346'
)
$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot

function Exigir-Comando([string]$nome, [string]$comoInstalar) {
    if (-not (Get-Command $nome -ErrorAction SilentlyContinue)) {
        throw "Falta o ${nome}: $comoInstalar"
    }
}

function Rodar-Docker([string]$descricao, [string[]]$argumentos) {
    Write-Host "==> $descricao"
    & docker @argumentos
    if ($LASTEXITCODE -ne 0) {
        throw "Falhou: docker $($argumentos -join ' ')"
    }
}

function Montar-Imagem([string]$imagem, [string]$pasta, [string[]]$extras) {
    Rodar-Docker "imagem $imagem" (@('build', '-t', $imagem) + $extras + @((Join-Path $raiz $pasta)))
}

Exigir-Comando 'git' 'instale o Git for Windows (https://git-scm.com/download/win)'
Exigir-Comando 'docker' 'instale o Docker Desktop (https://www.docker.com/products/docker-desktop/)'
& docker version --format '{{.Server.Version}}' | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw 'O Docker não respondeu: abra o Docker Desktop, espere ele ficar pronto e rode de novo'
}

$versao = @('--build-arg', "CLAUDE_CODE_VERSAO=$ClaudeCodeVersao")
Montar-Imagem 'revisor-ia-agente:fase1' 'agente' $versao
Montar-Imagem 'revisor-ia-tester:fase1' 'tester' $versao
Montar-Imagem 'revisor-ia-erp-qa:fase1' 'erp-qa' @()
Montar-Imagem 'revisor-ia-saida-qa:fase1' 'saida-qa' @()
Rodar-Docker 'volume do cache do Maven' @('volume', 'create', 'revisor-maven')
Rodar-Docker 'volume do cache do npm' @('volume', 'create', 'revisor-node')

Write-Host ''
Write-Host 'Máquina pronta. Agora preencha o revisor.env e clique em Executar no PyCharm.'

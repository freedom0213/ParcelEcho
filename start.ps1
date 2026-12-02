param([switch]$Setup)
$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
$frontend = Join-Path $PSScriptRoot 'frontend'
$python = Join-Path $backend '.venv/Scripts/python.exe'

function Invoke-Checked {
    param([string]$Program, [string[]]$Parameters)
    & $Program @Parameters
    if ($LASTEXITCODE -ne 0) { throw "$Program exited with code $LASTEXITCODE" }
}

# 初次启动准备项目内的依赖和页面；修改前端后用 -Setup 重新构建。
if ($Setup -or !(Test-Path -LiteralPath $python) -or
    !(Test-Path -LiteralPath (Join-Path $frontend 'dist/index.html'))) {
    Push-Location -LiteralPath $backend
    try {
        if (!(Test-Path -LiteralPath $python)) {
            Invoke-Checked -Program 'python' -Parameters @('-m', 'venv', '.venv')
        }
        Invoke-Checked -Program $python -Parameters @('-m', 'pip', 'install', '-r', 'requirements.txt')
    } finally { Pop-Location }
    Push-Location -LiteralPath $frontend
    try {
        Invoke-Checked -Program 'npm.cmd' -Parameters @('ci', '--no-audit', '--no-fund')
        Invoke-Checked -Program 'npm.cmd' -Parameters @('run', 'build')
    } finally { Pop-Location }
}

Push-Location -LiteralPath $backend
try {
    Write-Host 'ParcelEcho: http://127.0.0.1:8765/login'
    Invoke-Checked -Program $python -Parameters @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8765')
} finally { Pop-Location }

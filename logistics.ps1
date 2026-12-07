param(
    [ValidateSet('advance', 'reset')]
    [string]$Action = 'advance',
    [ValidateSet('PE-1001', 'PE-1002', 'PE-1003', 'PE-1004', 'PE-1005', 'PE-2001')]
    [string]$Order = 'PE-1001'
)
$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
Push-Location -LiteralPath $backend
try {
    & .\.venv\Scripts\python.exe -m demo.tracking $Action --order $Order
    $result = $LASTEXITCODE
} finally { Pop-Location }
exit $result

param(
    [Parameter(Mandatory)]
    [ValidateRange(1, 2147483647)]
    [int]$Ticket,
    [Parameter(Mandatory)]
    [ValidateSet('found', 'missing')]
    [string]$Result
)
$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
Push-Location -LiteralPath $backend
try {
    & .\.venv\Scripts\python.exe -m demo.station_feedback --ticket $Ticket --result $Result
    $resultCode = $LASTEXITCODE
} finally { Pop-Location }
exit $resultCode

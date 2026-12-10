$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Python environment not found. Run .\scripts\setup.ps1 first."
}

$bindHost = "127.0.0.1"
$port = "8000"
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        if ($_ -match '^\s*APP_HOST\s*=\s*(.+?)\s*$') { $bindHost = $Matches[1] }
        if ($_ -match '^\s*APP_PORT\s*=\s*(.+?)\s*$') { $port = $Matches[1] }
    }
}

& $python -m uvicorn app.main:app --host $bindHost --port $port

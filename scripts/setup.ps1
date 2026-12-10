$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $root

python (Join-Path $PSScriptRoot "setup.py") @args

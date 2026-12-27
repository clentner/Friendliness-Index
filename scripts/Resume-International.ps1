$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = (Get-Location).Path
if (!$env:FI_WRANGLER) { $env:FI_WRANGLER = (Get-Command wrangler.cmd).Source }
$python = if ($env:FI_PYTHON) { $env:FI_PYTHON } else { 'python' }
& $python -u -m scripts.international --deploy
exit $LASTEXITCODE

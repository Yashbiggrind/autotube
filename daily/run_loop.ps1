param(
  [switch]$Once,
  [switch]$NoUpload,
  [int]$Interval = 3600
)
$ErrorActionPreference = "Stop"
$ROOT = Split-Path -Parent $PSScriptRoot
$PY = Join-Path $ROOT ".venv\Scripts\python.exe"
if (-not (Test-Path $PY)) { $PY = "python" }
Set-Location $ROOT

$log = Join-Path $ROOT "daily\auto_cycle.log"
$argsList = @((Join-Path $ROOT "daily\auto_cycle.py"), "--interval", "$Interval")
if ($Once) { $argsList += "--once" }
if ($NoUpload) { $argsList += "--no-upload" }

Write-Host "Starting AutoTube autonomous loop. Log: $log" -ForegroundColor Cyan
& $PY @argsList 2>&1 | Tee-Object -FilePath $log -Append

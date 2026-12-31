param(
  [string]$Topic = "",
  [string]$Mp4 = "",
  [switch]$SkipUpload
)
$ErrorActionPreference = "Stop"
$ROOT = Split-Path -Parent $PSScriptRoot
$PY = Join-Path $ROOT ".venv\Scripts\python.exe"
if (-not (Test-Path $PY)) { $PY = "python" }
Set-Location $ROOT

if ($Topic -ne "") {
    Write-Host "1) Generating job spec for topic: $Topic" -ForegroundColor Cyan
    & $PY "daily\make_spec.py" $Topic
    if ($LASTEXITCODE -ne 0) { throw "make_spec failed" }
}

Write-Host "2) Generating voice + SFX + captions..." -ForegroundColor Cyan
& $PY "daily\make_audio.py"
if ($LASTEXITCODE -ne 0) { throw "make_audio failed" }

Write-Host "3) Assembling final video..." -ForegroundColor Cyan
$argsList = @("daily\assemble_video.py")
if ($Mp4 -ne "") { $argsList += @("--mp4", $Mp4) }
& $PY @argsList
if ($LASTEXITCODE -ne 0) { throw "assemble failed" }

if (-not $SkipUpload) {
    Write-Host "4) Uploading to YouTube..." -ForegroundColor Cyan
    & $PY "daily\upload_daily.py"
    if ($LASTEXITCODE -ne 0) { throw "upload failed" }
}
Write-Host "ALL DONE." -ForegroundColor Green

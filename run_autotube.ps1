$ErrorActionPreference = 'Continue'
$AT = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $AT
$env:PYTHONIOENCODING = 'utf-8'
$PY = Join-Path $AT '.venv\Scripts\python.exe'
if (-not (Test-Path $PY)) { $PY = 'python' }

$logDir = Join-Path $AT 'output\automation_logs'
New-Item $logDir -ItemType Directory -Force | Out-Null
$log = Join-Path $logDir ((Get-Date -Format 'yyyy-MM-dd_HH-mm-ss') + '.log')
function L($m) { ((Get-Date).ToString('s') + ' ' + $m) | Out-File $log -Append -Encoding UTF8 }

# 1) Normal run: pick a trending topic, write the script with the LLM chain, render, upload.
L 'RUN START: trend-driven pipeline'
& $PY pipeline.py 2>&1 | Out-File $log -Append -Encoding UTF8
$rc = $LASTEXITCODE
L "trend pipeline exit=$rc"

# 2) Safety net: if every LLM or the trend sources failed, publish a stored storyboard instead.
if ($rc -ne 0) {
    L 'trend pipeline failed -> using a stored storyboard'
    $names = @('demo','sneeze','zombie','sleep','caffeine','dehydration','noise','lie')
    $pool = @($names | ForEach-Object { Join-Path $AT ($_ + '_storyboard.json') } | Where-Object { Test-Path $_ })
    if ($pool.Count -gt 0) {
        $counter = Join-Path $AT 'output\.storyboard_counter'
        $idx = 0
        if (Test-Path $counter) { try { $idx = [int]((Get-Content $counter -Raw).Trim()) } catch { $idx = 0 } }
        $sb = $pool[$idx % $pool.Count]
        ($idx + 1) | Out-File $counter -Encoding ASCII -NoNewline
        L ('fallback storyboard: ' + (Split-Path $sb -Leaf))
        & $PY pipeline.py --storyboard $sb 2>&1 | Out-File $log -Append -Encoding UTF8
        L "fallback exit=$LASTEXITCODE"
    } else {
        L 'no stored storyboards found'
    }
}
L 'RUN END'
param([string]$Topic = "", [string]$Folder = "")
$AT = Join-Path $HOME 'AutoTube'
$PY = Join-Path $AT '.venv\Scripts\python.exe'
Set-Location $AT
if ($Topic -ne "") { & $PY story_engine.py $Topic --seconds 40 --ratio 9:16 }
if ($Folder -eq "") {
    $d = Get-ChildItem (Join-Path $AT 'output\stories') -Directory | Where-Object { $_.Name -notlike '_*' } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    $Folder = $d.FullName
}
Write-Host "Story folder: $Folder" -ForegroundColor Cyan
Start-Process explorer.exe $Folder
for ($i = 1; $i -le 4; $i++) {
    $clip = Join-Path $Folder "clip_$i.mp4"
    Get-Content (Join-Path $Folder "clip_${i}_prompt.txt") -Raw | Set-Clipboard
    Write-Host "`nClip $i prompt is on your clipboard." -ForegroundColor Green
    if ($i -gt 1) { Write-Host ("Upload lastframe_" + ($i - 1) + ".png as the start image.") -ForegroundColor Yellow }
    Write-Host "Generate it, save it as clip_$i.mp4 in the story folder, then press Enter."
    while ($true) {
        Read-Host | Out-Null
        if (Test-Path $clip) { break }
        Write-Host "clip_$i.mp4 is not in the folder yet." -ForegroundColor Red
    }
    $last = Join-Path $Folder "lastframe_$i.png"
    ffmpeg -y -loglevel error -sseof -0.5 -i $clip -frames:v 1 -update 1 $last
    if (Test-Path $last) { Write-Host "Saved lastframe_$i.png" -ForegroundColor Green }
}
& $PY story_finish.py $Folder
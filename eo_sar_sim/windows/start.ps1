Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot "python\python.exe"
if (-not (Test-Path $py)) { Write-Host "Esegui prima SETUP.bat"; exit 1 }
Start-Process "http://127.0.0.1:8765"
& $py -I "eo_sar_sim\web_ui.py"

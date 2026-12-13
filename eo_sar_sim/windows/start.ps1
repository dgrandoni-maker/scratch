Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot "python\python.exe"
if (-not (Test-Path $py)) { Write-Host "Esegui prima SETUP.bat (oppure IMPORTA_DATI.bat, che copia Python da una vecchia installazione)"; exit 1 }
# dati utente fuori dalla cartella del programma (dati\): al primo avvio ci sposta quelli rimasti in eo_sar_sim\
$dm = Join-Path $PSScriptRoot "eo_sar_sim\tools\datamgr.py"
if (Test-Path $dm) { & $py -I $dm migrate --root $PSScriptRoot }
$vf = Join-Path $PSScriptRoot "eo_sar_sim\VERSION"; if (Test-Path $vf) { Write-Host ("EO/SAR Simulator versione " + (Get-Content $vf -Raw).Trim()) }
Start-Process "http://127.0.0.1:8765"
& $py -I "eo_sar_sim\web_ui.py"

Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot "python\python.exe"
if (-not (Test-Path $py)) { Write-Host "Esegui prima SETUP.bat"; exit 1 }
Set-Location "eo_sar_sim"
& $py -I run_tests.py -v

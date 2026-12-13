# Copia in questa installazione (cartella dati\) i run, gli scenari, i set di AOI e i set di profili di un'altra installazione.
# Si puo' indicare la vecchia cartella trascinandola sopra IMPORTA_DATI.bat; altrimenti si apre la finestra per sceglierla.
# La vecchia installazione non viene modificata.
param([string]$From)
# Errori: i comandi critici hanno -ErrorAction Stop; per Python si controlla $LASTEXITCODE (con "Stop" globale PowerShell 5.1 tratterebbe come errore ogni riga su stderr).
$ErrorActionPreference = "Continue"; Set-Location $PSScriptRoot; $root = $PSScriptRoot
if (-not $From) {
  Add-Type -AssemblyName System.Windows.Forms
  $d = New-Object System.Windows.Forms.FolderBrowserDialog
  $d.Description = "Scegli la cartella della vecchia installazione (quella che contiene eo_sar_sim)"
  if ($d.ShowDialog() -ne "OK") { exit 0 }; $From = $d.SelectedPath
}
$py = Join-Path $root "python\python.exe"
if (-not (Test-Path $py)) {
  $old = @((Join-Path $From "python"), (Join-Path $From "..\python")) | Where-Object { Test-Path (Join-Path $_ "python.exe") } | Select-Object -First 1
  if ($old) { Write-Host "Copio Python portatile dalla vecchia installazione (cosi' SETUP.bat non serve)..."; Copy-Item $old (Join-Path $root "python") -Recurse }
  else { Write-Host "Python non installato qui: esegui prima SETUP.bat."; exit 1 }
}
& $py -I (Join-Path $root "eo_sar_sim\tools\datamgr.py") import --root $root --from $From
if ($LASTEXITCODE -eq 0) { Write-Host ""; Write-Host "Fatto. Avvia START.bat: i run importati sono nell'elenco 'Run precedenti'." }

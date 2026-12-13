# Aggiorna il simulatore da un pacchetto completo EO_SAR_Simulator_v*.zip.
# Prima salva la versione installata in versioni\ (per RIPRISTINA.bat). Non tocca python\ e dati\ (run, scenari, set AOI e profili).
param([string]$Zip)
# Errori: i comandi critici hanno -ErrorAction Stop; per Python si controlla $LASTEXITCODE (con "Stop" globale PowerShell 5.1 tratterebbe come errore ogni riga su stderr).
$ErrorActionPreference = "Continue"; Set-Location $PSScriptRoot; $root = $PSScriptRoot
$py = Join-Path $root "python\python.exe"

function Get-Ver([string]$base) { $f = Join-Path $base "eo_sar_sim\VERSION"; if (Test-Path $f) { return (Get-Content $f -Raw).Trim() } else { return "senza-versione" } }
function Test-UiRunning { try { $c = New-Object Net.Sockets.TcpClient; $c.Connect("127.0.0.1", 8765); $c.Close(); return $true } catch { return $false } }
function Remove-Junctions([string]$prog) {
  # collegamenti (junction) verso dati\ creati da RIPRISTINA per le versioni vecchie: si tolgono solo i collegamenti, mai i dati
  if (-not (Test-Path $prog)) { return }
  Get-ChildItem $prog -Directory -Force | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint } | ForEach-Object { cmd /c rmdir "$($_.FullName)" | Out-Null }
}
function Backup-Program([string]$root, [string]$dest) {
  New-Item -ItemType Directory $dest -Force | Out-Null
  foreach ($n in "eo_sar_sim", "input") { $p = Join-Path $root $n; if (Test-Path $p) { Copy-Item $p (Join-Path $dest $n) -Recurse -Force } }
  Get-ChildItem $root -File | Where-Object { $_.Extension -in ".bat", ".ps1", ".txt", ".md" } | Copy-Item -Destination $dest -Force
}

if (-not (Test-Path $py)) { Write-Host "Python non installato qui: esegui prima SETUP.bat."; exit 1 }
if (-not $Zip) {
  $c = @(Get-ChildItem $root -Filter "EO_SAR_Simulator_v*.zip" -ErrorAction SilentlyContinue) + @(Get-ChildItem (Join-Path $env:USERPROFILE "Downloads") -Filter "EO_SAR_Simulator_v*.zip" -ErrorAction SilentlyContinue)
  $z = $c | Sort-Object LastWriteTime -Descending | Select-Object -First 1
  if ($z) { $Zip = $z.FullName }
}
if (-not $Zip -or -not (Test-Path $Zip)) { Write-Host "Non trovo il pacchetto. Trascina EO_SAR_Simulator_vX.zip sopra AGGIORNA.bat, oppure mettilo in questa cartella o in Download."; exit 1 }
if (Test-UiRunning) { Write-Host "L'interfaccia e' aperta: chiudi la finestra di START.bat e rilancia AGGIORNA.bat."; exit 1 }

$tmp = Join-Path $env:TEMP ("eo_sar_upd_" + [guid]::NewGuid().ToString("N").Substring(0, 8))
Write-Host "Estraggo $Zip ..."
try { Expand-Archive $Zip -DestinationPath $tmp -Force -ErrorAction Stop } catch { Write-Host "Impossibile estrarre il pacchetto: $($_.Exception.Message)"; exit 1 }
$new = $tmp
if (-not (Test-Path (Join-Path $new "eo_sar_sim"))) { $s = Get-ChildItem $tmp -Directory | Where-Object { Test-Path (Join-Path $_.FullName "eo_sar_sim") } | Select-Object -First 1; if ($s) { $new = $s.FullName } }
if (-not (Test-Path (Join-Path $new "eo_sar_sim\VERSION"))) { Write-Host "Il file non e' un pacchetto completo del simulatore (manca eo_sar_sim\VERSION)."; Remove-Item $tmp -Recurse -Force; exit 1 }
$vOld = Get-Ver $root; $vNew = Get-Ver $new
Write-Host ""; Write-Host "Versione installata: $vOld    nuova: $vNew"
if ($vOld -eq $vNew) { if ((Read-Host "E' la stessa versione: reinstallare comunque? (s/n)") -ne "s") { Remove-Item $tmp -Recurse -Force; exit 0 } }

$dm = Join-Path $new "eo_sar_sim\tools\datamgr.py"
$chg = & $py -I $dm changed --root $root
if ($chg) { Write-Host "File del programma modificati a mano dopo l'installazione (restano nel backup):"; $chg | ForEach-Object { Write-Host "  $_" } }

Remove-Junctions (Join-Path $root "eo_sar_sim")
# 1) i dati ancora dentro eo_sar_sim\ (vecchia struttura) vanno in dati\
& $py -I $dm migrate --root $root --manifest (Join-Path $new "eo_sar_sim\MANIFEST.json")
if ($LASTEXITCODE -ne 0) { Write-Host "Spostamento dei dati non riuscito: aggiornamento annullato, nulla e' stato cambiato nel programma."; exit 1 }
# 2) backup della versione installata
$bk = Join-Path $root ("versioni\v" + $vOld + "_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
Write-Host "Backup della versione $vOld in $bk ..."
try { Backup-Program $root $bk } catch { Write-Host "Backup non riuscito ($($_.Exception.Message)): aggiornamento annullato, il programma non e' stato toccato."; exit 1 }
# 3) sostituzione del programma (python\ e dati\ restano)
try {
  foreach ($n in "eo_sar_sim", "input") { $p = Join-Path $root $n; if (Test-Path $p) { Remove-Item $p -Recurse -Force -ErrorAction Stop }; Copy-Item (Join-Path $new $n) $p -Recurse -ErrorAction Stop }
  Get-ChildItem $new -File | Copy-Item -Destination $root -Force -ErrorAction Stop
} catch {
  # qualcosa e' rimasto bloccato (file aperto?): rimetto la versione salvata, cosi' il programma non resta a meta'
  Write-Host "Sostituzione non riuscita: $($_.Exception.Message)"; Write-Host "Rimetto la versione $vOld dal backup..."
  foreach ($n in "eo_sar_sim", "input") { $p = Join-Path $root $n; if (Test-Path (Join-Path $bk $n)) { Remove-Item $p -Recurse -Force -ErrorAction SilentlyContinue; Copy-Item (Join-Path $bk $n) $p -Recurse -Force } }
  Write-Host "Versione $vOld rimessa. Chiudi i file aperti del simulatore (Explorer, XLSX) e riprova."; exit 1
}
# 4) librerie Python (solo se ne serve una nuova)
& $py -I -c "import pandas, numpy, yaml, jsonschema, xlsxwriter, tzdata" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Host "Installo le librerie mancanti..."; & $py -m pip install --no-warn-script-location pandas numpy pyyaml jsonschema xlsxwriter tzdata }
Remove-Item $tmp -Recurse -Force
Write-Host ""; Write-Host "Aggiornato alla versione $vNew. Per tornare indietro: RIPRISTINA.bat (backup in versioni\)."
$cl = Join-Path $root "eo_sar_sim\CHANGELOG.md"
if (Test-Path $cl) { Write-Host ""; Write-Host "Novita':"; $on = $false; foreach ($l in Get-Content $cl -Encoding UTF8) { if ($l -match '^## ') { if ($on) { break }; $on = $true; Write-Host $l; continue }; if ($on -and $l) { Write-Host $l } } }

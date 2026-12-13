# Rimette una versione salvata in versioni\ da AGGIORNA.bat (o da un ripristino precedente). Non tocca python\ e dati\.
# Errori: i comandi critici hanno -ErrorAction Stop; per Python si controlla $LASTEXITCODE (con "Stop" globale PowerShell 5.1 tratterebbe come errore ogni riga su stderr).
$ErrorActionPreference = "Continue"; Set-Location $PSScriptRoot; $root = $PSScriptRoot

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

$vers = @(Get-ChildItem (Join-Path $root "versioni") -Directory -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName "eo_sar_sim") } | Sort-Object Name -Descending)
if (-not $vers) { Write-Host "Non ci sono versioni salvate in versioni\ (si creano con AGGIORNA.bat)."; exit 1 }
if (Test-UiRunning) { Write-Host "L'interfaccia e' aperta: chiudi la finestra di START.bat e rilancia RIPRISTINA.bat."; exit 1 }
Write-Host "Versione installata: $(Get-Ver $root)"; Write-Host "Versioni salvate:"
for ($i = 0; $i -lt $vers.Count; $i++) { Write-Host ("  {0}) {1}   (versione {2})" -f ($i + 1), $vers[$i].Name, (Get-Ver $vers[$i].FullName)) }
$k = Read-Host "Numero della versione da rimettere (invio per annullare)"
if (-not $k) { exit 0 }
$n_ = 0; if (-not [int]::TryParse($k, [ref]$n_) -or $n_ -lt 1 -or $n_ -gt $vers.Count) { Write-Host "Numero non valido."; exit 1 }
$sel = $vers[$n_ - 1]
Remove-Junctions (Join-Path $root "eo_sar_sim")
$bk = Join-Path $root ("versioni\v" + (Get-Ver $root) + "_" + (Get-Date -Format "yyyyMMdd_HHmmss") + "_prima-del-ripristino")
Write-Host "Salvo la versione attuale in $bk ..."
try { Backup-Program $root $bk } catch { Write-Host "Backup non riuscito ($($_.Exception.Message)): ripristino annullato."; exit 1 }
try {
  foreach ($n in "eo_sar_sim", "input") { $p = Join-Path $root $n; if (Test-Path (Join-Path $sel.FullName $n)) { if (Test-Path $p) { Remove-Item $p -Recurse -Force -ErrorAction Stop }; Copy-Item (Join-Path $sel.FullName $n) $p -Recurse -ErrorAction Stop } }
} catch {
  Write-Host "Ripristino non riuscito: $($_.Exception.Message). Rimetto la versione di prima..."
  foreach ($n in "eo_sar_sim", "input") { $p = Join-Path $root $n; if (Test-Path (Join-Path $bk $n)) { Remove-Item $p -Recurse -Force -ErrorAction SilentlyContinue; Copy-Item (Join-Path $bk $n) $p -Recurse -Force } }
  exit 1
}
# Le versioni precedenti alla 2.14 cercano i dati dentro eo_sar_sim\: li collego a dati\ senza copiarli
if (-not (Test-Path (Join-Path $root "eo_sar_sim\simulator\paths.py"))) {
  foreach ($n in "output", "scenarios", "aoi_sets", "profile_sets") {
    $d = Join-Path $root "dati\$n"; New-Item -ItemType Directory $d -Force | Out-Null
    $p = Join-Path $root "eo_sar_sim\$n"
    if (Test-Path $p) { Get-ChildItem $p -File | Where-Object { -not (Test-Path (Join-Path $d $_.Name)) } | Copy-Item -Destination $d; Remove-Item $p -Recurse -Force }
    cmd /c mklink /J "$p" "$d" | Out-Null
  }
  Write-Host "Versione precedente alla 2.14: i dati restano in dati\ e sono collegati dentro eo_sar_sim\."
}
Write-Host "Ripristinata la versione $(Get-Ver $root). Avvia START.bat."

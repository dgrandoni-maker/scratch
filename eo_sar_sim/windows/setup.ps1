# One-time setup, no administrator rights: downloads portable Python (embeddable zip) into .\python and installs the libraries there.
$ErrorActionPreference = "Stop"; Set-Location $PSScriptRoot
$ver = "3.12.8"; $py = Join-Path $PSScriptRoot "python"
if (-not (Test-Path "$py\python.exe")) {
  Write-Host "Scarico Python $ver portatile..."
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  Invoke-WebRequest "https://www.python.org/ftp/python/$ver/python-$ver-embed-amd64.zip" -OutFile "python.zip" -UseBasicParsing
  Expand-Archive "python.zip" -DestinationPath $py -Force; Remove-Item "python.zip"
  $pth = Get-ChildItem "$py\python*._pth" | Select-Object -First 1
  (Get-Content $pth) -replace '^#\s*import site', 'import site' | Set-Content $pth      # enables site-packages
  Invoke-WebRequest "https://bootstrap.pypa.io/get-pip.py" -OutFile "get-pip.py" -UseBasicParsing
  & "$py\python.exe" get-pip.py --no-warn-script-location; Remove-Item "get-pip.py"
}
Write-Host "Installo le librerie..."
& "$py\python.exe" -m pip install --no-warn-script-location pandas numpy pyyaml jsonschema xlsxwriter tzdata
Write-Host "Setup completato. Ora usa START.bat"

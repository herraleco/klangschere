# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
# Baut die Exe neu. Braucht uv (https://docs.astral.sh/uv/), lädt beim ersten Mal die Pakete aus dem Internet.
$ErrorActionPreference = "Stop"; Set-Location $PSScriptRoot
if (-not (Test-Path .venv\Scripts\python.exe)) {
  uv venv --python 3.13 .venv; if ($LASTEXITCODE) { exit 1 }
  uv pip install --python .venv\Scripts\python.exe -r pakete.txt; if ($LASTEXITCODE) { exit 1 }
}
& .venv\Scripts\python.exe -X utf8 lizenzen.py; if ($LASTEXITCODE) { exit 1 }
& .venv\Scripts\pyinstaller.exe --noconfirm --log-level ERROR app.spec; if ($LASTEXITCODE) { exit 1 }
Write-Host "Fertig: dist\Klangschere.exe"

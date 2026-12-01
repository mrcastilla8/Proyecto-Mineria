#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
Set-Location $root
foreach ($module in @('md1','md2','md3','md4')) { New-Item -ItemType Directory -Force "backend/app/modules/$module" | Out-Null }
python -m venv .venv
if ($LASTEXITCODE) { throw 'No se pudo crear el entorno Python' }
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.lock.txt
if ($LASTEXITCODE) { throw 'Falló instalación Python' }
Push-Location frontend
try { npm ci; if ($LASTEXITCODE) { throw 'Falló npm ci' }; npm run build; if ($LASTEXITCODE) { throw 'Falló build' } } finally { Pop-Location }

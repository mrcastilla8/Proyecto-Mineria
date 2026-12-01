#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
Set-Location $root
python -m venv .venv
if ($LASTEXITCODE) { throw 'No se pudo crear el entorno Python' }
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
if ($LASTEXITCODE) { throw 'Falló instalación Python' }
Push-Location frontend
try { npm ci; if ($LASTEXITCODE) { throw 'Falló npm ci' }; npm run build; if ($LASTEXITCODE) { throw 'Falló build' } } finally { Pop-Location }

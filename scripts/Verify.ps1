#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
try {
  & "$PSScriptRoot/Start.ps1"
  & "$PSScriptRoot/Check.ps1"
  Push-Location "$root/frontend"
  try { npm run test:e2e; if ($LASTEXITCODE) { throw 'Falló el recorrido Playwright' } } finally { Pop-Location }
  & "$PSScriptRoot/Measure.ps1"
} finally {
  & "$PSScriptRoot/Stop.ps1"
}

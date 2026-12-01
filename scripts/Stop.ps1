#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
$state = Join-Path (Split-Path $PSScriptRoot) '.runtime/processes.json'
if (!(Test-Path $state)) { Write-Output 'No hay sesión registrada'; exit 0 }
foreach ($record in @(Get-Content $state -Raw | ConvertFrom-Json)) {
  $process = Get-Process -Id $record.Id -ErrorAction SilentlyContinue
  if ($process -and $process.StartTime.ToUniversalTime().ToString('o') -eq $record.Started) { Stop-Process -Id $record.Id }
}
Remove-Item -LiteralPath $state

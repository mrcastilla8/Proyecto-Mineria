#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/ProcessTree.ps1"
$state = Join-Path (Split-Path $PSScriptRoot) '.runtime/processes.json'
if (!(Test-Path $state)) { Write-Output 'No hay sesión registrada'; return }
foreach ($record in @(Get-Content $state -Raw | ConvertFrom-Json)) {
  $tree = @(Get-ProjectProcessTree $record)
  [array]::Reverse($tree)
  foreach ($entry in $tree) {
    $process = Get-Process -Id $entry.Id -ErrorAction SilentlyContinue
    if ($process -and $process.StartTime.ToUniversalTime().Ticks -eq $entry.Started.Ticks) { Stop-Process -Id $entry.Id }
  }
}
Remove-Item -LiteralPath $state


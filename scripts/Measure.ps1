#Requires -Version 7.0
param([int]$Samples = 30)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/ProcessTree.ps1"
if ($Samples -lt 10 -or $Samples -gt 1000) { throw 'Samples debe estar entre 10 y 1000' }
$root = Split-Path $PSScriptRoot
$state = Join-Path $root '.runtime/processes.json'
if (!(Test-Path $state)) { throw 'Ejecute Start.ps1 primero' }
$latencies = @()
for ($i = 0; $i -lt $Samples; $i++) {
  $watch = [Diagnostics.Stopwatch]::StartNew()
  $health = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health'
  $watch.Stop()
  $latencies += $watch.Elapsed.TotalMilliseconds
}
$sorted = @($latencies | Sort-Object)
$memory = foreach ($record in @(Get-Content $state -Raw | ConvertFrom-Json)) {
  $tree = @(Get-ProjectProcessTree $record)
  $working = ($tree | ForEach-Object { $_.Process.WorkingSet64 } | Measure-Object -Sum).Sum
  $privateBytes = ($tree | ForEach-Object { $_.Process.PrivateMemorySize64 } | Measure-Object -Sum).Sum
  @{role=$record.Role; process_count=$tree.Count; working_set_mib=[math]::Round($working/1MB,2); private_mib=[math]::Round($privateBytes/1MB,2)}
}
$result = @{date_utc=[DateTime]::UtcNow.ToString('o'); endpoint='/api/v1/health'; samples=$Samples; p50_ms=$sorted[[math]::Ceiling($Samples*.5)-1]; p95_ms=$sorted[[math]::Ceiling($Samples*.95)-1]; processes=@($memory); modules=$health.modules; scope='Plataforma sin inferencia; no certifica rendimiento de MD1–MD4'}
$result | ConvertTo-Json -Depth 6 | Tee-Object -FilePath "$root/.runtime/measurements.json"

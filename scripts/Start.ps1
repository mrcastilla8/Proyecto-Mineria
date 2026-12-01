#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$runtime = Join-Path $root '.runtime'
New-Item -ItemType Directory -Force $runtime | Out-Null
if (Test-Path "$runtime/processes.json") { throw 'Ya existe una sesión. Ejecute Stop.ps1 primero.' }
foreach ($port in @(3000,8000)) { if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { throw "Puerto $port ocupado" } }
$processes = @()
$startup = [Diagnostics.Stopwatch]::StartNew()
try {
  $api = Start-Process -FilePath "$root/.venv/Scripts/python.exe" -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000','--no-access-log' -WorkingDirectory "$root/backend" -WindowStyle Hidden -PassThru -RedirectStandardOutput "$runtime/backend.log" -RedirectStandardError "$runtime/backend-error.log"
  $processes += @{ Id=$api.Id; Started=$api.StartTime.ToUniversalTime().ToString('o'); Role='backend' }
  $web = Start-Process -FilePath (Get-Command node).Source -ArgumentList 'node_modules/next/dist/bin/next','start','--hostname','127.0.0.1','--port','3000' -WorkingDirectory "$root/frontend" -WindowStyle Hidden -PassThru -RedirectStandardOutput "$runtime/frontend.log" -RedirectStandardError "$runtime/frontend-error.log"
  $processes += @{ Id=$web.Id; Started=$web.StartTime.ToUniversalTime().ToString('o'); Role='frontend' }
  $processes | ConvertTo-Json | Set-Content "$runtime/processes.json"
  $deadline = (Get-Date).AddSeconds(45)
  do { try { $health=Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 3; $page=Invoke-WebRequest 'http://localhost:3000' -TimeoutSec 3; if ($health.status -eq 'ok' -and $page.StatusCode -eq 200) { $startup.Stop(); @{startup_ms=$startup.Elapsed.TotalMilliseconds; date_utc=[DateTime]::UtcNow.ToString('o'); scope='Plataforma sin módulos científicos'} | ConvertTo-Json | Set-Content "$runtime/startup.json"; Write-Output 'Servicios disponibles. Consulte Check.ps1 para readiness de módulos.'; return } } catch { Start-Sleep -Milliseconds 500 } } while ((Get-Date) -lt $deadline)
  throw 'Los servicios no arrancaron en 45 segundos'
} catch { $processes | ConvertTo-Json | Set-Content "$runtime/processes.json"; & "$PSScriptRoot/Stop.ps1"; throw }


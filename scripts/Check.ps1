#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health' | ConvertTo-Json -Depth 4
(Invoke-WebRequest 'http://localhost:3000').StatusCode

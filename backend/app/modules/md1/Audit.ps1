#Requires -Version 7.0
param([ValidateRange(10, 1000)][int]$Samples = 100)

# Servicios iniciados con scripts/Start.ps1. Todo el detalle queda en la raíz privada.
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path "$PSScriptRoot/../../../..").Path
. "$repo/scripts/ProcessTree.ps1"
if (!$env:HM_ARTIFACT_ROOT) { throw 'Configura HM_ARTIFACT_ROOT' }
$root = (Resolve-Path -LiteralPath $env:HM_ARTIFACT_ROOT).Path
if ($root -eq $repo -or $root.StartsWith("$repo\", [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Utiliza una carpeta privada externa al repositorio'
}
$directory = Join-Path $root 'md1/auditoria'
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$services = Get-Content "$repo/.runtime/processes.json" -Raw | ConvertFrom-Json
$base = 'http://127.0.0.1:8000/api/v1/md1'

function Measure-Services {
    foreach ($service in $services) {
        $tree = @(Get-ProjectProcessTree $service)
        if (!$tree.Count) { throw 'Falta un proceso de la plataforma' }
        $bytes = ($tree | ForEach-Object { $_.Process.WorkingSet64 } | Measure-Object -Sum).Sum
        [ordered]@{ servicio = $service.Role; procesos = $tree.Count; residente_mib = [math]::Round($bytes / 1MB, 2) }
    }
}

function Get-Example($metrics, $letter) {
    $body = @{}
    foreach ($key in 'recencia_dias', 'frecuencia_registros', 'valor_agregado_price') {
        $items = @($metrics | Where-Object {
            $_.name -eq "Caso $letter · $key" -and $_.metadata.source -eq 'md1/md1_representantes_anonimos.csv'
        })
        if ($items.Count -ne 1) { throw 'Falta un valor del representante exportado' }
        $body[$key] = $items[0].value
    }
    return ($body | ConvertTo-Json -Compress)
}

$handler = [Net.Http.HttpClientHandler]::new()
$handler.AllowAutoRedirect = $false
$handler.UseProxy = $false
$client = [Net.Http.HttpClient]::new($handler)
function Invoke-Local($operation, $body, [int]$expected = 200) {
    $content = $null
    if ($body) { $content = [Net.Http.StringContent]::new($body, [Text.Encoding]::UTF8, 'application/json') }
    $watch = [Diagnostics.Stopwatch]::StartNew()
    try {
        $response = if ($body) { $client.PostAsync("$base/$operation", $content).GetAwaiter().GetResult() }
                    else { $client.GetAsync("$base/$operation").GetAwaiter().GetResult() }
        $raw = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
        $watch.Stop()
        if ([int]$response.StatusCode -ne $expected) { throw "Estado HTTP inesperado en $operation" }
        return @{ ms = $watch.Elapsed.TotalMilliseconds; json = $raw }
    } finally {
        if ($response) { $response.Dispose() }
        if ($content) { $content.Dispose() }
    }
}

try {
    $evaluation = (Invoke-Local 'evaluacion' $null).json | ConvertFrom-Json
    $bodies = @(Get-Example $evaluation.data.metrics 'A'; Get-Example $evaluation.data.metrics 'B')
    foreach ($index in 0, 1) {
        $call = Invoke-Local 'segmentar' $bodies[$index]
        $result = $call.json | ConvertFrom-Json
        if ($result.data.segment -ne $index -or $result.data.distances.Count -ne 2) {
            throw 'La API no reprodujo las etiquetas esperadas'
        }
        $call.json | Set-Content "$directory/segmentar-$index.json"
    }
    (Invoke-Local 'segmentar' '{}' 422).json | Set-Content "$directory/entrada-invalida.json"
    $before = @(Measure-Services)
    $times = foreach ($operation in 'segmentar', 'perfiles', 'evaluacion') {
        # Una solicitud de calentamiento y luego N solicitudes secuenciales con conexión reutilizada.
        $body = if ($operation -eq 'segmentar') { $bodies[0] }
        $warm = Invoke-Local $operation $body
        if (!$body) { $warm.json | Set-Content "$directory/$operation.json" }
        $values = for ($i = 0; $i -lt $Samples; $i++) {
            if ($operation -eq 'segmentar') { $body = $bodies[$i % 2] }
            (Invoke-Local $operation $body).ms
        }
        $sorted = @($values | Sort-Object)
        [ordered]@{
            operacion = $operation; estado = 200; n = $Samples
            p50_ms = $sorted[[math]::Ceiling($Samples * 0.50) - 1]
            p95_ms = $sorted[[math]::Ceiling($Samples * 0.95) - 1]
        }
    }
    $after = @(Measure-Services)
    $report = [ordered]@{
        fecha_utc = [DateTime]::UtcNow.ToString('o')
        head = git -C $repo rev-parse HEAD
        paquete_sha256 = (Get-FileHash "$root/md1/paquete_md1.zip").Hash
        ram_visible_mib = [math]::Round((Get-CimInstance Win32_OperatingSystem).TotalVisibleMemorySize / 1024, 2)
        arranque_ms = (Get-Content "$repo/.runtime/startup.json" -Raw | ConvertFrom-Json).startup_ms
        antes = $before; despues = $after; latencia_http = $times
        casos = 'A → 0 y B → 1, HTTP 200 y dos distancias por caso'
        entrada_invalida = 422
        alcance = 'FastAPI directo en caliente. Memoria residente de los árboles de ambos servicios en dos instantes.'
    }
    $report | ConvertTo-Json -Depth 5 | Tee-Object -FilePath "$directory/medicion.json"
} finally {
    $client.Dispose()
}

<#
.SYNOPSIS
Descarga fotografías JPEG reales de artículos H&M desde Kaggle para MD4.
#>
param(
    [string]$ArtifactRoot = $env:HM_ARTIFACT_ROOT,
    [string]$CandidatesPath = "",
    [int]$MaxRetries = 2
)

$ErrorActionPreference = "Stop"
if (-not $ArtifactRoot) {
    throw "Define HM_ARTIFACT_ROOT o pasa -ArtifactRoot."
}

$md4Root = Join-Path $ArtifactRoot "md4"
$imagesDir = Join-Path $md4Root "images"
New-Item -ItemType Directory -Force -Path $imagesDir | Out-Null

if (-not $CandidatesPath) {
    $CandidatesPath = Join-Path $md4Root "selected_candidates.json"
}
if (-not (Test-Path $CandidatesPath)) {
    Write-Output "Reconstruyendo $CandidatesPath desde el catálogo y motor SBERT local..."
    $apiBase = "http://127.0.0.1:8000/api/v1/md4"
    $types = @("Trousers", "Dress", "Sweater", "Jacket", "Shirt", "T-shirt", "Skirt", "Coat", "Sneakers")
    $cases = [System.Collections.Generic.List[object]]::new()
    $seen = [System.Collections.Generic.HashSet[string]]::new()

    $a0 = (Invoke-RestMethod "$apiBase/articulos?q=0503569028&limit=1").data.items[0]
    $d0 = (Invoke-RestMethod -Method Post "$apiBase/similares" -ContentType "application/json" -Body '{"article_id":"0503569028","top_k":5}').data
    [void]$seen.Add("0503569028")
    $cases.Add([PSCustomObject]@{ article_id = "0503569028"; name = $a0.name; product_type_name = $a0.product_type_name; neighbors = @($d0.neighbors | ForEach-Object { $_.article.article_id }) })

    foreach ($pt in $types) {
        $items = (Invoke-RestMethod "$apiBase/articulos?product_type_name=$([uri]::EscapeDataString($pt))&limit=5").data.items
        foreach ($it in $items) {
            if ($seen.Contains($it.article_id)) { continue }
            $sim = (Invoke-RestMethod -Method Post "$apiBase/similares" -ContentType "application/json" -Body (@{ article_id = $it.article_id; top_k = 5 } | ConvertTo-Json)).data
            if ($sim.neighbors.Count -eq 5) {
                [void]$seen.Add($it.article_id)
                $cases.Add([PSCustomObject]@{ article_id = $it.article_id; name = $it.name; product_type_name = $it.product_type_name; neighbors = @($sim.neighbors | ForEach-Object { $_.article.article_id }) })
                break
            }
        }
    }
    $allIds = @($cases | ForEach-Object { @($_.article_id) + $_.neighbors } | Select-Object -Unique | Sort-Object)
    [PSCustomObject]@{ cases = $cases; all_article_ids = $allIds } | ConvertTo-Json -Depth 5 | Set-Content -Path $CandidatesPath -Encoding UTF8
}

$data = Get-Content -Path $CandidatesPath -Raw -Encoding UTF8 | ConvertFrom-Json
$articleIds = @($data.all_article_ids)

$tmpDir = Join-Path $md4Root "tmp_kaggle_dl"
New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null

$downloaded = 0
$skipped = 0
$missing = [System.Collections.Generic.List[string]]::new()

foreach ($aid in $articleIds) {
    if ($aid -notmatch '^\d{10}$') {
        Write-Warning "ID inválido omitido: $aid"
        continue
    }
    $dest = Join-Path $imagesDir "$aid.jpg"
    if (Test-Path $dest) {
        $skipped++
        continue
    }

    $prefix = $aid.Substring(0, 3)
    $remotePath = "images/$prefix/$aid.jpg"
    $ok = $false

    for ($attempt = 1; $attempt -le $MaxRetries; $attempt++) {
        try {
            Get-ChildItem $tmpDir -Force | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
            & kaggle competitions download -c h-and-m-personalized-fashion-recommendations -f $remotePath -p $tmpDir --quiet 2>$null
            $jpgFile = Join-Path $tmpDir "images\$prefix\$aid.jpg"
            if (-not (Test-Path $jpgFile)) {
                $jpgFile = Join-Path $tmpDir "$aid.jpg"
            }
            $zipFile = Join-Path $tmpDir "$aid.jpg.zip"
            if (Test-Path $zipFile) {
                Expand-Archive -Path $zipFile -DestinationPath $tmpDir -Force
            }
            if (Test-Path $jpgFile) {
                Move-Item -Path $jpgFile -Destination $dest -Force
                $downloaded++
                $ok = $true
                break
            }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }

    if (-not $ok) {
        $missing.Add($aid)
    }
    Start-Sleep -Milliseconds 150
}

Remove-Item -Recurse -Force $tmpDir -ErrorAction SilentlyContinue

$available = ($articleIds | Where-Object { Test-Path (Join-Path $imagesDir "$_.jpg") }).Count
$total = $articleIds.Count
$coverage = if ($total -gt 0) { [math]::Round(($available / $total) * 100, 2) } else { 0 }

# Generar manifiesto local de casos preparados (separado del manifiesto científico)
$preparedCases = @()
foreach ($case in $data.cases) {
    $originHasPhoto = Test-Path (Join-Path $imagesDir "$($case.article_id).jpg")
    $neighborsWithPhoto = @($case.neighbors | Where-Object { Test-Path (Join-Path $imagesDir "$_.jpg") }).Count
    if ($originHasPhoto -and $neighborsWithPhoto -ge 4) {
        $preparedCases += [PSCustomObject]@{
            article_id = $case.article_id
            name = $case.name
            product_type_name = $case.product_type_name
            origin_has_photo = $originHasPhoto
            neighbors_with_photo = $neighborsWithPhoto
        }
    }
}

$manifestObj = [PSCustomObject]@{
    generated_utc = (Get-Date).ToUniversalTime().ToString("o")
    total_candidates = $total
    available_photos = $available
    coverage_percent = $coverage
    missing_ids = @($missing)
    prepared_cases = $preparedCases
}

$manifestOut = Join-Path $md4Root "prepared_cases_manifest.json"
$manifestObj | ConvertTo-Json -Depth 5 | Set-Content -Path $manifestOut -Encoding UTF8

Write-Output "Descargadas: $downloaded | Omitidas (ya existían): $skipped | Ausentes: $($missing.Count) | Cobertura: $available/$total ($coverage%)"
Write-Output "Casos preparados con >=5/6 fotos: $($preparedCases.Count)"

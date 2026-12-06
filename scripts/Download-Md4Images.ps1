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
    throw "No se encontró el archivo de candidatos: $CandidatesPath"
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

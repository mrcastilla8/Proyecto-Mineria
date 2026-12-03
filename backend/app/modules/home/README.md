# Preparación y validación de `home/summary.json`

El proveedor `app.modules.home.provider` consume únicamente el resumen agregado compacto `$HM_ARTIFACT_ROOT/home/summary.json` (fuera del repositorio Git), evitando cargar los 31.8 millones de filas de `transacciones_preparadas.parquet` en memoria durante el arranque.

## Estructura esperada

```json
{
  "records": 31788324,
  "customers": 1371980,
  "articles": 105542,
  "period_start": "2018-09-20",
  "period_end": "2020-09-22",
  "source": "Resumen agregado de dataset H&M preparado (transacciones, clientes y artículos)",
  "artifact_version": "home-v1"
}
```

## Procedimiento de preparación offline

1. Leer los metadatos de conteo de filas (footer Parquet mediante PyArrow o DuckDB, sin materializar el dataset completo en Pandas) de:
   - `transacciones_preparadas.parquet` → `records` (`31,788,324`) y rango `min(t_dat)` / `max(t_dat)` (`2018-09-20` a `2020-09-22`).
   - `clientes_preparados.parquet` → `customers` (`1,371,980`).
   - `articles_preparado.parquet` → `articles` (`105,542`).
2. Guardar el JSON en `$HM_ARTIFACT_ROOT/home/summary.json`.

## Validación en runtime (`HomeProvider`)

- Verifica existencia del archivo, JSON válido, enteros no negativos (`records`, `customers`, `articles`) y coherencia temporal (`period_end >= period_start`).
- Calcula SHA-256 del archivo en cada recarga e invalida caché ante cambios de `mtime_ns` o `size`.
- Ante archivo ausente o corrupto, `status()` reporta `available=False` y `GET /api/v1/dashboard/resumen` responde `503`.

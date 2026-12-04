# MD3 · Pronóstico de volumen de registros diarios

Módulo asignado a Leonardo Vera (`LeonardoVera`, issues `MD3-01`–`MD3-05`).

## Procedencia y seguridad de artefactos

- El modelo seleccionado en validación cronológica es `SARIMA_101_011_7` (`SARIMA(1,0,1)(0,1,1,7)`, `trend="n"`), reajustado offline sobre los primeros **623 días** (`2018-09-20` al `2020-06-03`, frecuencia diaria `D`), sin incluir el periodo de test (`2020-06-04` al `2020-09-16`).
- **Procedencia:** exportación privada del Grupo 2 bajo protocolo `MD3_v3` (entrenamiento original en Python `3.13.18`, `numpy==2.1.3`, `pandas==2.3.3`, `statsmodels==0.15.0`, `duckdb==1.3.2`, registrada en `entrada_y_entorno.json`).
- **Preparación sin Pickle en runtime y modelo de confianza:** el servidor FastAPI nunca deserializa archivos `.pkl`. El script [prepare.py](prepare.py) se ejecuta offline con las versiones fijadas en [requirements-preparation.txt](requirements-preparation.txt), rechaza rutas absolutas o de escape (`..`) en `manifest_exportacion.json`, valida tamaño y SHA-256 de `modelos/SARIMA_101_011_7.pkl` **antes** de deserializar, comprueba orden, frecuencia diaria, serie endógena y paridad a 7 días, y exporta `md3_sarima_state.json` en `HM_ARTIFACT_ROOT`.
  - **Límite de aislamiento:** un entorno virtual (`venv`) separa dependencias de Python, pero **no** ofrece aislamiento de seguridad frente a código arbitrario ejecutado mediante `pickle.load()`. La ejecución segura descansa en la procedencia confiable del artefacto exportado por el equipo y, cuando corresponda, debe ejecutarse bajo permisos restringidos del sistema operativo o en un contenedor/sandbox sin credenciales.
  - **Límite de integridad local:** los hashes de `manifest_exportacion.json` y las comprobaciones internas de JSON/CSV en [artifacts.py](artifacts.py) verifican consistencia interna frente a los archivos recibidos, pero no sustituyen una referencia de integridad independiente y confiable.
- En runtime, [artifacts.py](artifacts.py) valida esquema, dimensiones, valores finitos, continuidad de fechas, coherencia entre predicciones y métricas agregadas, y [service.py](service.py) ejecuta la iteración espacio-temporal Kalman de 16 dimensiones en Python estándar para el horizonte fijo de 7 días (`2020-06-04` a `2020-06-10`).

## Versiones de preparación e instrucciones reproducibles (Windows)

### Versiones empleadas en preparación y validación offline
- Python `3.13.17` (entorno local Windows; entrenamiento original `3.13.18`)
- `numpy==2.1.3`
- `pandas==2.3.3`
- `statsmodels==0.15.0`
- `duckdb==1.3.2`

### 1. Preparar y auditar el artefacto privado (fuera del repositorio)

En un entorno aislado con [requirements-preparation.txt](requirements-preparation.txt):

```powershell
python -m venv C:\ruta-aislada\md3-prep-venv
C:\ruta-aislada\md3-prep-venv\Scripts\python.exe -m pip install -r backend/app/modules/md3/requirements-preparation.txt

$env:HM_ARTIFACT_ROOT = 'C:\Users\leonardo\hm_artifacts'
$env:PYTHONPATH = (Resolve-Path backend).Path
C:\ruta-aislada\md3-prep-venv\Scripts\python.exe -m app.modules.md3.prepare --verify-parquet
```

*(Si se especifica `--verify-parquet` y falta `dataset/transacciones_preparadas.parquet` dentro de `md3/`, el script falla explícitamente.)*

### 2. Ejecutar plataforma, pruebas y verificación local

```powershell
$env:HM_ARTIFACT_ROOT = 'C:\Users\leonardo\hm_artifacts'
pwsh -File scripts/Setup.ps1
pwsh -File scripts/Start.ps1
pwsh -File scripts/Check.ps1
# Abrir http://localhost:3000/pronostico
pwsh -File scripts/Stop.ps1
```

Para pruebas automatizadas:

```powershell
$env:HM_ARTIFACT_ROOT = 'C:\Users\leonardo\hm_artifacts'
.\.venv\Scripts\python.exe -m pytest backend/tests -v
.\.venv\Scripts\python.exe -m ruff check backend scripts
npm --prefix frontend run test
pwsh -File scripts/Verify.ps1
```

## Resultados de paridad y mediciones locales observadas (autor MD3)

> **Alcance:** los valores siguientes corresponden a ejecuciones locales realizadas por Leonardo Vera sobre su copia de los recursos privados en Windows; quedan sujetos a verificación independiente de los artefactos privados por parte de la coordinación antes del cierre final de integración.

- **Paridad de modelo y datos:**
  - `SARIMA_101_011_7.pkl` SHA-256 verificado contra `manifest_exportacion.json` (`5200ea4b...42da45`), orden `(1, 0, 1) x (0, 1, 1, 7)`, `nobs = 623`, serie endógena conciliada con `serie_diaria_y_canales.csv` (`max_abs_diff = 0.0`).
  - Pronóstico espacio-temporal Kalman de 7 días (`2020-06-04` a `2020-06-10`) conciliado contra `result.forecast(steps=7)` (`max_abs_diff = 0.0`) y contra `md3_pronosticos_test.csv` (`max_abs_diff = 0.0`).
  - `transacciones_preparadas.parquet` conciliado en los 734 días con `serie_diaria_y_canales.csv`.
  - Métricas de validación (`n=105`, 15 orígenes): SARIMA MAE `7,768.402`, Naive MAE `7,969.705`, ETS MAE `8,074.413`.
  - Métricas de test retrospectivo (`n=105`, 15 ventanas): SARIMA MAE `7,493.826`, RMSE `12,175.868`, sesgo `-236.131`.
- **Tiempo de arranque (`Start.ps1`):** `5,729.56 ms`.
- **Memoria RAM de árboles de procesos tras consultas MD3:**
  - `backend` (3 procesos): `67.84 MiB` Working Set / `44.87 MiB` Private Bytes.
  - `frontend` (2 procesos): `101.95 MiB` Working Set / `103.12 MiB` Private Bytes.
- **Latencias observadas (30 solicitudes secuenciales tras calentamiento en loopback):**
  - `GET /api/v1/health`: `p50 = 19.97 ms`, `p95 = 34.39 ms` (`Measure.ps1`).
  - `GET /api/v1/md3/serie`: `p50 = 34.28 ms`, `p95 = 41.23 ms`.
  - `POST /api/v1/md3/pronosticar`: `p50 = 22.66 ms`, `p95 = 33.88 ms`.
  - `GET /api/v1/md3/evaluacion`: `p50 = 36.41 ms`, `p95 = 71.99 ms`.
- **Pruebas finales en Windows:** `54 passed` en backend con artefactos reales (`53 passed, 1 skipped` sin artefactos), `21 passed` en Vitest y `4/4 passed` en Playwright + `axe-core` WCAG 2.1 AA (`1366×768` y `1440×900`).

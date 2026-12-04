# MD3 · Pronóstico de volumen de registros diarios

Módulo asignado a Leonardo Vera (`LeonardoVera`, issues `MD3-01`–`MD3-05`).

## Arquitectura y seguridad de artefactos

- El modelo ganador en validación cronológica es `SARIMA_101_011_7` (`SARIMA(1,0,1)(0,1,1,7)`), reajustado sobre los primeros 623 días (`2018-09-20` al `2020-06-03`) sin incluir el periodo de test.
- Para evitar deserializar `.pkl` en el servidor FastAPI y no incorporar `statsmodels` a las dependencias base bloqueadas de la plataforma, `prepare.py` audita `SARIMA_101_011_7.pkl` en un paso aislado, valida sus hashes SHA-256 contra `manifest_exportacion.json`, comprueba paridad (`< 1e-9`) contra `.forecast(steps=7)` y exporta `md3_sarima_state.json` (parámetros y estado Kalman espacio-temporal) fuera del repositorio.
- En runtime, `service.py` ejecuta la transición espacio-temporal pura de 16 dimensiones en Python estándar para producir los 7 días de pronóstico (`2020-06-04` a `2020-06-10`) sin depender de `pickle` ni reentrenar.

## Preparación privada (Windows)

```powershell
$env:HM_ARTIFACT_ROOT = 'C:\Users\leonardo\hm_artifacts'
$env:PYTHONPATH = (Resolve-Path backend).Path
# En un entorno aislado con backend/app/modules/md3/requirements-preparation.txt:
python -m app.modules.md3.prepare --verify-parquet
```

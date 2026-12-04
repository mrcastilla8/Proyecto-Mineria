# Módulo MD2 — Reglas de asociación categórica

## Ejecución de pruebas de paridad real vs CI público

- **CI público (GitHub Actions):** ejecuta las pruebas unitarias e integración HTTP con fixtures sintéticas aisladas en `tmp_path` (`HM_ARTIFACT_ROOT` no está definido, por lo que `test_real_md2_and_home_parity` se omite de forma controlada).
- **Verificación local con artefactos reales:** definir la variable de entorno apuntando a la carpeta externa con los ZIPs extraídos de MD2 y `home/summary.json`:

```powershell
$env:HM_ARTIFACT_ROOT = 'C:\ruta-externa\hm_artifacts'
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```

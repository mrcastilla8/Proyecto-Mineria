# Plataforma local: operación y extensión

**IMPLEMENTADO:** contratos y API de plataforma, montaje opcional de proveedores y vistas. **PENDIENTE:** entregas científicas MD1–MD4 e Inicio. No hay inferencia de sustitución.

## Preparación Windows

Node 24, Python 3.13 y PowerShell 7. Desde la raíz ejecutar `pwsh -File scripts/Setup.ps1` (requiere Internet para dependencias). Después `pwsh -File scripts/Start.ps1`, `Check.ps1` y `Stop.ps1`. Start usa build de producción y un proceso API, sin reload ni GPU. Frontend `http://localhost:3000`, backend `http://127.0.0.1:8000`, OpenAPI `/openapi.json`, documentación `/docs`. No iniciar otra sesión en esos puertos.

La preparación instala desde package-lock y requirements; no instala modelos ni datos. Los logs locales en `.runtime/` no se publican. Stop valida PID y fecha de creación antes de detener procesos; no mata procesos ajenos por nombre. Si falla Start, revierte los procesos registrados. Para desarrollo: desde backend `../.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log` y desde frontend `npm run dev`. Detener desarrollo con Ctrl+C.

Configurar `$env:HM_ARTIFACT_ROOT` con directorio fuera del repositorio, subcarpetas md1–md4. `backend/app/core/settings.py` resuelve las rutas sin exponerlas. `.env.example` es referencia; el runtime consume variables del proceso, no carga automáticamente archivos .env. Los proveedores verifican procedencia y paridad antes de habilitar status. No deserializar Pickle desconocido.

## Extensión sin editar núcleo

Backend: crear `backend/app/modules/mdN/provider.py` siguiendo `18_CONTRATO_CONGELADO.md`. El registro descubre solo esos nombres; distingue entrega pendiente de dependencia no instalada en health. Otros errores de importación hacen fallar el arranque y deben corregirse. Exportar objeto `provider`; `status()` devuelve ModuleStatus; `artifacts()` lista Metadata; `async invoke(operation, arguments)` devuelve el sobre Scientific. Usar HTTPException 404/422/503. No cargar modelos al importar; no registrar routers paralelos con contratos divergentes.

Frontend: crear `frontend/src/features/mdN/view.tsx` con export default. `npm run dev/build/typecheck` genera registro de las vistas presentes. Home usa `features/home/view.tsx`. La ruta compartida presenta indisponibilidad si no existe vista. Las carpetas vacías se crean al preparar el registro y no contienen implementaciones ficticias. No añadir rutas principales ni editar layout. Las rutas específicas podrán incorporarse en PR de cada autor coordinando la sustitución del montaje compartido.

## Validaciones

Raíz: `.venv/Scripts/python -m pytest backend/tests -q`, `.venv/Scripts/ruff check backend scripts`. Frontend: `npm run lint`, `npm run typecheck`, `npm run build`, `npm test`. Regenerar OpenAPI con `.venv/Scripts/python scripts/export-openapi.py` y tipos con `npm run types:api`; revisar el diff contractual antes de publicar. Los tipos son derivados, no contratos independientes.

La API de salud comprueba el proceso real y consulta status de proveedores. El manifiesto solo contiene artefactos declarados por proveedores integrados; vacío no significa que los cuatro modelos existan. Sin entregas, las operaciones científicas devuelven 503.

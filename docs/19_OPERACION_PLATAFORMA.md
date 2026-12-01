# Plataforma local: operación y extensión

**IMPLEMENTADO:** contratos y API de plataforma, montaje opcional de proveedores y vistas. **PENDIENTE:** entregas científicas MD1–MD4 e Inicio. No hay inferencia de sustitución.

## Preparación Windows

Node 24, Python 3.13 y PowerShell 7. Desde la raíz ejecutar `pwsh -File scripts/Setup.ps1` (requiere Internet para dependencias). Después `pwsh -File scripts/Start.ps1`, `Check.ps1` y `Stop.ps1`. Start usa build de producción y un proceso API, sin reload ni GPU. Frontend `http://localhost:3000`, backend `http://127.0.0.1:8000`, OpenAPI `/openapi.json`, documentación `/docs`. No iniciar otra sesión en esos puertos.

La preparación instala desde package-lock y requirements; no instala modelos ni datos. Los logs locales en `.runtime/` no se publican. Stop valida PID y fecha de creación antes de detener procesos; no mata procesos ajenos por nombre. Si falla Start, revierte los procesos registrados. Para desarrollo: desde backend `../.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log` y desde frontend `npm run dev`. Detener desarrollo con Ctrl+C.

Configurar `$env:HM_ARTIFACT_ROOT` con directorio fuera del repositorio, subcarpetas md1–md4. `backend/app/core/settings.py` resuelve las rutas sin exponerlas. `.env.example` es referencia; el runtime consume variables del proceso, no carga automáticamente archivos .env. Los proveedores verifican procedencia y paridad antes de habilitar status. No deserializar Pickle desconocido.

## Extensión sin editar núcleo

### Dependencias científicas y entorno compartido

Se mantiene **Python 3.13 y un único entorno `.venv`**. No instalar Statsmodels, PyTorch, Sentence Transformers ni otras dependencias científicas por anticipación. Cada responsable incorpora únicamente las dependencias y versiones verificadas de sus artefactos mediante su PR, coordinando los archivos compartidos con Castilla. No se requieren Docker ni entornos adicionales.

Para integrar una dependencia, partir del archivo bloqueado vigente en un entorno compartido reproducible (`python -m venv .venv` y `.venv/Scripts/python -m pip install -r backend/requirements.lock.txt`, una vez disponible ese archivo en la pila). Añadir las versiones directas verificadas a `backend/requirements.txt`, instalar ese archivo en el mismo entorno con `.venv/Scripts/python -m pip install -r backend/requirements.txt` y ejecutar `.venv/Scripts/python -m pip check`. Revisar explícitamente cualquier cambio transitivo. Después regenerar `backend/requirements.lock.txt` con `.venv/Scripts/python -m pip freeze`, conservando UTF-8 y versiones exactas; no incorporar paquetes ajenos al proyecto ni rutas locales editables. La reproducción se comprueba reinstalando desde el bloqueo con `Setup.ps1` y CI sobre Python 3.13, sin mantener entornos virtuales paralelos.

La incorporación exige pruebas de compatibilidad del artefacto y regresión de plataforma: contratos, HTTP, cliente, build y recorrido Windows, además de la paridad científica correspondiente. El SARIMA persistido requiere verificar procedencia de confianza, versiones y compatibilidad de serialización antes de deserializarlo y habilitar MD3; un hash por sí solo no garantiza seguridad. Cualquier incompatibilidad real con Python 3.13 se resolverá con evidencia reproducible y documentada, sin cambios preventivos de versión.

Backend: crear `backend/app/modules/mdN/provider.py` siguiendo `18_CONTRATO_CONGELADO.md`. El registro descubre solo esos nombres; distingue entrega pendiente de dependencia no instalada en health. Otros errores de importación hacen fallar el arranque y deben corregirse. Exportar objeto `provider`; `status()` devuelve ModuleStatus; `artifacts()` lista Metadata; `async invoke(operation, arguments)` devuelve el sobre Scientific. Usar HTTPException 404/422/503. No cargar modelos al importar; no registrar routers paralelos con contratos divergentes.

Frontend: crear `frontend/src/features/mdN/view.tsx` con export default. `npm run dev/build/typecheck` genera registro de las vistas presentes. Home usa `features/home/view.tsx`. La ruta compartida presenta indisponibilidad si no existe vista. Las carpetas vacías se crean al preparar el registro y no contienen implementaciones ficticias. No añadir rutas principales ni editar layout. Las rutas específicas podrán incorporarse en PR de cada autor coordinando la sustitución del montaje compartido.

## Validaciones

Raíz: `.venv/Scripts/python -m pytest backend/tests -q`, `.venv/Scripts/ruff check backend scripts`. Frontend: `npm run lint`, `npm run typecheck`, `npm run build`, `npm test`. Regenerar OpenAPI con `.venv/Scripts/python scripts/export-openapi.py` y tipos con `npm run types:api`; revisar el diff contractual antes de publicar. Los tipos son derivados, no contratos independientes.

La API de salud comprueba el proceso real y consulta status de proveedores. El manifiesto solo contiene artefactos declarados por proveedores integrados; vacío no significa que los cuatro modelos existan. Sin entregas, las operaciones científicas devuelven 503.

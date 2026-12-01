# Estado operativo y CRISP-DM fase 6

Fecha: 01-12-2026. Alcance: Castilla, plataforma compartida. Los PR están apilados: PLAT-01 → PLAT-02 → PLAT-03 → PLAT-04 → PLAT-05; revisar e integrar en ese orden y cambiar las bases tras cada merge. Ninguna issue se cierra antes de integrar y comprobar sus criterios. No hay autoaprobación ni merge automático.

## Implementación

**IMPLEMENTADO:** quince operaciones Pydantic/OpenAPI, proveedores opcionales, errores 404/422/503/500, salud técnica, manifiesto real, configuración local privada, registro de vistas, cinco destinos, tokens, primitivas shadcn/ui, evaluación accesible, cliente tipado validado, gráficos ECharts y scripts PowerShell. Sin inferencia ni interfaces científicas de otros autores. CI separa backend/Linux, frontend/Linux y arranque/navegación/axe en Windows.

**VALIDADO localmente:** Python 3.13.7, Node 24.3.0, PowerShell 7.6.9 sobre Windows; i5-12500H, 7.63 GiB RAM utilizable. Catorce pruebas backend (incluida cobertura contractual de fixtures para las quince operaciones), nueve pruebas de cliente (errores, esquema, cancelación y timeout), Ruff, lint, TypeScript y build de producción. Dos recorridos Playwright cubren los cinco destinos a 1366×768 y 1440×900: cinco enlaces, ruta seleccionada, título visible, ausencia de desbordamiento horizontal, enlace de salto y navegación por teclado. Axe ejecuta WCAG2 A/AA y WCAG2.1 AA; sin infracciones detectadas en el shell. Capturas locales inspeccionadas, no publicadas como evidencia científica. Estas comprobaciones no sustituyen revisión humana en proyector ni accesibilidad de futuras vistas.

**VALIDADO:** arranque y parada reales por PowerShell, loopback, `/api/v1/health`, proxy de frontend y 503 en consultas sin módulos o con dependencias científicas no instaladas. Los errores internos se prueban sin filtrar contenido de una respuesta inválida. Dependencias Python congeladas en requirements.lock.txt y frontend en package-lock.json. `npm audit` completo sin vulnerabilidades reportadas tras actualizar Vitest a 5.1.2. TestClient emite una advertencia de deprecación de httpx de Starlette; no es un fallo de pruebas.

## Recursos

`Start.ps1` registra tiempo desde creación de procesos hasta primera respuesta de API y frontend. `Measure.ps1` toma 30 consultas secuenciales a health, calcula percentiles por rango más cercano y suma working set/private bytes del árbol de cada servicio (incluye launcher Python y conhost). No equivale a memoria exclusiva: working set puede compartir páginas. El navegador y procesos ajenos no se incluyen; no es consumo total de la máquina. Valores se conservan localmente en `.runtime/`, excluida de Git. No se toman benchmarks como umbrales aprobados.

Medición inicial 01-12-2026, 12:27 Lima, build de producción sin modelos: arranque 4703.61 ms; health p50 6.52 ms y p95 8.32 ms (30 muestras). Backend working set 65.62 MiB/private 42.29 MiB (3 procesos de árbol); frontend 99.18/121.96 MiB (2 procesos). Muestra puntual bajo otras cargas de escritorio, no prueba de estrés ni garantía. Si cambia el build, repetir y conservar un nuevo registro.

Repetición con build final, 12:36 Lima: health p50 4.68 ms/p95 7.53 ms (30 muestras), backend working set/private 36.26/43.26 MiB y frontend 103.21/130.20 MiB. Misma metodología; variabilidad de working set por paginación y cargas de escritorio. Los servicios se detuvieron al completar Verify; se comprobó que ambos puertos quedaron sin listeners.

CI remoto validó backend, frontend y Windows en [la ejecución de corrección del ciclo de procesos](https://github.com/mrcastilla8/Proyecto-Mineria/actions/runs/46704518859). Las primeras ejecuciones detectaron un workflow duplicado y la terminación de procesos entre pasos Windows; ambos se corrigieron sin omitir comprobaciones. Consultar los checks del HEAD actual del PR #31 para las ampliaciones posteriores de fixtures y gráficos; una ejecución histórica aprobada no certifica un HEAD distinto.

**NO EJECUTADA:** latencia p50/p95 de inferencia, RAM con artefactos cargados, estabilidad de top-k, recuperación de artefactos corruptos y ensayo completo. Motivo: proveedores, vistas y artefactos verificados de otros autores no están disponibles. No se carga dataset completo, no se entrena y no se deserializa Pickle/Joblib en la plataforma.

## Privacidad y operación

`check-privacy.py` inspecciona archivos versionados: extensiones de datos/modelos, binarios, archivos >2 MB y patrones de tokens/llaves. CI ejecuta ese control junto con regeneración de OpenAPI/tipos para detectar divergencias. `.gitignore` excluye recursos privados, cachés y .env. La inspección automática es una barrera preventiva limitada; revisar el diff antes de publicar, incluyendo CSV/JSON y procedencia de cualquier fixture. No garantiza detectar todos los secretos ni datos personales.

Ejecutar Setup → Start → Check → recorrido → Measure → Stop. `Verify.ps1` agrupa arranque, health, Playwright, medición y parada para CI; comprueba códigos de salida y siempre detiene procesos en finally. En runners Windows, el ciclo completo permanece en un solo paso para que sus procesos continúen vivos. Se instala antes de la exposición; el runtime no requiere servicios externos. Un proceso API, sin reload ni workers múltiples. La parada verifica PID y fecha de creación y recorre únicamente descendientes de procesos registrados. Puertos ocupados no se terminan arbitrariamente. Los logs no incluyen queries, cuerpos o IDs individuales; access log de Uvicorn deshabilitado. No cambiar artefactos sin procedencia, digest, revisión de paridad y regresión.

## Bloqueos por responsable

| Responsable | Entrega requerida | Verificación bloqueada |
|---|---|---|
| Aldana | MD1 proveedor, vista, fixtures NPZ/notebook, evaluación | Transformación RFM, etiquetas/distancias, K-Means/PAM, ruta científica |
| Brickzon | MD2 proveedor, vista, vocabulario/ruleset y evidencia test; Inicio | Reglas reales y particiones, persistencia 20 reglas, portada y recorrido inicial |
| Vera | MD3 proveedor, vista, SARIMA de procedencia comprobada, serie y evidencia | Paridad siete días desde 2020-06-03, validación/test retrospectivo, recursos de carga |
| Poma | MD4 proveedor, vista, catálogo/mapping/vectores y evaluación | Ceros iniciales, alineación, exclusión origen/textos duplicados, ranking/coseno top-5 |

No se encontraron PR científicos al auditar el remoto; volver a consultar antes del ensayo. Cada autor debe ejecutar su paridad y revisar contratos. Castilla ejecutará contratos, errores, cinco recorridos y medición integral una vez integrados. Incidencias de dominio se registran en su issue con entrada pública no sensible, operación, respuesta observada, respuesta esperada, versión y pasos de reproducción.

## Puerta de exposición

### Correcciones finales de plataforma

**IMPLEMENTADO:** extensión compatible de `Evaluation.series` con fecha/valor finito, residuos negativos, origen opcional y metadata independiente por serie. OpenAPI y tipos TypeScript sincronizados; sin cambios a las quince operaciones, a `Point` ni a MD1/MD4. El cliente acepta evaluaciones anteriores sin series y valida las nuevas mediante AJV.

**VALIDADO:** quince casos HTTP positivos con `TestClient`, uno por operación, incluyendo descubrimiento de proveedores MD1–MD4/Home, disponibilidad, manifest, delegación de argumentos y serialización Pydantic. Los dobles viven únicamente en `backend/tests/test_http_positive.py`; la importación se sustituye mediante monkeypatch durante cada fixture y el registro se limpia al terminar. Otro arranque sin esa sustitución verifica que producción no carga dobles. Las fixtures se identifican como `SYNTHETIC_CONTRACT_TEST_ONLY`; no son evidencia ni reemplazan pruebas de paridad. Se verifican residuos negativos, particiones separadas, compatibilidad sin series y rechazo de NaN/infinitos, también por HTTP. Las pruebas negativas anteriores permanecen vigentes.

La ejecución completa actual se amplía a 38 pruebas backend y 17 pruebas frontend, además de los dos recorridos Windows/Playwright/axe. El pipeline existente las descubre sin modificar workflows. Las dependencias científicas y el ciclo de scripts se mantienen; la incorporación futura está precisada en `19_OPERACION_PLATAFORMA.md`.

**PLAT-01–04 técnicamente listos para revisión e integración** al aprobar los checks del HEAD actual. La revisión física en proyector se realizará durante el ensayo integral y no bloquea por sí sola el merge de plataforma. **PLAT-05 permanece PARTIAL y abierta** por las entregas científicas, la paridad con notebooks, la medición con modelos cargados y el ensayo integral. Ninguna de esas dependencias bloquea estas correcciones independientes.

Aplicar `12_GUION_EXPOSICION.md`: Inicio → perfil MD1 → regla MD2 → pronóstico histórico MD3 → cinco vecinos MD4. Para cada paso: fixture real verificada, respuesta trazable, unidad/partición visible, acción analítica útil, limitación y evaluación. Repetir offline tras instalación, revisar proyector físico y registrar consumo/latencias con todos los artefactos. El cierre verbal de CRISP-DM no añade pantalla.

**PENDIENTE:** revisión humana y merge de PLAT-01–04; aceptación de contratos por los autores. **BLOQUEADO PARCIALMENTE PLAT-05:** prueba y demostración científica integral. Fase 6 incompleta hasta esa revisión y evidencia. El informe remoto de CI se consulta en cada PR; no confundir pruebas locales con checks remotos.

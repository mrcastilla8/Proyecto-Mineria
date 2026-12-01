# Contrato de plataforma v1.0.0

**IMPLEMENTADO:** esquemas Pydantic en `backend/app/core/contracts.py`. Las 15 rutas de `08_CONTRATOS_API_PRELIMINARES.md` se conservan. Este documento y el OpenAPI generado reemplazan el estado preliminar de esas interfaces. No certifican paridad científica.

Todas las respuestas científicas usan `{data, metadata}`. Metadata exige modelo, versión, fuente lógica pública (nunca ruta local), SHA-256, unidad, periodo nullable, partición, tamaño nullable, limitaciones y estado provisional. Cada métrica de evaluación lleva su propia metadata para no mezclar particiones. JSON finito, fechas ISO, propiedades adicionales prohibidas. Un hash verifica integridad, no seguridad de Pickle.

| Operación bajo /api/v1 | Entrada | data / respuesta |
|---|---|---|
| GET health | ninguna | Health: API viva y disponibilidad por módulo |
| GET manifest | ninguna | Manifest: versiones y artefactos efectivamente registrados |
| GET dashboard/resumen | ninguna | Scientific[Summary] |
| POST md1/segmentar | RFM | Scientific[Segmentation] |
| GET md1/perfiles | ninguna | Scientific[list[Profile]] |
| GET md1/evaluacion | ninguna | Scientific[Evaluation] |
| GET md2/categorias | q opcional, hasta 100 caracteres | Scientific[Categories] |
| POST md2/reglas/buscar | RuleQuery: 1–2 categorías distintas, orden, límite 1–5 | Scientific[list[Rule]] |
| GET md2/evaluacion | ninguna | Scientific[Evaluation] |
| GET md3/serie | start/end ISO opcionales, rango ordenado máximo 730 días | Scientific[list[Point]] |
| POST md3/pronosticar | ForecastQuery: horizon=7 | Scientific[list[Point]], origen fijo 2020-06-03 |
| GET md3/evaluacion | ninguna | Scientific[Evaluation] |
| GET md4/articulos | q, product_type_name opcionales (100 caracteres), offset>=0, limit 1–50 | Scientific[ArticlePage] |
| POST md4/similares | SimilarQuery: article_id string de 10 dígitos, top_k=5 | Scientific[Similarity] |
| GET md4/evaluacion | ninguna | Scientific[Evaluation] |

200 solo para resultado válido. 404 recurso inexistente, 422 entrada inválida, 503 módulo/artefacto ausente, 500 fallo interno. Error uniforme `{error:{code,message,fields:[]}}`, sin valores de entrada, trazas o rutas privadas. La ausencia de módulo nunca es un resultado científico vacío ni un 200 ficticio. Health puede responder 200 con módulos no disponibles; no equivale a readiness integral.

MD1 conserva transformaciones del notebook y distancias escaladas; price sin moneda validada. MD2 verifica vocabulario y reglas congeladas; categoría desconocida: 422. MD3 rechaza horizonte diferente y el proveedor restringe serie al corte admisible; no reentrena. MD4 rechaza ID inexistente con 404, excluye origen y textos duplicados, conserva orden determinista y coseno sin porcentaje de probabilidad. Hasta cinco vecinos, sin rellenar faltantes. Las tolerancias científicas las fija cada autor contra sus fixtures originales; no se inventan aquí.

## Propiedad y extensión

### Extensión compatible de evaluación aprobada

`Evaluation` conserva `metrics` y `notes` y añade `series: list[EvaluationSeries]` con lista vacía por defecto. Omitir `series` sigue siendo válido. Cada serie tiene `name`, `kind` (`observado`, `pronosticado` o `residuo`), `origin` ISO opcional (por defecto null), `points` y `metadata` propia. Cada `EvaluationDatum` contiene `date` ISO y `value` float finito: admite negativos para residuos; NaN e infinitos se rechazan mediante la configuración contractual existente. La metadata por serie conserva unidad, fuente, periodo y partición independiente (`validacion`, `test` o `test_retrospectivo`, según corresponda), sin mezclar ventanas o procedencias.

Esta extensión no modifica las quince operaciones, sus rutas ni el modelo `Point` del pronóstico principal, que conserva valores no negativos. No introduce series de ejemplo en runtime. MD1 y MD4 mantienen sus contratos; MD2 sigue usando métricas con metadata propia por partición. La búsqueda de reglas entrega las métricas del ruleset consultado; una comparación individual contra test requiere evidencia verificada del autor y no se deriva ni simula desde la plataforma.

Castilla mantiene `backend/app/core/`, `main.py`, contratos, configuración, scripts, componentes compartidos y layout. Cada autor mantiene exclusivamente `backend/app/modules/mdN/` y `frontend/src/features/mdN/`, pruebas y su ruta App Router. Inicio y `features/home/` pertenecen a Brickzon. La plataforma solo monta estados de indisponibilidad hasta que lleguen esas vistas; no desarrolla sus interfaces.

El backend descubre `app.modules.mdN.provider` de forma opcional. Su exportación `provider` implementa `invoke(operation, arguments)`, `status()` y `artifacts()`. No debe cargar datasets/modelos pesados al importar. `status()` devuelve ModuleStatus real; `artifacts()` metadata pública de artefactos cargados; `invoke` es async, devuelve data contractual y metadata, y lanza HTTPException para errores esperados. No editar el registro central. Operaciones: segmentar/perfiles/evaluacion, categorias/reglas/evaluacion, serie/pronosticar/evaluacion, articulos/similares/evaluacion. Dashboard usa `app.modules.home.provider` con operación `resumen`. Ningún proveedor depende de otro módulo.

El frontend descubre vistas `src/features/mdN/view.tsx` (default export) y `features/home/view.tsx` mediante registro generado antes de dev/build. No editar layout ni duplicar navegación. Los componentes consumen el cliente y estados compartidos. Cambios incompatibles del contrato requieren nueva versión y revisión de los cuatro autores antes de integración.

Fixtures públicas exclusivamente sintéticas, etiquetadas para contrato en `contracts/fixtures/`; nunca importarlas desde runtime. No prueban exactitud de modelos. La congelación publicada desbloquea desarrollo; la aceptación científica y revisión humana siguen pendientes.

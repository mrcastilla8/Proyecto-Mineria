# Implementación y Certificación del módulo MD4 — Similitud textual de artículos

- **Responsable:** Gabriel Poma (`GabrielPGu`)
- **Rama:** `trabajo/poma/md4-similitud-semantica`
- **Pull Request:** `#32`
- **Issues cubiertas:** `#11` (MD4-01), `#12` (MD4-02), `#13` (MD4-03), `#14` (MD4-04), `#15` (MD4-05)
- **Estado actual:** **CERTIFICADO LOCALMENTE SOBRE ARTEFACTOS REALES** (auditoría de `105,542` artículos / `43,779` textos únicos × `384` dimensiones, paridad exacta `150/150` top-5 SBERT, evaluación verificada y recorrido E2E extremo a extremo aprobados).

---

## 1. Arquitectura interna

El módulo MD4 opera de forma autónoma sobre la plataforma compartida sin modificar `backend/app/core/`, `backend/app/main.py`, `backend/requirements.txt`, `backend/requirements.lock.txt`, `contracts/openapi.json`, `frontend/src/components/shared/`, `frontend/src/lib/` ni `frontend/src/app/layout.tsx`.

### Backend (`backend/app/modules/md4/`)

- `npy_reader.py`: lectura y escritura segura de arreglos `.npy` con `allow_pickle=False`. Usa `numpy.load(..., mmap_mode="r")` cuando NumPy está disponible y un lector binario puro en biblioteca estándar (`array.array`, `struct`, `ast.literal_eval`) sobre `requests` compatibles con la plataforma actual.
- `artifacts.py`: definición de invariantes de producción (`PRODUCTION_INVARIANTS`: `105,542` artículos, `43,779` textos únicos, `384` dimensiones, modelo `sentence-transformers/all-MiniLM-L6-v2`), descubrimiento y verificación de fuentes privadas (`discover_private_sources`), extracción ZIP segura anti *zip-slip* (`safe_extract_zip`), verificación estricta de `manifest.json` (incluido `model` y hashes SHA-256), validación obligatoria de alineación fila a fila (`alignment_verified=True`: `fila_texto_unico` ↔ `articulo_a_texto_unico.npy`), comprobación offline opcional contra `articles_preparado.parquet` (`verify_catalog_against_parquet` con registro explícito `parquet_crosscheck` en `manifest.json`), y publicación segura desde staging con respaldo previo y rollback ante fallos en Windows (`_promote_staging_dir`).
- `catalog.py`: carga del catálogo (`catalogo_indice.csv.gz`) vinculando `text_idx` a cada `article_id` **antes** de ordenar lexicográficamente, búsqueda por `article_id`/nombre/tipo/descripción, filtro por `product_type_name` y paginación determinista. No consulta las 31.8M transacciones.
- `engine.py`: `CosineSimilarityEngine` con almacenamiento plano compacto en `array('f')` (~64 MiB sin listas de objetos en respaldo stdlib, o matriz `float32` vectorizada con NumPy), producto `1 × U` (sin matriz `U × U`), exclusión del artículo origen y textos idénticos, expansión y orden determinista por `(-coseno_exacto, article_id_asc)` sin redondeo en el ranking, sin relleno artificial `< 5`.
- `evaluation.py`: lectura verificada desde `md4_aporte_vs_jerarquia.csv`, `md4_aporte_vs_jerarquia_conteos.csv`, `md4_diccionario_metricas.json` y `md4_estado_semana12.json` (exige una única fila por modelo `SBERT`/`LSA`/`TFIDF`, denominador `D` consistente y coherencia exacta entre conteos `99/150`, `81/150`, `75/150` y proporciones). Preserva `partition="no_aplica"` y marca `provisional=True` solo en definiciones pendientes de ratificación.
- `provider.py`: punto de entrada `provider` (`status()`, `artifacts()`, `async invoke(...)`) con invariantes estrictas de producción (`PRODUCTION_INVARIANTS`), `require_manifest=True`, ejecución de búsqueda y similitud en `ThreadPoolExecutor(max_workers=2)` para no bloquear el *event loop*, recuperación automática si se corrigen los artefactos sin cambiar `HM_ARTIFACT_ROOT` (reevaluando firma del directorio/`manifest.json`), y errores sanitizados sin rutas locales.

### Frontend (`frontend/src/features/md4/`)

- `view.tsx`: vista integrada automáticamente en `/similitud`, con pestañas `Demostración` y `Evaluación`, buscador por nombre o `article_id` (10 dígitos), filtro por `product_type_name` sobre todo el catálogo con sugerencias (`<datalist>`), sincronización estricta por `nonce` para impedir que respuestas previas del catálogo sobrescriban búsquedas o páginas vigentes, protección frente a carreras de similitud mediante `SimilarityRequestTracker` (cancelación por `AbortController` + verificación de `requestId` y `origin` al cambiar origen, buscar, paginar o desmontar), estados `loading`/`empty`/`error` y estado `unavailable` honesto ante `503`.
- `components/article-card.tsx`: tarjetas sobrias con placeholder neutro (`Sin foto`, sin fotografías inventadas ni precios ficticios), coseno formatado visualmente con `Tooltip` explicativo y criterios textuales compartidos.
- `components/evaluation-panel.tsx`: tabla comparativa SBERT / LSA / TF-IDF con etiqueta `(provisional)` en métricas por ratificar, gráficos `ScientificChart` (ECharts) agrupados estrictamente por `(unit, partition, provisional)` sin mezclar procedencias, definiciones exactas y limitaciones.
- `md4-helpers.ts`: `SimilarityRequestTracker`, funciones puras de formateo coseno, validación, explicación textual y agrupación de métricas.

---

## 2. Estructura de recursos privados y configuración mediante `HM_ARTIFACT_ROOT`

Los recursos privados permanecen fuera del repositorio en la carpeta hermana `Proyecto-Mineria-artefactos/`. `HM_ARTIFACT_ROOT` debe apuntar a la raíz que contiene la subcarpeta `md4`:

```powershell
$env:HM_ARTIFACT_ROOT = (Resolve-Path "../Proyecto-Mineria-artefactos").Path
```

### Inventario lógico verificado (sin rutas privadas ni datos sensibles)

- **Dataset fuente (`md4/dataset/`):** `articles_preparado.parquet` (17,765,123 bytes; SHA-256 `6eca8d3ca9e1cb617e6938ba87880ed9d4752ca4b19989d4d334f4ca826997aa`, verificado contra `entrada_y_entorno.json`).
- **Modelos y vectores (`md4/modelos/MD4/HM_MD4_Modelos_PRIVADO/md4/`):**
  - `manifest_exportacion.json` (generado `2026-11-30T03:16:51.452770+00:00`, 18 archivos verificados).
  - `modelos/catalogo_indice.csv.gz` (3,120,145 bytes; 105,542 artículos; 131 tipos de producto; columnas `article_id`, `product_code`, `prod_name`, `product_type_name`, `product_group_name`, `descripcion_normalizada`, `fila_texto_unico`; SHA-256 `cf0051615747007bd5d816dba10353ef98100aaae323f0051447da1ec5c1647f`).
  - `modelos/articulo_a_texto_unico.npy` (422,296 bytes; `(105542,) <i4`; SHA-256 `115998ead93fc6aa867e4a6585d05010463fdcef19089fc2d47ef628253470ec`).
  - `modelos/sbert_unicos.npy` (67,244,672 bytes; `(43779, 384) <f4`, norma unitaria L2; SHA-256 `2b0cc6868dbd365b14f82545d4971262396b987e976a87515c8a14d88724907c`).
  - `modelos/configuracion.json` (`sentence-transformers/all-MiniLM-L6-v2`, `384`D, `N_articulos=105542`, `N_textos_unicos=43779`).
  - Comparadores históricos persistidos (no ejecutados en runtime): `lsa_unicos.npy`, `lsa_svd.joblib`, `tfidf_unicos.npz`, `tfidf_vectorizador.joblib`, `sbert_modelo_local/`.
- **Evidencias (`md4/modelos/MD4/HM_MD4_Evidencias/md4/`):**
  - `manifest_exportacion.json` (generado `2026-11-30T03:16:51.377908+00:00`, 32 archivos verificados).
  - `md4_aporte_vs_jerarquia.csv` (SHA-256 `befe403e00dc7059179b0ddf0cb6d66b784c63a25665328bcee46c15687be1df`).
  - `md4_aporte_vs_jerarquia_conteos.csv` (SHA-256 `822d80980deebb3405a07482aa47ab53b6218247dbcc935817543f1e7eb80489`).
  - `md4_comparacion_topk_modelos.csv` (SHA-256 `5a5573f8275fcd5b3798a1250e57e145296f7ee0f3d64e2464b82652f8675462`).
  - `md4_diccionario_metricas.json` (SHA-256 `653b0557ae5e1e1d49cf98418c328233cd974a67cca7dffde26dbba7fdfafcfe`).
  - `md4_estado_semana12.json` (SHA-256 `eeb9e9fc973a20f6195180487c26960e30e80897a63605f928cc636577beedb9`).
- **Artefactos preparados en `<HM_ARTIFACT_ROOT>/md4/`:** generados mediante publicación segura con respaldo previo y rollback junto con `manifest.json` (que diferencia `source_sha256` originales y `files` preparados).

---

## 3. Preparación reproducible y auditoría

Desde la raíz del repositorio:

```powershell
# Preparación segura con respaldo y rollback desde dataset/modelos/evidencias (sin modificar originales)
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m app.modules.md4.artifacts prepare-private --dir "$env:HM_ARTIFACT_ROOT\md4"

# Auditoría independiente del directorio preparado
.\.venv\Scripts\python.exe -m app.modules.md4.artifacts audit --dir "$env:HM_ARTIFACT_ROOT\md4"
```

Resultados observados en la auditoría real:
- Artículos auditados: **105,542** (0 `article_id` truncados, 0 duplicados, ceros iniciales conservados).
- Textos únicos auditados: **43,779** × **384** dimensiones (`float32`, 0 `NaN`, 0 `Inf`, 0 vectores de norma cero).
- Discrepancias entre `catalogo_indice.csv.gz` (`fila_texto_unico`) y `articulo_a_texto_unico.npy`: **0**.
- Cobertura de metadatos en `catalogo_indice.csv.gz`: `product_type_name` **100%** (131 tipos), `descripcion_normalizada` **100%**, `color` **0%** (no exportado en el índice compacto; mostrado como `Color no registrado`), fotografías verificadas **0%** (`has_verified_photos=false`).

---

## 4. Algoritmo de recuperación y solución a los hallazgos de auditoría

1. **MD4-OBS-01 (Alineación catálogo/mapping):** `MD4Catalog.load` vincula `fila_texto_unico` (y verifica igualdad 1-a-1 contra `articulo_a_texto_unico.npy`) antes de ordenar lexicográficamente por `article_id`.
2. **MD4-OBS-02 (Invariantes estrictas en producción):** `provider.py` aplica `PRODUCTION_INVARIANTS` (`105,542`, `43,779`, `384`) y `require_manifest=True`; las fixtures sintéticas usan `configure_for_test(invariants=None)` solo dentro de tests.
3. **MD4-OBS-03 (Manifest e identidad):** `audit_md4_artifacts` rechaza manifest faltante, incompleto o con hash divergente; `prepare_from_private_layout` verifica `manifest_exportacion.json` y `entrada_y_entorno.json` originales y realiza publicación segura desde directorio staging con respaldo previo y rollback.
4. **MD4-OBS-04 (Criterio exacto de desempate):** el motor ordena por `(-coseno_exacto, article_id_asc)` sin redondear en la clave de ordenamiento, excluyendo `origin_text_idx` y conservando el redondeo solo en visualización (`number(v, 4)`). `COSINE_TOLERANCE = 1e-5` se reserva exclusivamente a la verificación de paridad `float32`.
5. **MD4-OBS-05 (Organización privada real):** `discover_private_sources` resuelve `dataset/`, `modelos/MD4/HM_MD4_Modelos_PRIVADO/` y `modelos/MD4/HM_MD4_Evidencias/` (con extracción ZIP segura si es necesario) sin obligar a renombrar archivos manualmente.
6. **MD4-OBS-06 (Rigor de metadatos de evaluación):** `evaluation.py` consume directamente `md4_aporte_vs_jerarquia.csv`, `md4_aporte_vs_jerarquia_conteos.csv`, `md4_diccionario_metricas.json` y `md4_estado_semana12.json`; asigna `partition="no_aplica"` en lugar de asumir `"validacion"` y marca `provisional=True` únicamente en métricas declaradas `PROPUESTAS_PENDIENTES_RATIFICACION`.
7. **MD4-OBS-07 (Dependencias y memoria):** preparación por copia binaria directa (`shutil.copy2`, sin `.tolist()` en memoria) y almacenamiento compacto en `array('f')` plano (~64 MiB) en respaldo stdlib con soporte automático NumPy (`mmap_mode="r"`). Ver sección 6 para la recomendación de `numpy`.
8. **MD4-OBS-08 (Certificación científica y E2E reales):** añadida suite dedicada [backend/tests/test_md4_parity.py](../backend/tests/test_md4_parity.py) y recorrido real sin mocks en [frontend/e2e/md4.spec.ts](../frontend/e2e/md4.spec.ts).

### Límites de atomicidad en publicación, recuperación y contraste contra Parquet

- **Límites en Windows/NTFS:** el sistema de archivos no ofrece transacciones multiarchivo nativas. `_promote_staging_dir` mitiga generaciones mezcladas respaldando previamente los archivos existentes en `.prepare_backup_<pid>`, promoviendo los nuevos con `manifest.json` estrictamente al final y ejecutando rollback completo ante `PermissionError` o archivos bloqueados. Este comportamiento quedó validado en pruebas unitarias tanto cuando el fallo ocurre **después de promover parcialmente un archivo v2 al destino** (`test_promotion_rollback_restores_previous_version_on_injected_error`, verificando hashes SHA-256 de los 6 archivos restaurados de v1) como cuando ocurre **durante la fase de respaldo** (`test_promotion_rollback_restores_previous_version_on_backup_error`). Ante un corte abrupto de energía durante el rollback, debe reejecutarse `prepare-private` antes de iniciar el backend.
- **Recuperación sin cambiar `HM_ARTIFACT_ROOT`:** si el módulo arrancó en estado `unavailable` (`503`) por artefactos ausentes o corruptos y luego se corrigen en la misma ruta `HM_ARTIFACT_ROOT`, `MD4Provider` detecta automáticamente la creación o actualización de `manifest.json` (`st_mtime_ns`) y recarga el estado en la siguiente consulta (aunque en producción se recomienda reiniciar el proceso tras regenerar artefactos).
- **Contraste offline contra `articles_preparado.parquet` (`AUD-19` — RESUELTO):**
  - **Ejecución certificada con `pyarrow 26.0.1`** en entorno virtual temporal aislado (sin alterar `.venv` ni `backend/requirements.lock.txt`) sobre `articles_preparado.parquet` (`105,542` filas, `26` columnas) frente a `catalogo_indice.csv.gz` (`105,542` filas, `7` columnas) y reescritura de `manifest.json` vía `prepare-private`.
  - **Columnas directas comparadas (`0` discrepancias en `105,542` filas):** `article_id` (normalizado a 10 dígitos), `product_code`, `prod_name`, `product_type_name` y `product_group_name`. Resultado en `manifest.json`: `parquet_crosscheck.status = "verified_exact_pyarrow"`, `executed = true`, `rows_checked = 105542`.
  - **Columnas derivadas/normalizadas del catálogo compacto:** `descripcion_normalizada` (coincide **105,542 / 105,542** sin discrepancias con `detail_desc_clean` en el Parquet; difiere en 460 filas respecto a `detail_desc` crudo por limpieza/imputación previa del notebook) y `fila_texto_unico` (**0** discrepancias frente a `articulo_a_texto_unico.npy`). El catálogo compacto omite por diseño columnas no usadas en MD4 presentes en el Parquet (`colour_group_name`, códigos de departamento/sección/índice, `detail_desc_raw`, `corpus_texto_nlp`, flags booleanos).
  - **Integridad de fuente:** SHA-256 verificado de `articles_preparado.parquet` (`6eca8d3ca9e1cb617e6938ba87880ed9d4752ca4b19989d4d334f4ca826997aa`) contra `entrada_y_entorno.json`. Cuando `pyarrow` no está instalado en el entorno, `verify_catalog_against_parquet` registra explícitamente `executed = false` (`status = "omitted_pyarrow_not_installed"`).
- **Coordinación pendiente con Castilla (`AUD-18` / núcleo compartido):**
  - En `backend/app/core/routes.py` (línea 36, `async def invoke`), el router central invoca de forma síncrona `provider.status()` antes de `await provider.invoke(...)` sin modificar `routes.py` en este PR.
  - **Reproducción documentada:** `pytest backend/tests/test_md4.py -k test_http_cold_start` (`test_http_cold_start_blocks_event_loop_via_sync_routes_status_while_warm_does_not` sobre `app.main.app` con `httpx.ASGITransport`). En **arranque en frío** (`provider._state is None`), una solicitud ligera paralela (`GET /api/v1/manifest`) queda bloqueada durante la carga inicial (`cold_probe_elapsed >= 0.20s` ante demora simulada de `0.25s`); en **estado caliente** (tras inicializar el proveedor), `POST /api/v1/md4/similares` delega en `ThreadPoolExecutor` y `GET /api/v1/md4/evaluacion` responde antes (`order == ["fast", "slow"]`).
  - **Propuesta técnica mínima para Castilla:** en `backend/app/core/routes.py`, ejecutar `await run_in_threadpool(provider.status)` (o `await asyncio.to_thread(provider.status)`) dentro de `invoke()`, o preinicializar los proveedores durante el evento *lifespan* de arranque. Al aplicar ese ajuste compartido, la prueba `test_http_cold_start_blocks_event_loop_via_sync_routes_status_while_warm_does_not` deberá actualizarse de `cold_probe_elapsed >= 0.20` a `cold_probe_elapsed < 0.20` para acreditar el arranque en frío sin bloqueo.
  - En `scripts/check-privacy.py`, considerar ampliar la comprobación para alertar sobre rutas absolutas del equipo local o esquemas `file:` en documentación Markdown.

### Trazabilidad de auditorías (`AUD-09` a `AUD-20`)

- **Numeración histórica (1.ª auditoría):** `MD4-AUD-09` (carrera en similitud — **RESUELTO**), `MD4-AUD-10` (rollback de publicación — **RESUELTO**), `MD4-AUD-11` (identidad científica y `alignment_verified=True` — **RESUELTO**), `MD4-AUD-12` (concurrencia en *event loop* — **PARCIAL**, completado en `AUD-18`), `MD4-AUD-13` (privacidad y rutas locales en documentación en la numeración original — **RESUELTO**), `MD4-AUD-14` (consistencia estricta de denominadores y conteos en la numeración original — **RESUELTO**), `MD4-AUD-15` (agrupación de gráficos y limpieza de selección — **RESUELTO**).
- **Reauditorías 2, 3 y 4 (`AUD-16` a `AUD-20`):**
  - `AUD-16` (**RESUELTO**): sincronización por `nonce` entre `useQuery(loadArticles)`, `handledNonceRef` y `selectedArticle` en [view.tsx](../frontend/src/features/md4/view.tsx), verificada con ensayos E2E de búsqueda rápida, página vacía y paginación concurrente en [md4.spec.ts](../frontend/e2e/md4.spec.ts).
  - `AUD-17` (**RESUELTO**): pruebas de rollback real tras promoción parcial al destino y ante fallo en respaldo verificando los 6 hashes SHA-256 de la versión anterior en [test_md4.py](../backend/tests/test_md4.py).
  - `AUD-18` (**PARCIAL**): reproducción HTTP del bloqueo en frío por `routes.py` vs progreso concurrente en estado caliente; pendiente únicamente la actualización coordinada en el núcleo compartido (`backend/app/core/routes.py`) a cargo de Castilla junto con la inversión de su aserto en [test_md4.py](../backend/tests/test_md4.py).
  - `AUD-19` (**RESUELTO**): contraste offline ejecutado con `pyarrow 26.0.1` en entorno aislado de certificación sobre los `105,542` artículos de `articles_preparado.parquet` con **0** discrepancias en las 5 columnas directas (`verified_exact_pyarrow`, `executed=true` en `manifest.json`) y verificación exacta de `descripcion_normalizada` vs `detail_desc_clean`.
  - `AUD-20` (**RESUELTO**): `verify_catalog_against_parquet` exige las 5 columnas directas obligatorias (`article_id`, `product_code`, `prod_name`, `product_type_name`, `product_group_name`) en Parquet y catálogo para emitir `verified_exact_pyarrow`, rechazando conjuntos incompletos o divergentes (`test_parquet_crosscheck_requires_all_five_direct_columns_and_detects_mismatch`).

---

## 5. Resultados científicos certificados y paridad top-k

### Paridad de recuperación SBERT (`md4_comparacion_topk_modelos.csv`)

- Consultas evaluadas (`regimen=completo`, `k=5`, `modelo=SBERT`): **30 / 30** (**150 / 150** vecinos).
- Coincidencia exacta de `article_id` en los 5 puestos: **100%** (30/30 consultas).
- Error absoluto máximo en similitud coseno: **≤ 1.12 × 10⁻⁷** (dentro de tolerancia `1e-5`).

### Evaluación automática comparativa (`md4_aporte_vs_jerarquia.csv`, `D=150`, `regimen=completo`, `k=5`)

| Modelo | `TCC@5` (definida) | `TCMG@5` (provisional) | `TCTipo@5` (provisional) | Conteo mismo tipo |
|---|---:|---:|---:|---:|
| SBERT (`all-MiniLM-L6-v2`) | 1.000 (`150/150`) | 0.860 | 0.660 | `99/150` |
| LSA (200D) | 1.000 (`150/150`) | 0.813 | 0.540 | `81/150` |
| TF-IDF | 1.000 (`150/150`) | 0.787 | 0.500 | `75/150` |

- **Estado Semana 12 (`md4_estado_semana12.json`):** `EVALUACION_INCOMPLETA`, `invariantes_aprobadas=true`, `evaluacion_humana_real=false` (la evaluación humana PPS/Kappa no es requisito para la demostración).
- **Limitaciones:** similitud puramente textual entre artículos; no personaliza usuarios ni demuestra preferencia humana o eficacia comercial; TF-IDF y LSA figuran únicamente como comparadores históricos offline.

---

## 6. Rendimiento real medido y coordinación de dependencias

Mediciones locales sobre el entorno compartido actual (`.venv` con dependencias congeladas de `backend/requirements.lock.txt`, respaldo stdlib sin NumPy; hardware Windows con 7.63 GiB RAM utilizable):

| Métrica | Valor observado | Alcance |
|---|---:|---|
| Preparación segura (`prepare-private`) | **5,955.02 ms** | Auditoría completa + manifest + respaldo y rollback |
| Arranque de servicios (`uvicorn` + `next start`) | **6,131.32 ms** | Incluye carga inicial vía `health` |
| Primera carga en frío de MD4 (`provider.status()`) | **3,731.49 ms** | 105,542 artículos + 43,779×384 vectores + evaluación |
| `GET /api/v1/md4/articulos` (20 muestras) | **p50: 40.60 ms · p95: 50.80 ms** | Búsqueda en catálogo real (105,542 filas) |
| `POST /api/v1/md4/similares` (20 muestras, stdlib + executor) | **p50: 2,004.76 ms · p95: 2,097.17 ms** | Producto `1 × 43,779 × 384` sin bloquear event loop |
| `GET /api/v1/md4/evaluacion` (20 muestras) | **p50: 4.67 ms · p95: 5.14 ms** | Respuesta cacheada desde evidencias reales |
| RAM Backend (3 procesos del árbol) | **251.11 MiB WS · 226.10 MiB private** | Con catálogo completo y 43,779×384 embeddings cargados |
| RAM Frontend (2 procesos del árbol) | **105.28 MiB WS · 106.18 MiB private** | Build de producción Next.js |

### Recomendación de dependencia compartida para Castilla

MD4 funciona íntegramente dentro del límite de 10 s y 8 GB RAM usando las dependencias actuales de `backend/requirements.lock.txt`. Para reducir la latencia de `POST /api/v1/md4/similares` de ~2.4 s a unos pocos milisegundos y permitir lectura directa de `.parquet` en `prepare`, se recomienda coordinar con Castilla:
- `numpy` (compatible con Python 3.13 y los artefactos generados originalmente con `numpy==2.1.3`) en `backend/requirements.txt` y regenerar `backend/requirements.lock.txt`.
- Opcionalmente `pyarrow` solo si se requiere leer `.parquet` directo en el entorno de preparación (el runtime no usa Parquet).

---

## 7. Guía rápida de demostración local

```powershell
# 1. Definir raíz externa de artefactos
$env:HM_ARTIFACT_ROOT = (Resolve-Path "../Proyecto-Mineria-artefactos").Path

# 2. (Primera vez o tras actualizar artefactos) preparar y auditar
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m app.modules.md4.artifacts prepare-private --dir "$env:HM_ARTIFACT_ROOT\md4"

# 3. Iniciar backend y frontend (o usar pwsh -File scripts/Start.ps1 con PowerShell 7)
# Backend: ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
# Frontend: npm run start (tras npm run build)
```

Abrir `http://localhost:3000/similitud`, buscar por nombre o `article_id` (por ejemplo `0503569028` o `0108775015`), pulsar **Consultar 5 similares** y abrir la pestaña **Evaluación**.

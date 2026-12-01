# Implementación del módulo MD4 — Similitud textual de artículos

**Responsable:** Gabriel Poma (`GabrielPGu`)  
**Rama:** `trabajo/poma/md4-similitud-semantica`  
**Issues asociadas:** `#11` (MD4-01), `#12` (MD4-02), `#13` (MD4-03), `#14` (MD4-04), `#15` (MD4-05)  
**Estado actual:** **IMPLEMENTACIÓN PARCIAL** (código, contratos, interfaz, pruebas unitarias/contractuales/E2E con fixtures sintéticas y estado de indisponibilidad completados; **pendiente** obtención local de artefactos privados reales y verificación de paridad científica sobre los 105,542 artículos / 43,779 textos únicos).

---

## 1. Arquitectura interna y directorios

El módulo MD4 respeta íntegramente el aislamiento definido en `docs/18_CONTRATO_CONGELADO.md` y `docs/19_OPERACION_PLATAFORMA.md`, sin modificar `backend/app/core/`, `backend/app/main.py`, `contracts/openapi.json`, `frontend/src/components/shared/`, `frontend/src/lib/` ni `frontend/src/app/layout.tsx`.

### Backend (`backend/app/modules/md4/`)

| Archivo | Responsabilidad |
|---|---|
| `__init__.py` | Paquete del módulo (sin carga de datos al importar). |
| `npy_reader.py` | Lectura y escritura segura de archivos `.npy` (`allow_pickle=False`). Usa `numpy.load(..., mmap_mode="r")` si NumPy está instalado y un lector/escritor puro en biblioteca estándar (`struct`, `array`, `ast.literal_eval`) cuando NumPy aún no forma parte de `requirements.lock.txt`. |
| `artifacts.py` | Resolución mediante `HM_ARTIFACT_ROOT`, auditoría SHA-256, validación de formato `article_id` de 10 dígitos, alineación catálogo→mapping→embeddings, verificación de finitud y norma no nula, y CLI reproducible offline (`audit` y `prepare`). |
| `catalog.py` | Carga en memoria acotada de `catalogo_indice.csv.gz` (sin consultar las 31.8M transacciones), búsqueda por `article_id`/nombre/descripción, filtro por `product_type_name` y paginación determinista. |
| `engine.py` | Motor de similitud coseno `CosineSimilarityEngine`: normalización L2 en `float32`, producto vector-matriz `1 × U` (sin materializar matriz `U × U`), exclusión de origen y textos idénticos, desempate determinista por `article_id` ascendente y tolerancia `1e-5`. |
| `evaluation.py` | Carga verificada de `md4_comparacion_topk_modelos.csv` y `md4_diccionario_metricas.json` sin valores hardcodeados en código; generación de `Evaluation` con metadata y notas metodológicas. |
| `provider.py` | Exporta `provider` conforme al protocolo `Provider` (`status()`, `artifacts()`, `async invoke(...)`) con carga perezosa cacheada y manejo de indisponibilidad (`503`), recurso inexistente (`404`) y errores sanitizados. |

### Frontend (`frontend/src/features/md4/`)

| Archivo | Responsabilidad |
|---|---|
| `view.tsx` | Vista principal descubierta automáticamente en `/similitud` con pestañas `Demostración` y `Evaluación`, buscador, filtro por tipo, selector de casos reales cargados, origen, hasta 5 vecinos y estado `unavailable` honesto ante `503`. |
| `components/article-card.tsx` | Tarjeta sobria de catálogo con placeholder neutro de categoría (`Sin foto`, sin imágenes inventadas), score coseno con tooltip explicativo y barra visual proporcional sin conversión a porcentaje de probabilidad. |
| `components/evaluation-panel.tsx` | Panel de evaluación automática que consume `GET /api/v1/md4/evaluacion`, tabla comparativa SBERT/LSA/TF-IDF, gráficos ECharts cargados dinámicamente (`ScientificChart`) agrupados por unidad y partición, definiciones y limitaciones. |
| `md4-helpers.ts` | Utilidades puras de formateo coseno, validación de búsqueda, explicación factual de similitud (tipo, color, términos compartidos) y agrupación de métricas para gráficos. |

### Pruebas

- `backend/tests/test_md4.py`: auditoría, preparación offline, casos positivos y negativos HTTP, conservación de ceros iniciales, exclusión de origen/duplicados, desempates, no relleno <5, evaluación y 503 sin artefactos (usando fixtures sintéticas aisladas en `tmp_path`).
- `frontend/tests/md4.test.ts`: helpers MD4 y validaciones contractuales del cliente `api.md4.*`.
- `frontend/e2e/md4.spec.ts`: recorrido Playwright en `1366×768` y `1440×900` (estado 503 real y flujo completo con respuestas interceptadas, navegación por teclado y `axe-core` WCAG 2.0 A/AA y 2.1 AA).

---

## 2. Artefactos necesarios y configuración mediante `HM_ARTIFACT_ROOT`

Los archivos privados permanecen **fuera** del repositorio Git. El entorno apunta mediante `HM_ARTIFACT_ROOT` a la carpeta raíz externa, dentro de la cual debe existir la subcarpeta `md4`:

```text
<HM_ARTIFACT_ROOT>/
└── md4/
    ├── catalogo_indice.csv.gz
    ├── sbert_unicos.npy
    ├── articulo_a_texto_unico.npy
    ├── md4_comparacion_topk_modelos.csv
    ├── md4_diccionario_metricas.json
    └── manifest.json                  (recomendado, verificado por SHA-256 si existe)
```

Configuración en PowerShell antes de iniciar el backend:

```powershell
$env:HM_ARTIFACT_ROOT = "C:\ruta_privada_fuera_del_repo\artefactos_hm"
```

### Especificación esperada de artefactos

- `catalogo_indice.csv.gz` (o `.csv`): columnas `article_id` (10 dígitos con ceros iniciales, sin duplicados), `name` (o `prod_name`), `product_type_name`, `color` (o `colour_group_name`, opcional), `description` (o `detail_desc`, opcional). Referencia auditada: **105,542 artículos**.
- `sbert_unicos.npy`: matriz `float32` 2D de forma `(U, D)` en C-order sin Pickle (`allow_pickle=False`). Referencia auditada: `(43,779, 384)` para `all-MiniLM-L6-v2`. Sin `NaN`, `Inf` ni vectores de norma cero.
- `articulo_a_texto_unico.npy`: vector entero 1D de longitud igual al catálogo (`105,542`), con índices válidos en `[0, U)`.
- `md4_comparacion_topk_modelos.csv` y `md4_diccionario_metricas.json`: resultados automáticos verificados de evaluación top-5 (SBERT, LSA y TF-IDF) y diccionario de definiciones, unidades, particiones y tamaño muestral.

---

## 3. Preparación reproducible y auditoría offline

Con el entorno `.venv` activado desde `backend/`:

```powershell
# Auditar un directorio ya preparado (usando --expected-dim 384 para SBERT real)
../.venv/Scripts/python -m app.modules.md4.artifacts audit --dir "$env:HM_ARTIFACT_ROOT\md4" --expected-dim 384

# Preparar desde fuentes locales privadas y generar manifest.json con SHA-256
../.venv/Scripts/python -m app.modules.md4.artifacts prepare `
  --catalog "RUTA_PRIVADA\articles_preparado.parquet" `
  --embeddings "RUTA_PRIVADA\sbert_unicos.npy" `
  --mapping "RUTA_PRIVADA\articulo_a_texto_unico.npy" `
  --eval-csv "RUTA_PRIVADA\md4_comparacion_topk_modelos.csv" `
  --eval-dict "RUTA_PRIVADA\md4_diccionario_metricas.json" `
  --out "$env:HM_ARTIFACT_ROOT\md4" `
  --expected-dim 384
```

**Nota sobre Parquet:** leer directamente `.parquet` en `prepare` requiere `pyarrow` instalado en el entorno offline de preparación (o exportar previamente a CSV). El runtime del servidor web nunca lee Parquet ni carga las 31.8 millones de transacciones.

---

## 4. Contratos utilizados y algoritmo de recuperación

- `GET /api/v1/md4/articulos` (`Scientific[ArticlePage]`): búsqueda insensible a mayúsculas por `article_id`, `name`, `product_type_name` o `description`, filtro exacto por `product_type_name`, `offset >= 0`, `limit` en `1..50`.
- `POST /api/v1/md4/similares` (`Scientific[Similarity]`): recibe `{ "article_id": "<10 dígitos>", "top_k": 5 }`. Devuelve `404` si el ID no existe, `422` si el formato o `top_k` incumplen el contrato, `503` si los artefactos no están disponibles.
- `GET /api/v1/md4/evaluacion` (`Scientific[Evaluation]`): devuelve métricas con metadata individual por partición/unidad y notas de alcance.

### Algoritmo de similitud coseno

1. Al cargar los artefactos, cada fila de `sbert_unicos.npy` se normaliza por su norma L2 (`float32`).
2. Para cada texto único `u`, se precalcula un artículo representante determinista eligiendo el menor `article_id` lexicográfico (10 dígitos) asociado a `u`.
3. Ante una consulta por `article_id`:
   - Se obtiene `u_origen = articulo_a_texto_unico[idx_origen]`.
   - Se calcula el producto interno de `unit[u_origen]` contra todos los vectores unitarios únicos (`1 × U`), evitando construir una matriz `U × U` (~7.6 GB en float32).
   - Se excluye `u_origen`, lo que elimina automáticamente tanto el artículo origen como cualquier otro SKU con texto duplicado idéntico al origen.
   - Los puntajes se acotan a `[-1.0, 1.0]` y se redondean a 6 decimales (`tolerancia numérica documentada: 1e-5` respecto a `float32`).
   - Se ordena por `(-round(coseno, 6), article_id_representante)` mediante `heapq.nsmallest(5, ...)`, asegurando desempate determinista.
   - Si existen menos de 5 textos únicos candidatos, se devuelven únicamente los vecinos reales disponibles sin relleno artificial.

---

## 5. Evaluación científica y limitaciones

- **Métricas documentadas en proyecto (pendientes de corroboración contra ZIP de evidencias real):** cobertura top-5 (`150/150` para SBERT, LSA y TF-IDF) y proporción de vecinos del mismo `product_type_name` a `@5` (`0.660` SBERT, `0.540` LSA, `0.500` TF-IDF).
- **Decisión implementada:** el endpoint `GET /api/v1/md4/evaluacion` **no** contiene estos valores hardcodeados; exige leerlos directamente de los archivos reales de evidencia.
- **Alcance y advertencias:**
  - No se requiere evaluación humana PPS/Kappa para habilitar la demostración.
  - Los resultados miden proximidad textual automática y coincidencia estructural de tipo de producto; **no** demuestran preferencia humana, eficacia comercial ni personalización por usuario.
  - TF-IDF y LSA (200D) se presentan únicamente como comparadores históricos de evaluación offline; la interfaz no ofrece selectores ficticios para ejecutarlos.
  - El catálogo auditado carece de fotografías oficiales o URLs verificadas; la interfaz usa placeholders neutros y nunca asocia fotos aleatorias a SKU.

---

## 6. Rendimiento, dependencias y bloqueos pendientes

### Estrategia de memoria (8 GB RAM, Windows)

- Sin necesidad de PyTorch ni `sentence-transformers` en runtime.
- `sbert_unicos.npy` (`43,779 × 384` `float32`) ocupa ~64.1 MiB en RAM (o mapeado en disco con `mmap_mode="r"` cuando NumPy está disponible).
- El cálculo por petición es un único producto vector-matriz `(43,779, 384) @ (384,)` sin asignaciones `U × U`.

### Coordinación de dependencias compartidas

Actualmente `backend/requirements.lock.txt` no incluye `numpy` (y `backend/requirements.txt` permanece reservado al núcleo compartido). Para no alterar archivos compartidos en este PR sin coordinación con Castilla, `npy_reader.py` y `engine.py` funcionan tanto con **NumPy vectorizado** (automático si `numpy` está instalado) como con un **respaldo puro en Python estándar** (`array.array` + `math.fsum`). Para la ejecución con el volumen completo real (`43,779 × 384`) en exposición se recomienda coordinar con Castilla la incorporación de `numpy` en `backend/requirements.txt` y `backend/requirements.lock.txt`.

### Bloqueos reales registrados

1. **Artefactos privados ausentes en el entorno actual:** no se localizaron localmente `articles_preparado.parquet`, ZIP de modelos MD4, ZIP de evidencias MD4 ni credenciales de Kaggle CLI.
2. **Validaciones dependientes de artefactos reales (pendientes):**
   - Verificación de correspondencia exacta `105,542` artículos ↔ `43,779` textos únicos × `384` dimensiones.
   - Prueba de paridad top-5 y evaluación contra las evidencias originales del ZIP MD4.
   - Medición de latencia `p50`/`p95` y RSS con el catálogo y matriz SBERT completos cargados.

---

## 7. Guía rápida de demostración local

1. Definir `$env:HM_ARTIFACT_ROOT` apuntando al directorio privado validado que contiene `md4/`.
2. Verificar la auditoría con `../.venv/Scripts/python -m app.modules.md4.artifacts audit --dir "$env:HM_ARTIFACT_ROOT\md4" --expected-dim 384`.
3. Iniciar servicios desde la raíz con `pwsh -File scripts/Start.ps1` (o en desarrollo: `uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log` y `npm run dev` en `frontend/`).
4. Abrir `http://localhost:3000/similitud`:
   - Seleccionar uno de los casos reales del catálogo o buscar por nombre / `article_id` de 10 dígitos.
   - Pulsar **Consultar 5 similares** para inspeccionar los vecinos, su similitud coseno (con tooltip explicativo) y los criterios textuales compartidos.
   - Cambiar a la pestaña **Evaluación** para revisar la tabla y gráficos comparativos SBERT vs LSA vs TF-IDF junto con sus definiciones y limitaciones.

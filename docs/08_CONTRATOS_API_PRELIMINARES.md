# Contratos REST propuestos — especificación, no código

**Estado:** preliminar; deben congelarse después de validar artefactos y antes de desarrollo paralelo. API prevista en `http://127.0.0.1:8000/api/v1`; el navegador accederá preferentemente mediante proxy local Next.js. IDs de artículo siempre como cadena, fechas en ISO y números con unidad/partición documentadas.

## Contratos previstos

| Operación | Entrada mínima | Respuesta esperada | Reglas importantes |
|---|---|---|---|
| GET `/api/v1/health` | — | Estado técnico de los cuatro módulos | No revelar rutas privadas |
| GET `/api/v1/manifest` | — | Modelos, digests, cutoff y versiones | No exponer secretos |
| GET `/api/v1/dashboard/resumen` | — | Conteos agregados y estado de evaluación | Nunca score común MD1–MD4 |
| POST `/api/v1/md1/segmentar` | Recencia, frecuencia, agregado `price` | Segmento, distancias, modelo | Transformación idéntica al notebook |
| GET `/api/v1/md1/perfiles` | — | Perfiles RFM agregados | Sin customer IDs |
| GET `/api/v1/md1/evaluacion` | — | Métricas K-Means/PAM y sensibilidad | Aclarar muestra de 4,000/2,000 |
| GET `/api/v1/md2/categorias` | Búsqueda opcional | Lista de tipos válidos | Vocabulario `product_type_name` |
| POST `/api/v1/md2/reglas/buscar` | Lista de uno o dos tipos; criterio/limit | Reglas compatibles + métricas | No inventar recomendaciones SKU |
| GET `/api/v1/md2/evaluacion` | — | Persistencia, umbrales y estabilidad | Indicar alcance categórico |
| GET `/api/v1/md3/serie` | Rango visual acotado | Fechas + recuento diario | Visual, no refit |
| POST `/api/v1/md3/pronosticar` | Horizonte fijo 7 | Fechas y predicciones desde origen 2020-06-03 | No fechas actuales ni arbitrarias |
| GET `/api/v1/md3/evaluacion` | — | Validación/test/residuos separados | Test retrospectivo |
| GET `/api/v1/md4/articulos` | Texto/ID, paginación y filtros básicos | Artículos existentes + metadatos | Mantener ceros iniciales |
| POST `/api/v1/md4/similares` | ID de catálogo + top_k (por defecto 5) | Vecinos, coseno y procedencia | Excluir origen/duplicados |
| GET `/api/v1/md4/evaluacion` | — | Comparaciones automáticas y fuentes | No declarar relevancia humana |

## Semántica y errores previstos

- Entrada inválida: 422 con explicación específica y campo; recurso que no existe: 404; modelo/índice no disponible: 503; error interno imprevisto: 500 sin traza sensible.
- Evitar un 200 que contenga errores ocultos o resultados mock.
- Cada salida científica debe incluir nombre/versión del artefacto y partición cuando sea evaluación; cualquier valor del ejemplo está sujeto a prueba de paridad.
- Las operaciones de evaluación entregan información **congelada del ZIP**; no reportan entrenamiento nuevo.
- No permitir cargas de archivo ni consultas por customer_id desde API de exposición.

## Congelación contractual futura

Cuando existan adaptadores de inferencia verificados, formalizar esquemas Pydantic/OpenAPI, tolerancias numéricas, orden de resultados, límites y errores. **Este documento no autoriza ni contiene implementación de endpoint.**

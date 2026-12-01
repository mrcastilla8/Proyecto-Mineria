# Modelos, métricas y restricciones metodológicas

Los valores proceden de la auditoría CRISP-DM del 30-11-2026 y de sus ZIP de modelos/evidencias. Se trata de resultados **históricos de evaluación**, no de una ejecución actual del futuro sistema.

## MD1 — Segmentación de clientes

- Selección: **K-Means k=2**; comparador PAM/K-Medoids k=2.
- Ajuste sobre muestra de 4,000; evaluación retenida sobre 2,000 perfiles.
- Variables ordenadas: `recencia_dias`, `frecuencia_registros`, `valor_agregado_price`.
- Artefactos: `kmeans_k2.npz`, `pam_k2.npz`; centros, medianas y escalas de transformación.
- Evidencia K-Means: Silhouette **0.5023318**, ARI inicializaciones **0.9938018**, ARI remuestreo **0.9804570**. PAM: Silhouette **0.4838500**, ARI remuestreo **0.8661225**.
- Perfiles de test: segmento 0, **1,428** observaciones (71.4%, recencia mediana 262.5, frecuencia 5, agregado `price` 0.1459); segmento 1, **572** (28.6%, recencia 43, frecuencia 45, agregado `price` 1.2079).
- Advertencias: el tratamiento de variables afecta la estabilidad; no equiparar agregación de `price` a ingresos, ni exponer IDs de clientes.
- Bloqueante para paridad de API: reproducir exactamente las transformaciones a partir de NPZ y fixtures del notebook; no inferir el proceso por intuición.

## MD2 — Asociación de tipos de producto

- Modelado: Apriori/FP-Growth para descubrir reglas; el artefacto de consulta es un **ruleset congelado**, no un estimador que se ejecute online.
- **1,717 reglas**, **1,831 itemsets**; vocabulario de **76 tipos de producto**; cestas binarias por **cliente-día**.
- Test: **20/20 reglas congeladas persistieron**, sobre **1,040,904 cestas**. Esto **no** avala toda regla de desarrollo ni implica efecto causal.
- Ejemplo en desarrollo: `Swimsuit + Swimwear bottom -> Bikini top`, confianza 0.8684, lift 13.58; evidencia de test de esa regla muestra confianza 0.8346 y lift 12.8639. Identificar claramente particiones.
- La evaluación oficial mantiene `EVALUACION_INCOMPLETA` respecto de factibilidad por **article_id**. El producto se limita a `product_type_name`; no bloquear por ello la demo categórica, pero tampoco presentar evaluación completa por SKU.
- `price` y la coocurrencia no son tickets reales garantizados; no expresar reglas como causalidad o compra futura segura.

## MD3 — Pronóstico de volumen de registros

- Selección de validación: **SARIMA(1,0,1)(0,1,1,7)** frente a baseline Naive; comparador ETS.
- El modelo persistido es un **refit** entrenado con **623 días hasta el 03-06-2020**. Horizonte admisible: **7 días posteriores al origen congelado**.
- MAE validación: SARIMA **7,768.402**, Naive **7,969.705**, ETS **8,074.413** (15 orígenes, 105 predicciones).
- MAE test reportado: **7,493.826**, RMSE **12,175.868**, sesgo **−236.131**, 105 predicciones. **Test retrospectivo**: ya se había visto antes de la modificación del protocolo v3. No atribuir a esta lectura independencia estadística nueva.
- Target: **cantidad de registros/transacciones diarios**, no ventas monetarias, demanda real con stock, ingresos ni pronósticos presentes.
- Artefactos Pickle de Statsmodels: verificar versión/procedencia y deserializar solamente en ambiente aislado de confianza antes de usar; las comprobaciones SHA del manifest no garantizan seguridad de pickle.
- No confundir refit único con los 15 modelos por origen utilizados para medir rendimiento.

## MD4 — Similitud textual de artículos

- Catálogo **105,542 artículos**, **43,779 textos únicos**; métodos TF-IDF, LSA (200 D) y Sentence-BERT `all-MiniLM-L6-v2` (384 D).
- Modo principal de la demo: **SBERT mediante vectores ya calculados** y coseno; comparaciones TF-IDF/LSA únicamente si se pueden cargar con RAM acotada.
- Evaluación automática reportada: cobertura top-5 **150/150** para los tres; proporción de vecinos del mismo tipo a top-5: **SBERT 0.660**, **LSA 0.540**, **TF-IDF 0.500**. Las fórmulas de algunas tasas están **propuestas** y requieren documentar/ratificar su definición antes de llamarlas métricas finales.
- No hay evaluación humana completa PPS/Kappa. Por decisión del proyecto **no es necesaria para habilitar la demostración**. No afirmar preferencia humana, eficacia comercial ni superioridad semántica validada por usuarios.
- `article_id` es una cadena de **10 caracteres**; preservar ceros iniciales. Alinear índice/array/catálogo, desduplicar textos idénticos, excluir origen de su top-k.
- El dataset no incluye fotografías ni URLs de imágenes. Un placeholder de categoría es honesto; no asociar imágenes aleatorias a SKU.

## Política transversal

Las comparaciones de modelos se hacen **dentro de cada objetivo**, jamás mediante una nota o puntuación global. Todo KPI debe declarar unidad, partición, tamaño de evaluación y fuente cuando corresponda. Los ejemplos de interfaz nunca sustituyen las salidas verificables de los artefactos.

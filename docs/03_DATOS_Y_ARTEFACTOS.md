# Datos preparados, artefactos y trazabilidad

## Dataset privado en Kaggle

Fuente identificada por auditoría: dataset privado del proyecto H&M, con cuatro Parquet. El identificador remoto preciso y credenciales operativas se gestionan **fuera del repositorio público**; Codex podrá usar Kaggle CLI autenticado en la máquina del responsable al recibir autorización para implementar.

| Nombre de archivo | Filas | Uso previsto |
|---|---:|---|
| `articles_preparado.parquet` | 105,542 | Metadatos, textos y categorías del catálogo |
| `clientes_preparados.parquet` | 1,371,980 | Descripción y auditoría de clientes; no exponer identificadores |
| `clientes_vista_segmentacion.parquet` | 1,371,980 | Variables demográficas, **no** vista RFM completa |
| `transacciones_preparadas.parquet` | 31,788,324 | Agregación histórica RFM, cestas y serie diaria |

Transacciones: cinco columnas (`t_dat`, `customer_id`, `article_id`, `price`, `sales_channel_id`), fechas **2018-09-20 a 2020-09-22**. Las claves `article_id` y `customer_id` verificadas enlazan con sus maestros. Total Parquet reportado ~678 MB según auditoría; **no** conviene cargarlo íntegramente a Pandas al iniciar.

No se identificó columna de imagen/URL de imagen. La existencia del identificador H&M no prueba que exista una URL pública usable ni licencia para imágenes.

## Modelos y evidencias

Existen **ocho ZIP** privados (modelo + evidencia por MD). Fueron revisados y sus manifests coincidieron en longitud y SHA-256 interno. Esto detecta corrupción accidental, **no** certifica la procedencia externa ni ejecutabilidad en Windows.

| MD | Artefactos necesarios después de preparación | Evidencias para vistas |
|---|---|---|
| MD1 | NPZ de centros/transformaciones; perfiles | Métricas, sensibilidad, estabilidad y perfiles por segmento |
| MD2 | Reglas CSV, itemsets, contrato de cestas | Reglas congeladas test, Jaccard, umbrales |
| MD3 | Refit SARIMA y baseline, serie diaria admisible | Pronósticos de validación/test, métricas, residuos |
| MD4 | Catálogo índice, mapping artículo→texto, matriz SBERT | Top-k, tasas automáticas, comparaciones TF-IDF/LSA |

## Preparación offline futura (aún no implementada)

1. Validar versiones y digests de Parquet y ZIP originales.
2. Reproducir reglas de transformación y emparejamientos contra fixtures de los notebooks.
3. Crear una **vista RFM agregada compacta** para casos de demostración; excluir clientes sin suficiente historial.
4. Exportar vocabulario y ruleset MD2 sin rerun de Apriori/FP-Growth.
5. Preparar serie hasta cutoff admisible y únicamente estados de pronóstico necesarios para MD3.
6. Crear índice compacto de artículos y representaciones alineadas para MD4, con un método determinista de top-k.
7. Producir tablas ligeras para gráficos, preservando periodos y particiones.
8. Generar un manifiesto de versión con SHA-256 por archivo, software de preparación y fecha.

El procesamiento de transacciones grandes debe usar DuckDB/PyArrow con escaneo columnar, spill a disco y límites conservadores de memoria, **no** sesiones Pandas que dupliquen 31.8 millones de filas.

## Privacidad y distribución

- Los Parquet, ZIP, modelos, imágenes originales y registros individuales **no se versionan en un repositorio público**.
- Nada de tokens de Kaggle, sesiones, accesos, cookies ni secretos en Git, prompts o reportes públicos.
- Al publicar documentos solo usar cifras agregadas, nombres lógicos y restricciones metodológicas.
- Registrar que los hashes lógicos de notebooks no coinciden directamente con un SHA-256 documentado por archivo Parquet; esa identidad de versión sigue pendiente de cerrar.
- Los datasets se mantienen fuera del árbol Git y el futuro sistema nunca ofrece búsquedas públicas por `customer_id` o `postal_code`.

## Fuente no disponible durante esta entrega documental

No se adjuntan físicamente los ocho ZIP de modelo/evidencias ni los Parquet. Este paquete **solo documenta** su inventario auditado y el procedimiento futuro. Ninguna salida del sistema puede presentarse como ya implementada.

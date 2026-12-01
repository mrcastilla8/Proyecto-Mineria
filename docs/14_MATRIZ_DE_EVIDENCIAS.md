# Matriz de evidencias → pantallas

Los ZIP de modelos y evidencias se mantienen fuera del repositorio. Esta matriz sirve para que el futuro equipo de implementación no sustituya datos verificados por valores 'bonitos' de una maqueta.

| Módulo | Fuente de modelo | Evidencia verificada (nombre lógico) | Destino UI | Precisión necesaria |
|---|---|---|---|---|
| Inicio | Inventario Parquet | Conteos de artículos/clientes/transacciones y fechas | Tarjetas de contexto | Aclarar 'registros' y periodo histórico |
| MD1 | `kmeans_k2.npz` | `md1_decision_final.json`, `md1_perfiles_finales.csv`, `md1_evaluacion_k_y_estabilidad.png`, `md1_sensibilidad.csv` | Segmento, comparación RFM, Evaluación | Test retenido n=2,000; ajuste n=4,000 |
| MD2 | `reglas_desarrollo.csv`, `contrato_cestas.json` | `md2_reglas_congeladas_test.csv`, `md2_resumen_prueba_final.json`, Jaccard/umbrales PNG/CSV | Regla, métricas y persistencia | Diferenciar métricas desarrollo y test |
| MD3 | `SARIMA_101_011_7.pkl`, `baseline_estado.json` | `seleccion_congelada.json`, `md3_pronosticos_validacion.csv`, `md3_pronosticos_test.csv`, `md3_metricas_test.csv`, `serie_diaria_y_canales.csv` | Forecast, MAE y comparación, residuos | Validación vs test retrospectivo; refit único vs orígenes múltiples |
| MD4 | `sbert_unicos.npy`, `articulo_a_texto_unico.npy`, `catalogo_indice.csv.gz` | `md4_comparacion_topk_modelos.csv`, `md4_diccionario_metricas.json`, gráficos evaluación cosenos/jerarquía/solapamiento | Top-k de artículos y comparación de métodos | Scores son coseno; métricas automáticas estructurales |

## Regla de reconstrucción

Siempre que haya tabla origen, reconstruir gráfico interactivo en ECharts manteniendo definición, muestra, periodo y partición. Cuando solo haya PNG, usar imagen estática como evidencia o construir datos derivados **solo** si una fuente tabular permite reproducirla fielmente. No aproximar una gráfica desde una captura ni dibujar bandas estadísticas sin cálculo verificable.

## Rastro de origen que debe acompañar a cada gráfico futuro

- Nombre de artefacto/CSV de origen.
- Modelo y versión.
- Población/tamaño N o periodo temporal.
- Partición desarrollo/validación/test si corresponde.
- Significado y unidad de la métrica.
- Fecha/digest de fuente cuando se haya fijado.

Las cifras de la documentación reflejan la auditoría preimplementación, **no** una nueva certificación de ejecución local.

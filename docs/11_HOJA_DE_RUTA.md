# Hoja de ruta delegable — etapas futuras

**Advertencia:** solo planificación. El encargo inicial a Codex es publicar **documentación Markdown en `master`**. Ninguna de las etapas siguientes está autorizada por el presente paquete.

## Etapa 0 — Repositorio documental (encargo actual)

Publicar `README.md`, `AGENTS.md` y `docs/**/*.md`, comprobar rama principal `master` y ausencia de otros archivos. No crear código, workflows, issues, PR ni instalación de dependencias.

## Etapa 1 — Paridad y fuentes (posterior autorización)

Localizar ZIP privados y Parquet mediante Kaggle CLI; fijar manifiestos y versiones. Verificar transformaciones MD1, reglas MD2, carga segura MD3 y mapping MD4. Congelar casos de demostración. **Puerta de salida:** paridad con notebooks y procedencia.

## Etapa 2 — Adaptación de datos/artefactos

Preparar offline vista RFM y catálogo mínimo, reglas indexadas, serie/CSV de evaluación, SBERT indexado. Reducir memoria. **Puerta de salida:** documentación de tamaño/RSS y reproducibilidad, sin alterar resultados de evaluación.

## Etapa 3 — API FastAPI

Implementar interfaces versionadas, validación y respuestas reales; sin pantallas ni mocks exhibidos como resultados. **Puerta:** pruebas de inferencia/contract y error.

## Etapa 4 — Interfaz Next.js

Diseñar sistema visual y cinco pantallas, después enlazar API. Gráficos ECharts solo con interacciones útiles y datos trazables. **Puerta:** narrativa correcta de cada MD sin scroll/clics excesivos.

## Etapa 5 — Integración, operación y CRISP-DM

Pruebas Windows local y laptop 8 GB, documentación de arranque/parada, evaluación de accesibilidad, demo cronometrada, evidencias de fase 6 y revisión. **Puerta:** informe final, capturas reales y auditoría de repositorio.

## Forma de trabajo recomendada

Para cada futura tarea: especificar objetivo, fuentes, restricciones, archivos esperados, prueba mínima, evidencia y criterio de aceptación. Mantener decisiones científicas congeladas; no permitir que el agente 'mejore' métricas cambiando silenciosamente el dataset, el test o los algoritmos.

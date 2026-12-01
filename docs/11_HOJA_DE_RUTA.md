# Hoja de ruta delegable — etapas futuras

**Advertencia:** este documento y las issues enlazadas son planificación. El primer commit documental y la formalización de issues ya se completaron. Ninguna etapa de implementación está autorizada por la mera publicación del plan; requerirá una instrucción separada del usuario.

## Etapa 0 — Repositorio documental (encargo actual)

Publicar la documentación inicial en `master`; completado en el commit inicial.

## Planificación paralela del equipo (completada)

La división entre cinco integrantes y las 25 issues se documentan en `docs/16_PLAN_TRABAJO_PARALELO_EQUIPO.md` y `docs/17_MATRIZ_ISSUES.md`. La invitación a cuatro colaboradores está pendiente de aceptación. Esta planificación no inicia la Etapa 1.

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

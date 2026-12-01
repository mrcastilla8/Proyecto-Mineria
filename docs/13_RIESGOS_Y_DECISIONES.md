# Decisiones vigentes, riesgos y bloqueos relativos

## Decisiones cerradas

| Tema | Decisión | No hacer |
|---|---|---|
| Entrega inicial | Solo documentación Markdown en `master` | Programar o desplegar |
| Plataforma | Local Windows, Next.js + FastAPI | Introducir nube obligatoria |
| Pantallas | Cinco: Inicio, MD1, MD2, MD3, MD4 | Sexta pantalla de Metodología |
| Experiencia | Exposición guiada por equipo | Formularios complejos para uso docente ficticio |
| Visuales | Interactividad con valor analítico | Gráficos decorativos, filtros vacíos |
| MD2 | Reglas por categoría | Presentar reglas por SKU |
| MD3 | Forecast histórico 7 días | Presentar pronósticos actuales |
| MD4 | SBERT precalculado, comparación opcional | Entrenar/redes neuronales en cada consulta |
| MD4 evaluación | Automática suficiente para prototipo, con límites | Exigir PPS humana o afirmar relevancia humana |
| Privacidad | No subir datos/ZIP privados al repo público | Publicar assets sin autorización |

## Riesgos priorizados

| Riesgo | Impacto | Mitigación/decisión antes de implementar |
|---|---|---|
| Mismatch NPZ de MD1 con transformaciones notebook | Alto | Fixtures y pruebas de paridad con reglas exactas |
| MD2 por categorías interpretado como SKU | Alto metodológico | Etiquetas/contexto visibles, contrato categórico |
| SARIMA Pickle inseguro o incompatible con Windows | Alto | Procedencia, aislamiento, versiones verificadas y carga medida |
| Test MD3 presentado como nuevo/independiente | Alto metodológico | Advertencia de retrospectividad en vista y evidencia |
| `article_id` MD4 pierde ceros o rompe mapping | Alto | Strings de 10 caracteres y prueba fila-a-fila |
| Métricas MD4 provisionales interpretadas como satisfacción | Alto metodológico | Definir tasas, indicar automatización y alcance |
| 8 GB RAM se exceden por PyTorch/Pandas o estados simultáneos | Medio–alto | Offline, un worker, índices compactos y RSS medido |
| Fotos inexistentes o sin licencia | Medio visual | Tarjetas editoriales con texto real; fotos opcionales verificadas |
| Deriva entre Parquet y versiones de artefactos | Medio–alto | SHA-256 por archivo, contrato de fuente y procedencia |
| Repo público con datos privados | Muy alto | Primer commit solo Markdown, revisión explícita del árbol Git |

## Pendientes que se resolverán con validación, no con nuevas discusiones de arquitectura

- Fijar fixtures y tolerancias por MD.
- Medir memoria y tiempos reales.
- Confirmar carga segura del estado SARIMA.
- Relacionar dataset Kaggle con digests de artefactos.
- Determinar si habrá fotos reales con fuente legal; **su ausencia no bloquea la demo**.

La implementación no comenzará por la mera existencia de este documento; requerirá una instrucción separada del usuario.

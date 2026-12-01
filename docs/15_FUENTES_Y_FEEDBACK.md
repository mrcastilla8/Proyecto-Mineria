# Fuentes de planificación y feedback

## Documentos originales analizados antes de consolidación

- `CRISPDM_FASE6_AUDITORIA_PREIMPLEMENTACION.md` — auditoría Codex del 30-11-2026: dataset Kaggle, inventario ZIP, métricas, riesgos y estado «LISTO CON OBSERVACIONES».
- `Auditoria_Artefactos_HM_Implementacion.md` — inventario técnico de los cuatro ZIP de modelos.
- `PLAN_MAESTRO_IMPLEMENTACION_HM_FASHION_INTELLIGENCE.md` — propuesta anterior de arquitectura, API y diseño.
- `WIREFRAMES_DETALLADOS_HM_FASHION_INTELLIGENCE_V1.md` — propuesta de seis pantallas anterior a decisiones finales.
- `Transcripcion_Profesor_Lezama_Feedback_HM.md` — sugerencia de mostrar resultados mediante dashboard, aplicación o **híbrido** con entrada de datos y dashboard.
- Notebooks MD1–MD4 y ZIP de modelos/evidencias, conservados fuera del repositorio público.

Estos documentos anteriores **no se suben** como parte del primer commit porque algunos contienen decisiones luego modificadas; la especificación **vigente** está en este repositorio. Cuando se necesite reabrir la auditoría completa, recuperar el original desde la ubicación privada autorizada.

## Interpretación correcta del profesor

El profesor pidió empezar a decidir **cómo mostrar resultados**, proponiendo tres opciones posibles: dashboard, aplicación y un híbrido de entrada de datos + visualización. **No exigió** frontend/backend separados, autenticación, nube ni un módulo de Metodología. La elección de Next.js + FastAPI y despliegue local es del equipo.

## Decisiones posteriores del equipo que prevalecen

1. Una solución híbrida pero **guiada por el equipo expositor**, no creada para un hipotético uso continuo del profesor.
2. **Cinco pantallas**. Se eliminó la sección de Metodología; CRISP-DM permanece en la documentación.
3. Gráficos lo más interactivos posible **cuando** permitan explorar o comprobar resultados; no por decoración.
4. Nada de funciones administrativas, compras ni métricas inventadas.
5. MD4 no requiere evaluación humana para demo; sí límites claros de las tasas automáticas.

## Fuente primaria de la evidencia científica

La autoridad sobre métricas es el ZIP de evidencia más el notebook correspondiente, no una maqueta HTML ni un resumen verbal. Si existe una diferencia entre este documento y esos archivos, revisar fuentes y registrar decisión antes de cambiar cifras en producción.

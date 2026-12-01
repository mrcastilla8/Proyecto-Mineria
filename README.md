# H&M Fashion Intelligence

**Grupo 2 · Proyecto académico de Minería de Datos · CRISP-DM (fase 6: Despliegue)**

Repositorio de **especificación documental** para una futura aplicación local que muestra y evalúa cuatro resultados de minería de datos sobre el dataset histórico H&M Personalized Fashion Recommendations. Este prototipo es académico e independiente; no representa un producto oficial de H&M.

## Estado

**Documentación aprobada como punto de partida; aplicación no implementada.** Este primer commit debe contener exclusivamente Markdown. No hay backend, frontend, scripts, modelos, datasets ni infraestructura en ejecución.

## Producto que se diseñó

- **Inicio:** panorama del conjunto de datos y acceso a cuatro demostraciones.
- **MD1 — Segmentación:** asignación de un perfil RFM mediante K-Means y comparación de segmentos.
- **MD2 — Asociación:** consulta de reglas sobre *tipos de producto*, no sobre SKU.
- **MD3 — Pronóstico:** predicción histórica a siete días mediante el modelo seleccionado por validación y evaluación temporal diferenciada.
- **MD4 — Similitud:** búsqueda de prendas existentes y vecinos textuales utilizando representaciones persistidas de Sentence-BERT.

Cada módulo tendrá una **Demostración** clara y una **Evaluación** accesible, sin saturar la pantalla principal. **No habrá sección independiente de Metodología en la navegación.** La metodología se documenta aquí y se menciona contextualmente donde sea pertinente.

## Arquitectura objetivo (aún no desarrollada)

| Capa | Decisión |
|---|---|
| Ejecución | Local, Windows, sin nube obligatoria |
| Interfaz | Next.js + TypeScript + Tailwind CSS + shadcn/ui |
| Gráficos | Apache ECharts; solo interacciones que ayuden a interpretar |
| API | FastAPI + Pydantic |
| Artefactos | NPZ/NPY, tablas de reglas, estados de series temporales, evidencia CSV/JSON/PNG |
| Preparación | Fuera de peticiones de API; precomputar índices/vistas ligeras |
| Equipo objetivo | i5-12500H, 8 GB RAM, RTX 3050 Laptop 4 GB; no depender de GPU |

## Guía documental

| Archivo | Propósito |
|---|---|
| `AGENTS.md` | Reglas para Codex y demás agentes |
| `docs/00_INDICE_Y_PRECEDENCIA.md` | Orden y alcance de la documentación |
| `docs/01_PRODUCTO_Y_ALCANCE.md` | Requisitos, casos de uso y exclusiones |
| `docs/02_MODELOS_Y_RIGOR.md` | Modelos MD1–MD4, resultados, límites metodológicos |
| `docs/03_DATOS_Y_ARTEFACTOS.md` | Fuentes privadas, inventario, trazabilidad y preparación |
| `docs/04_ARQUITECTURA_LOCAL.md` | Diseño técnico objetivo y límites de recursos |
| `docs/05_SISTEMA_VISUAL.md` | Identidad visual, accesibilidad, jerarquía |
| `docs/06_PANTALLAS_Y_FLUJOS.md` | Wireframes funcionales definitivos de cinco pantallas |
| `docs/07_GRAFICOS_INTERACTIVOS.md` | Interacciones analíticas útiles y prohibiciones |
| `docs/08_CONTRATOS_API_PRELIMINARES.md` | Interfaces propuestas, sin implementación |
| `docs/09_CRISPDM_FASE6.md` | Despliegue, monitoreo, informe y revisión |
| `docs/10_PRUEBAS_Y_ACEPTACION.md` | Pruebas de paridad, visuales y rendimiento |
| `docs/11_HOJA_DE_RUTA.md` | Orden de trabajo posterior, sin ejecutarlo ahora |
| `docs/12_GUION_EXPOSICION.md` | Recorrido previsto para la presentación |
| `docs/13_RIESGOS_Y_DECISIONES.md` | Registro de decisiones y asuntos a verificar |
| `docs/14_MATRIZ_DE_EVIDENCIAS.md` | Fuente y destino de cada resultado visual |
| `docs/15_FUENTES_Y_FEEDBACK.md` | Inventario de documentos previos y resumen del feedback |
| `docs/16_PLAN_TRABAJO_PARALELO_EQUIPO.md` | Reparto futuro del trabajo en cinco verticales; no autoriza implementación |
| `docs/17_MATRIZ_ISSUES.md` | Seguimiento de las 25 issues de planificación |

## Política de datos

El repositorio es público. Los cuatro Parquet privados de Kaggle, los ZIP de modelos y los ZIP de evidencias **no se publican**. Tampoco se incluyen identificadores individuales de clientes, secretos, fotos de procedencia desconocida ni resultados de inferencia inventados. Véase `docs/03_DATOS_Y_ARTEFACTOS.md`.

## Cómo interpretar los resultados

Las métricas de MD1–MD4 no son intercambiables. En MD3 se distingue la validación que eligió el modelo del test retrospectivo; en MD4, la semejanza textual automática no equivale a valoración humana; en MD2, la coocurrencia no es causalidad. La futura aplicación deberá mostrar estas precisiones sin sobrecargar el recorrido principal.

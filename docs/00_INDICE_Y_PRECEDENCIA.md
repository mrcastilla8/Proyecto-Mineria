# Índice, estado y precedencia

**Versión documental:** 1.0 · **Fecha:** 30-11-2026 · **Estado:** especificación de preimplementación, sin código.

## Documento rector

Este conjunto consolida el plan de implementación y los wireframes antes redactados, aplicando **las decisiones posteriores del equipo**: cinco pantallas (sin Metodología independiente), aplicación local y gráficos interactivos cuando el beneficio sea claro. Ante contradicciones con documentos históricos, **prevalecen estos archivos**.

## Orden de lectura para Codex

1. `AGENTS.md`: restricciones para la tarea activa.
2. `01_PRODUCTO_Y_ALCANCE.md` y `02_MODELOS_Y_RIGOR.md`: qué problema se resuelve y qué no se puede afirmar.
3. `03_DATOS_Y_ARTEFACTOS.md` y `04_ARQUITECTURA_LOCAL.md`: entradas, límites y arquitectura.
4. `05_SISTEMA_VISUAL.md`, `06_PANTALLAS_Y_FLUJOS.md`, `07_GRAFICOS_INTERACTIVOS.md`: experiencia de exposición.
5. `08_CONTRATOS_API_PRELIMINARES.md` y `10_PRUEBAS_Y_ACEPTACION.md`: interfaces y validación de futuras entregas.
6. `09_CRISPDM_FASE6.md`, `11_HOJA_DE_RUTA.md`, `12_GUION_EXPOSICION.md`: planificación y presentación.
7. `13_RIESGOS_Y_DECISIONES.md`, `14_MATRIZ_DE_EVIDENCIAS.md`, `15_FUENTES_Y_FEEDBACK.md`: trazabilidad.
8. `16_PLAN_TRABAJO_PARALELO_EQUIPO.md` y `17_MATRIZ_ISSUES.md`: reparto futuro e issues de planificación. Su publicación no autoriza implementación.

## Estados de especificación

- **Cerrado:** objetivo de la demo, cinco secciones, Next.js + FastAPI local, interfaz oscura sobria, ausencia de autenticación y comercio electrónico, distinción de evaluación científica.
- **Preliminar:** nombres/rutas de los endpoints, layout fino, tiempos de respuesta, índices compactos.
- **Pendiente de comprobación en implementación:** paridad exacta MD1, deserialización segura del refit SARIMA, alineación de los vectores MD4, rendimiento de 8 GB, origen autorizado de fotografías.

Este repositorio es **documental por ahora**. Un documento que especifique un endpoint, layout, script o carpeta no implica que ese elemento ya exista.

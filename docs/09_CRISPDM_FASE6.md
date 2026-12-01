# CRISP-DM — fase 6: despliegue académico

El despliegue significa convertir modelos evaluados en una **solución utilizable, reproducible y mantenible**, no solo subir una interfaz. La modalidad elegida es **local en Windows** y el destinatario de la demostración es el equipo expositor; el docente no necesita operar el sistema por su cuenta.

## 6.1 Planificar el despliegue

- Entregables previstos: arquitectura local, inventario de artefactos, casos de demostración, límites de privacidad, contratos API, procedimiento de arranque/parada y respaldo.
- Separación formal entre entrenamiento/evaluación y consumo de artefactos congelados.
- La aplicación permite cuatro inferencias/consultas reales y muestra evidencia correspondiente.

## 6.2 Planificar monitoreo y mantenimiento

- Métricas operativas mínimas: readiness por módulo, error por endpoint, latencia y RSS del backend, integridad de artefactos al iniciar, versiones/digests visibles en diagnóstico no intrusivo.
- Alertas/manuales para modelo no cargado, índice incongruente, fechas inválidas o datos corruptos.
- Actualizaciones de modelos **no automáticas**: requieren nuevo ZIP, hashes, verificación de paridad y nueva evaluación de regresión.
- Sin capturar identificadores individuales de clientes en logs ni enviar telemetría a servicios externos obligatorios.

## 6.3 Elaborar informe final

Evidenciar: objetivo, origen de datos, modelo y versión, selección basada en evaluación, capturas de demostración, pruebas de paridad, rendimiento y límites por MD. Separar inequívocamente lo que está **implementado**, **validado** y **pendiente**.

## 6.4 Revisar proyecto

La revisión evaluará cobertura de los cuatro objetivos, funcionamiento de cinco pantallas, correspondencia de resultados con notebooks, claridad de los gráficos, exactitud de etiquetas, uso de memoria y viabilidad de una exposición offline.

## Criterios de honestidad metodológica

- MD1: estabilidad y calidad de clúster no prueban mejora de una campaña.
- MD2: reglas por categoría no son causalidad ni recomendación SKU.
- MD3: test retrospectivo no equivale a una evaluación independiente nueva.
- MD4: métricas automáticas no equivalen a preferencia humana.
- No es necesario implementar una pestaña o ruta de Metodología para demostrar CRISP-DM: los documentos, logs y evidencias sustentan la fase.

## Estado hoy

**Plataforma compartida implementada en PR**, con health, medición local y pruebas Windows. Véase `22_ESTADO_OPERATIVO.md` para evidencia y bloqueos. Paridad de los cuatro módulos, monitoreo con modelos cargados, ensayo integral y revisión final siguen pendientes. La fase 6 no está terminada.

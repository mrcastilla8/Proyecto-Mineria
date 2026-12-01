# Producto, alcance y casos de uso

## Propósito

**H&M Fashion Intelligence** es una aplicación híbrida local para demostrar modelos reales de minería de datos y explicar de forma compacta las evidencias de evaluación. El equipo controla la exposición; el profesor observa y cuestiona las decisiones. **No** se diseña para que el profesor opere libremente un sistema complejo.

## Audiencia y objetivo de comunicación

La exposición debe contestar, para cada MD: **qué pregunta resuelve**, **qué entrada utiliza**, **qué resultado produce** y **qué evidencia respalda su selección/uso**. La función principal y una métrica significativa deben ser identificables sin desplazar toda la página.

## Alcance funcional: exactamente cinco secciones

| Sección | Pregunta visible | Acción principal | Evidencia indispensable |
|---|---|---|---|
| Inicio | ¿Qué se investigó? | Abrir el siguiente MD | Cobertura del dataset y cuatro propósitos |
| MD1 Segmentación | ¿Qué segmento corresponde a este perfil RFM? | Clasificar perfil de ejemplo | Silhouette y estabilidad; comparar PAM |
| MD2 Asociación | ¿Qué tipos de prenda coocurren? | Consultar categorías seleccionadas | Confianza/lift/soporte y persistencia test |
| MD3 Pronóstico | ¿Cómo predice un volumen de registros diario histórico? | Ejecutar/consultar pronóstico de siete días | MAE validación y comparación; test etiquetado retrospectivo |
| MD4 Similitud | ¿Qué artículos del catálogo tienen descripciones similares? | Seleccionar artículo y consultar top 5 | Coseno y comparación automática de métodos |

Cada MD tiene pestañas o paneles locales **Demostración** y **Evaluación**. No se añaden otras rutas principales ni pestañas de Metodología.

## Comportamiento para exposición

- Un caso demostrativo fiable y precargado por módulo; alternativa A/B solo si tiene un contraste real relevante.
- Una acción principal visible, un resultado dominante y hasta dos gráficos secundarios útiles.
- Errores y estados vacíos honestos, nunca outputs simulados en la aplicación real.
- Controles mínimos; evitar ajustes avanzados, tours, carritos, dashboards administrativos y filtros que no se utilizarán.
- Interacción reproducible, accesible por teclado y legible en pantalla/proyector.

## Exclusiones explícitas

Autenticación, roles, usuarios reales, compras, pagos, pedidos, marketing automatizado, APIs externas obligatorias, predicción 2026 con datos entrenados hasta 2020, minería de reglas online, carga masiva de Parquet a cada solicitud, nuevo entrenamiento en la web, personalización de compradores desde MD4, evaluación humana obligatoria de MD4, sección Metodología, hosting necesario.

## Criterio de valor

La plataforma no busca simular operaciones comerciales completas. Su valor consiste en **usar artefactos reales y mostrar resultados defendibles** con una experiencia visual profesional, sin confundir métricas académicas con impacto comercial causal probado.

# Interactividad útil de gráficos y tablas

**Principio:** una interacción se añade únicamente si permite responder una pregunta analítica o verificar una cifra con menos esfuerzo que una imagen estática. No se implementan animaciones decorativas ni interactividad simulada.

## Matriz por módulo

| Módulo | Gráfico principal | Interacciones justificadas | Pregunta que resuelven | Exclusiones |
|---|---|---|---|---|
| Inicio | Sin gráfico obligatorio | Abrir uno de cuatro MD | ¿Qué vamos a demostrar? | Mini charts decorativos |
| MD1 | Barras comparativas RFM por segmento | Hover de mediana/unidad; selección segmento para enfatizar comparación | ¿En qué variable difieren? | Radar confuso y miles de puntos |
| MD2 | Regla dirigida + top 5 de reglas | Selección de regla; ordenar por soporte/confianza/lift; tooltip con partición | ¿Por qué es relevante esta asociación? | Grafo con 1,717 nodos, doble conteo de métricas |
| MD3 | Serie histórica y pronóstico a 7 días | Hover con fecha/real/pronóstico/error cuando existe; zoom **solo visual**; toggle de series de validación en panel de evaluación | ¿Cuándo y cuánto se equivoca? | Falso pronóstico actual o líneas de varias particiones mezcladas |
| MD4 | Tarjetas top 5 + barras de métricas por método | Seleccionar otro artículo; ordenar por similitud; comparar rankings existentes si fue validado | ¿Qué vecinos encuentra el modelo y cómo cambia el orden? | Cambiar encoder ficticiamente o mostrar foto no vinculada |

## Comportamiento transversal

- El tooltip debe incluir nombre de la métrica, unidad, periodo/partición si aplica y valor numérico exacto guardado.
- La selección tiene que actualizar vistas **conectadas a datos reales**; mostrar estado vacío cuando no hay reglas/coincidencias.
- Respetar el orden estable del catálogo y mostrar por qué desaparece un elemento (origen excluido, texto duplicado, filtro).
- Las series comparables comparten unidad; si tienen unidades distintas, usar facetas separadas, no doble eje arbitrario.
- Diferenciar 'rango visual cambiado' de 'modelo reentrenado'. Ajustar zoom no recalcula SARIMA.
- Mantener la accesibilidad: navegación por teclado, tabla alternativa para datos esenciales, colores no exclusivos.
- Evitar dependencias externas durante la exposición; ECharts usa los datos proporcionados por FastAPI.

## Regla editorial

Al preparar la demo, para cada interacción debe existir una frase de guion del tipo: **«al seleccionar X comprobamos Y»**. Si no se puede escribir una frase concreta, eliminar ese control.

## Datos de origen de los gráficos

Preferir CSV/JSON del ZIP de evidencias para recrear gráficos interactivos. Reusar PNG exportados solo si faltan datos tabulares equivalentes o si hacerlo nuevamente alteraría el protocolo. Al reconstruir, conservar definición, muestra, ventana y partición originales; no recalcular métricas con un universo distinto sin declararlo.

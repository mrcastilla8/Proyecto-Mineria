# Wireframes funcionales finales — cinco pantallas

**Estado:** especificación de UX, no interfaz ya implementada. **No existe sexta sección Metodología.** El expositor conduce un recorrido lineal y controla cuándo abrir la evaluación.

## Estructura común

**Sidebar:** Inicio, MD1 Segmentación, MD2 Asociación, MD3 Pronóstico, MD4 Similitud.

**Cada módulo**: encabezado con pregunta del objetivo; zona principal de entrada/salida; evidencia inmediata con una métrica breve; pestañas **Demostración** y **Evaluación**. No repetir pestaña Metodología. Los detalles metodológicos críticos se muestran como una anotación contextual breve y están desarrollados en la documentación externa.

### 1. Inicio `/`

**Pregunta:** ¿qué se modeló y qué puede demostrar el sistema?

- Cabecera editorial con nombre y propósito en 1–2 líneas.
- Hasta tres datos de contexto: **31,788,324 registros**, **1,371,980 clientes**, **105,542 artículos**. Fecha histórica 2018–2020, sin atribuir 31.8M a ventas monetarias.
- Cuatro tarjetas MD1–MD4, cada una con pregunta, algoritmo/artefacto representativo, una métrica o cobertura con fuente y acceso directo.
- Sin gráfica de relleno, sin score global y **sin línea de tiempo CRISP-DM dentro de la UI**.

**Acción de exposición:** explicar el producto y abrir MD1. **Zona dominante:** tarjetas de objetivos.

### 2. MD1 `/segmentacion`

**Pregunta:** ¿a qué segmento corresponde un perfil definido por recencia, frecuencia y agregado de `price`?

- Zona izquierda (~40%): selector Caso A/B precargado con fixtures verificadas; tres valores y acción 'Clasificar perfil'. Campos editables con validación simple, sin cliente real identificable.
- Zona derecha (~60%): segmento resultante, descripción precisa y distancia a centros **en espacio escalado**, sin convertir distancia en probabilidad.
- Gráfico principal: comparación de los perfiles de ambos segmentos en tres facetas RFM **con escalas separadas y unidades**; pasar el cursor indica medianas exactas.
- Resumen de evaluación: Silhouette 0.502, ARI inicializaciones 0.994, ARI remuestreo 0.980; en pestaña Evaluación mostrar comparación K-Means/PAM y sensibilidad de preparación.

**Acción de exposición:** clasificar Caso A y, opcionalmente, cambiar a Caso B para demostrar diferencia real. **No** graficar miles de clientes por defecto.

### 3. MD2 `/asociaciones`

**Pregunta:** ¿qué categorías aparecen juntas en las cestas cliente-día?

- Selector de 1–2 tipos del vocabulario real, con caso ejemplo precargado `Swimsuit + Swimwear bottom`.
- Resultado dominante: regla `antecedente → consecuente` con confianza, lift y soporte **de la partición explícitamente elegida**; mostrar test solo si esa regla tiene su comparación test registrada.
- Gráfico/tabla secundaria: máximo cinco reglas compatibles; selección de una regla actualiza sus métricas; no grafo masivo ni diagrama ornamental.
- Pestaña Evaluación: persistencia de 20/20 reglas congeladas, estabilidad Jaccard y sensibilidad de umbrales. Identificar evaluación incompleta **solo** para artículo individual, que está fuera del alcance de la aplicación.

**Acción de exposición:** mostrar una regla categórica real y explicar coocurrencia (no causalidad).

### 4. MD3 `/pronostico`

**Pregunta:** ¿qué pronóstico histórico hace SARIMA sobre el recuento de registros diarios y cómo se evaluó?

- Una gráfica grande domina la vista: histórico admisible + **siete fechas posteriores al 03/06/2020** del refit persistido; observaciones y pronóstico visualmente diferenciados.
- Control opcional útil: alternar rango visible del histórico; nunca cambiar el origen de entrenamiento o inventar predicción en otras fechas.
- Panel lateral compacto: modelo SARIMA(1,0,1)(0,1,1,7), horizonte 7 días, unidad, origen, baseline Naive, advertencia de test retrospectivo.
- Franja de evaluación: MAE de validación SARIMA 7,768.402, Naive 7,969.705 y ETS 8,074.413. La pestaña Evaluación contiene MAE/RMSE test **etiquetados retrospectivos**, ventanas guardadas, residuos y sensibilidad.
- No dibujar intervalos de predicción si el artefacto no permite calcularlos fielmente; no mezclar la curva del refit final con las 15 ventanas de validación.

**Acción de exposición:** consultar el pronóstico histórico, inspeccionar un valor/fecha en tooltip y abrir validación para justificar selección.

### 5. MD4 `/similitud`

**Pregunta:** ¿qué artículos existentes son textualmente similares a una prenda seleccionada?

- Buscador de catálogo con sugerencias preparadas; entrada por nombre o `article_id` (cadena de 10 caracteres) y selección de producto **existente**.
- Artículo origen con nombre real, tipo, color, descripción corta y tarjeta visual neutra si no hay fotografía autorizada.
- Cinco recomendaciones en tarjetas de catálogo sobrias: nombre/tipo/categoría, `article_id`, **coseno real**, orden y metadatos. Evitar repetición de texto origen; desempate estable.
- Pestaña Evaluación: comparar SBERT/LSA/TF-IDF en tasa automática de mismo tipo @5 y otras métricas realmente exportadas. El cambio de motor solo estará disponible después de probar carga/performance; no mostrar un toggle vacío.
- No mostrar recomendaciones personalizadas a cliente ni fotos equivocadas asociadas a IDs.

**Acción de exposición:** elegir un ejemplo verificado y explicar cinco vecinos reales y sus puntajes. Si hay imágenes, atribuir licencia/fuente e identidad exacta.

## Reglas de tiempo y foco

El contenido necesario para entender el resultado debe caber en la primera pantalla de un proyector típico; cuando existan gráficos adicionales, quedan en Evaluación. Los casos precargados no deben inventarse: antes del lanzamiento se congelan fixtures verificadas contra notebook/artefacto. La transición al siguiente MD debe requerir un solo clic en el sidebar.

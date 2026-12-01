# Plan futuro de pruebas y criterios de aceptación

**Este es un plan, no una ejecución.** Las métricas publicadas provienen de los notebooks y sus ZIP, no de FastAPI ni Next.js.

## Aceptación técnica transversal

1. Arranque local de frontend + backend sin depender de Internet, luego de descargar las dependencias en la preparación.
2. Registro de versiones/digests de archivos y verificación de consistencia con los artefactos utilizados.
3. Endpoint de salud que distingue preparado/no disponible, sin simular servicios activos.
4. Una inferencia/consulta real por MD reproducible con fixture del notebook y tolerancias documentadas.
5. Recursos compatibles con 8 GB RAM: medir p50/p95, tiempo de arranque y RSS en i5-12500H; no fijar umbrales de latencia arbitrarios sin línea base.
6. Cero carga de 31.8 M registros dentro de un request.
7. Accesibilidad básica y legibilidad en resolución 1366×768/proyector; teclado/contrastes/unidades.
8. Inspección de repositorio sin Parquet, ZIP privados, IDs de clientes ni credenciales.

## Paridad por módulo

| MD | Prueba requerida | Resultado esperable |
|---|---|---|
| MD1 | Fila RFM fixture → transformación NPZ → cluster | Etiqueta y distancia compatibles con notebook, documentando permutación de etiquetas si aplica |
| MD2 | Antecedente congelado → regla/cifras | Antecedente, consecuente y métricas coinciden con CSV exportado; sin inferir artículo |
| MD3 | Deserialización aislada de SARIMA procedente → forecast 7 días | Valores dentro de tolerancia de referencia; historial solo hasta cutoff 2020-06-03; no test en entrenamiento |
| MD4 | ID con ceros → mapping → top-k | Misma alineación artículo/fila/texto y ranking/score esperado; origen excluido; empates estables |

## Verificación de evaluación

- Todos los gráficos deben identificar **qué conjunto y periodo** representan.
- MD1: K-Means/PAM, silueta y estabilidad con fuente.
- MD2: regla en desarrollo frente a test (cuando exista), 20 reglas congeladas, sin extrapolar a 1,717 reglas.
- MD3: tabla separada de validación y test retrospectivo; origen del refit no coincide necesariamente con los orígenes evaluados.
- MD4: tasa automática del mismo tipo y cobertura, sin etiquetarla precisión humana.

## Revisión de demostración

El equipo ejecutará un recorrido con casos precargados de cada MD, sin preparación manual improvisada. Los casos deben ser reproducibles, cortos y presentar al menos una interacción analíticamente útil. Cada módulo será evaluado por: **entrada**, **salida correcta**, **interpretación**, **evidencia** y **limitación expresada**.

## No criterios

No exigimos benchmark contra nube, grandes concurrencias, autenticación, sistema de compras, evaluación humana de MD4 ni fotografía real como condición de aprobación de la demo.

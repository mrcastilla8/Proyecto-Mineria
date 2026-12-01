# Recorrido de exposición — propuesta

**Premisa:** el equipo utiliza la aplicación; el profesor **observa**. No hacen falta controles para un usuario externo que nunca interactuará directamente.

| Paso | Duración objetivo* | Acción del equipo | Mensaje de cierre |
|---|---:|---|---|
| Inicio | 30 s | Introducir dataset histórico y cuatro objetivos | Demostraremos artefactos persistidos y sus evaluaciones |
| MD1 | 60–75 s | Cargar perfil RFM y clasificar | Dos segmentos interpretables, K-Means preferido por silueta/estabilidad |
| MD2 | 60–75 s | Elegir cesta categórica y abrir regla | Coocurrencia por tipo, no causalidad ni SKU |
| MD3 | 75–90 s | Ejecutar pronóstico histórico y ver validación | SARIMA seleccionado por MAE de validación; test retrospectivo |
| MD4 | 60–90 s | Elegir artículo y obtener cinco vecinos | Similitud textual real, no personalización; evaluación automática |
| Cierre verbal | 20–30 s | Resumir CRISP-DM fase 6 **sin navegar a pantalla extra** | Reutilización verificable y límites declarados |

\*Tiempos orientativos para ensayar, no un compromiso de duración. Reservar margen para preguntas del profesor.

## Preparación previa a la clase

- Arrancar backend y frontend en Windows, comprobar readiness y resultados de fixtures.
- Usar escala de pantalla legible y cerrar editores/notebooks pesados para liberar RAM.
- Los casos A/B y artículos deben provenir de los datasets y artefactos verificables.
- Tener a mano ZIP de evidencias para mostrar métricas extra si se solicita; no abrirlos manualmente durante el recorrido principal.
- Responder preguntas sobre metodología desde la documentación externa, sin pantalla de Metodología.

## Narrativa segura

Hablar de **registros** donde el target sea un conteo, **tipos de producto** cuando la asociación sea categórica, **similitud coseno** cuando el score no sea probabilidad y **resultados históricos** cuando la serie termina en 2020.

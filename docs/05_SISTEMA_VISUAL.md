# Sistema visual y principios de interfaz

## Dirección de arte

**Fashion intelligence premium**: estética editorial de moda aplicada a un sistema analítico. Elegante, sobria, precisa y legible. El aspecto visual **no** debe ocultar unidades, fuentes, modelos, periodos ni particiones de evaluación.

## Tokens propuestos

| Elemento | Valor | Uso |
|---|---|---|
| Fondo | `#0B0E13` | Carbono oscuro |
| Superficie | `#151A22` | Cards y paneles |
| Superficie elevada | `#1D2430` | Formularios / foco |
| Divisores | `#303946` | Separación suave |
| Texto principal | `#F4F1EA` | Titulares y resultados |
| Texto secundario | `#A8B0BD` | Unidades, fecha, ayudas |
| Acento | `#C9AA7D` | Acción primaria y selección |
| Positivo | `#69C5AD` | Confirmación técnica |
| Advertencia | `#E4BC70` | Limitaciones metodológicas |
| Error | `#E58D90` | Fallos/entradas incorrectas |

No usar degradados brillantes, neón, animaciones de gráficos que alteren la lectura ni tarjetas decorativas vacías. Las fotografías no son requisito porque faltan en las fuentes auditadas.

## Tipografía y legibilidad

- Sans moderna (Inter/Geist o equivalente) para datos, controles y navegación; serif editorial solo en una cabecera significativa si no reduce legibilidad.
- Título de pantalla 30–40 px, encabezados secundarios 20–26 px, cuerpo 14–16 px, KPI 24–32 px; en proyector priorizar 16 px para anotaciones esenciales.
- Asegurar contraste, foco visible, etiquetas ligadas a campos, accesibilidad por teclado, `prefers-reduced-motion`, leyendas y unidades.
- Cantidades con separadores consistentes y cifras significativas razonables, evitando precisión ornamental.

## Composición

- Objetivo de diseño: **1440×900** y demostración legible a **1366×768**.
- Sidebar compacta **~216–240 px** con cinco elementos solamente: Inicio, Segmentación, Asociación, Pronóstico, Similitud.
- Cabecera breve con contexto de sección y estado de API discreto (no un panel técnico persistente).
- Contenido con respiración amplia, tarjetas de tamaño proporcional a importancia analítica, separación clara entre **acción → resultado → evidencia**.
- **Una acción principal, un resultado protagonista y hasta dos visuales secundarios por pantalla.** Si hay más material científico, acceder a la pestaña Evaluación dentro del módulo.
- Sin scroll horizontal de toda la página; tablas anchas únicamente en contenedores responsivos.

## Etiquetas científicas

- MD1: 'Valor agregado de price', no 'Ingresos en S/'.
- MD2: 'Confianza', 'Lift', 'Soporte' y 'Cesta cliente-día'; no 'Probabilidad de compra' ni 'Pedido'.
- MD3: 'Registros diarios', 'Ventana de validación', 'Test retrospectivo', 'Origen 03/06/2020'.
- MD4: 'Similitud coseno' y 'Vecinos por texto', no 'Probabilidad' ni 'Te gustará'.

## Cero elementos sin propósito

No introducir widgets informativos que jamás se usarán en la exposición: búsquedas globales, notificaciones, opciones de cuenta, personalización de dashboard, temas cambiantes, sliders arbitrarios o filtros excesivos. Una transición solo se acepta si mantiene contexto y reduce confusión.

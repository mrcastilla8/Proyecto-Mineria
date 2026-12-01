# Arquitectura local objetivo (sin implementación)

## Decisiones cerradas

Una única aplicación web **local** con Next.js/TypeScript y API FastAPI/Python. Los notebooks entrenan y evalúan **fuera** del runtime. El frontend consulta artefactos compactos a través de endpoints tipados; sin base de datos transaccional ni nube necesaria.

| Elemento | Requisito |
|---|---|
| Frontend | Next.js App Router, TypeScript, Tailwind, shadcn/ui, Lucide y Motion discreto |
| Visualizaciones | Apache ECharts interactivo, tablas compactas y accesibles |
| API | FastAPI + Pydantic, contratos versionados `api/v1` |
| Servidores | Navegador en `localhost:3000`; API en `127.0.0.1:8000` |
| Conectividad | Usar proxy/rewrite local; no depender de SaaS para que la demo opere |
| Runtime | Modelos ya persistidos y datos derivados compactos |
| Inicio/parada FUTUROS | Procedimiento PowerShell reproducible, sin Docker obligatorio |

## Componentes lógicos futuros

- **Presentación:** navegación entre cinco pantallas; casos demo; evaluación e interpretación.
- **API de consulta:** validación, errores explícitos, entrega de modelos activos y resultados.
- **MD1:** escala y centros desde NPZ con NumPy.
- **MD2:** búsqueda y filtro del ruleset de categorías.
- **MD3:** una instancia del modelo final SARIMA (tras validación de seguridad/compatibilidad), más evidencia temporal precalculada.
- **MD4:** búsqueda de catálogo y cómputo coseno top-k con matriz SBERT persistida y mapeo de textos.
- **Evidencias:** CSV/JSON convertidos a agregados apropiados; PNG únicamente cuando no haya tabla para un gráfico interactivo fiel.

## Requisitos de recursos

Hardware objetivo: **Intel Core i5-12500H, 8 GB RAM utilizables ~7.63 GB, RTX 3050 Laptop GPU 4 GB**. La GPU no será requisito para consultas sobre embeddings ya calculados.

- Un solo proceso FastAPI en modo demostración; limitar concurrencia y memoria.
- No cargar los tres métodos MD4 simultáneamente sin medición; preferir SBERT matriz precalculada.
- No cargar los 31.8 millones de registros en cada request; usar índices y vistas offline.
- MD3 no debe reentrenar ni ejecutar refits en peticiones.
- Mantener los procesos de desarrollo bajo control para no sobrepasar 8 GB.
- Medir latencia p50/p95, memoria RSS, tiempo de arranque y recuperación ante fallos en el equipo real antes de la exposición; ningún umbral numérico es rendimiento ya demostrado.

## Seguridad

API y frontend deben escuchar solo en loopback de forma predeterminada; no habilitar acceso por LAN, túneles o despliegue público sin autorización nueva. Al trabajar con estados `.pkl`/`.joblib`, confirmar procedencia, dependencias y aislamiento antes de deserializar. Nunca permitir subida de modelos arbitrarios desde la interfaz.

## Portabilidad futura

El diseño puede mantenerse compatible con Render/Cloud Run a futuro, pero **no** se considera requisito del proyecto actual y no autoriza despliegues. La implementación local es la única modalidad aprobada por ahora.

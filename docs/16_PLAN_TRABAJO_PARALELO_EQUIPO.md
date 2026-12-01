# División de trabajo y paralelización — H&M Fashion Intelligence

**Estado:** planificación e issues publicadas; hoja de ruta futura. Esta tarea autoriza solo issues e incorporación documental. No autoriza iniciar implementación ni transferencia de datos privados.

## Objetivo del reparto

Maximizar trabajo simultáneo del equipo de 5 integrantes sin separar artificialmente backend/frontend de cada objetivo. Cuatro integrantes son responsables de un **vertical slice completo** y el coordinador de la plataforma transversal. Cada módulo debe demostrar inferencia real, evidencia y límites del modelo.

## Responsables y límites

| Integrante | Área principal | Trabajo adicional | Directorios futuros bajo su responsabilidad |
|---|---|---|---|
| Castilla / mrcastilla8 | Arquitectura, contratos, monorepo, sistema visual y CI | Integración y demo | `backend/app/core/`, `backend/app/main.py`, `frontend/src/components/shared/`, `frontend/src/lib/`, `frontend/src/app/layout.tsx`, infraestructura y configuración |
| Vera (`LeonardoVera`, invitación pendiente) | MD3 — pronóstico SARIMA | Paridad temporal, compatibilidad del refit | `backend/app/modules/md3/`, `frontend/src/features/md3/`, `frontend/src/app/pronostico/`, pruebas MD3 |
| Poma (`GabrielPGu`, invitación pendiente) | MD4 — similitud textual de catálogo | Alineación article_id/embeddings, búsqueda | `backend/app/modules/md4/`, `frontend/src/features/md4/`, `frontend/src/app/similitud/`, pruebas MD4 |
| Aldana (`davidAC322`, invitación pendiente) | MD1 — segmentación K-Means | RFM offline y fixtures | `backend/app/modules/md1/`, `frontend/src/features/md1/`, `frontend/src/app/segmentacion/`, pruebas MD1 |
| Brickzon (`MarcosBasualdoAle`, invitación pendiente) | MD2 — reglas categóricas | Pantalla Inicio | `backend/app/modules/md2/`, `frontend/src/features/md2/`, `frontend/src/app/asociaciones/`, `frontend/src/features/home/`, `frontend/src/app/page.tsx`, pruebas MD2/Home |

Las rutas son **propuestas para la futura implementación**; el repositorio solo contiene documentación en este momento. El responsable de plataforma es dueño de configuración y componentes compartidos. Cada módulo es dueño de su servicio, UI, fixture, pruebas y documentación técnica.

## Modelo operativo

- **Cuando el usuario autorice la implementación, cinco personas podrán trabajar desde el primer día:** Castilla congela contratos y los cuatro responsables auditan artefactos/datos de su módulo; nadie espera por frontend/backend completo para empezar a validar sus datos y pruebas.
- **Vertical slices:** quien implementa MD1–MD4 incluye API, visualización, pruebas de paridad, evaluación y explicación académica. Evita transferencias entre equipos frontend/backend.
- **Contrato temprano:** [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1) acuerda nombres de endpoints, schemas, errores y procedencia; los adaptadores por módulo pueden avanzar autónomos y los tipos se incorporan al shell cuando esté disponible.
- **No editar archivos comunes en paralelo:** cualquier cambio a `backend/app/main.py`, `frontend/src/app/layout.tsx`, dependencias o configuración global requiere revisión/coordinación con Castilla.
- **PR pequeños:** preferentemente un PR por issue; cuando una issue se subdivida, vincular sus PR a la issue. Integración progresiva, no cinco ramas enormes al final.
- **El mentor/docente no usará el sistema operativamente:** la UX se limita a cinco pantallas para una exposición guiada por el equipo. No añadir administración, login o configuración decorativa.

## Orden que permite mayor simultaneidad

| Ola | Castilla | Vera | Poma | Aldana | Brickzon |
|---|---|---|---|---|---|
| 0 — Inicio paralelo | [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1) contratos | [MD3-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/6) carga segura | [MD4-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/11) alineación | [MD1-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/16) RFM/fixtures | [MD2-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/21) ruleset |
| 1 — Bases e inferencia | [PLAT-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/2) skeleton | [MD3-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/7) paridad | [MD4-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/13) coseno top-k | [MD1-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/17) NPZ/paridad | [MD2-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/22) API reglas |
| 2 — Servicios y UI base | [PLAT-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/3) shell | [MD3-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/8) API | [MD4-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/12) búsqueda | [MD1-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/18) API | [MD2-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/23) interfaz |
| 3 — Experiencia | [PLAT-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/4) cliente/charts | [MD3-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/9) pantalla | [MD4-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/14) pantalla | [MD1-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/19) pantalla | [MD2-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/24) evaluación |
| 4 — Cierre gradual | [PLAT-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/5) integración | [MD3-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/10) evaluación | [MD4-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/15) evaluación | [MD1-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/20) evaluación | [HOME-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/25) portada |

Las olas son una **guía de trabajo disponible**, no fases de bloqueo rígidas ni promesas de plazo: se pueden adelantar componentes independientes en ramas propias. Depende de las issues, no de un calendario arbitrario.

## Revisión cruzada de PR (sin centralizarlo todo en Castilla)

| Autor | Revisor principal recomendado | Revisión adicional de Castilla |
|---|---|---|
| Vera (MD3) | Brickzon | Solo contratos compartidos, integridad final y riesgo científico alto |
| Poma (MD4) | Aldana | Solo contratos compartidos y coordinación de índices/catálogo |
| Aldana (MD1) | Poma | Solo contratos compartidos, privacidad y rendimiento del RFM |
| Brickzon (MD2 + Inicio) | Vera | Solo cambios en shell compartido e integración |
| Castilla (PLAT) | Uno de los cuatro disponible, distinto por PR | No autoaprobar cambios propios |

Los revisores validan requisitos y comportamiento del dominio, no se transfieren la autoría ni deben detener todo el trabajo del equipo. Una aprobación humana de código se realizará cuando se empiece a implementar; publicar issues no constituye aprobación de merges.

## Contratos compartidos críticos

- `docs/08_CONTRATOS_API_PRELIMINARES.md` contiene las 15 operaciones planeadas; congelar y versionar el contrato antes de integrar, no inventar rutas divergentes.
- Cualquier métrica va acompañada de origen, unidad y partición (desarrollo/validación/test); no extrapolar cobertura.
- MD1: tres entradas RFM exactas, distancias en espacio escalado, K-Means k=2; pruebas contra fixtures.
- MD2: 1,717 reglas categóricas `product_type_name`, no recomendación por SKU, no minar por request.
- MD3: SARIMA histórico con cutoff 03/06/2020, horizonte 7 días; test retrospectivo, no pronósticos actuales.
- MD4: SBERT precomputado, coseno top-5, `article_id` como string 10 chars; no imágenes inventadas ni evaluación humana obligatoria.
- Hardware: Windows i5-12500H, 8 GB RAM, RTX 3050 4 GB. No cargar 31.8M transacciones para una petición, no entrenar en el servidor.

## Gobernanza y aceptación

- Una issue pertenece a un responsable principal. Revisar PR entre compañeros: **Marco revisa integraciones comunes**, y, para las verticales, procurar revisión cruzada entre MD sin reemplazar la responsabilidad del autor.
- Usar ramas `trabajo/<alias>/<id-en-minuscula>-descripcion` y commits en español; PR hacia `master`.
- Criterios para merge futuro: paridad reproducible, tests por módulo, revisión de documentación, ausencia de datos privados, interfaz útil y rendimiento razonable; sin bypass por urgencia.
- Solicitudes de cambios al diseño o algoritmos se documentan en issue; no modificar silenciosamente el enfoque elegido.
- La publicación de este plan y de issues **no autoriza comenzar a implementar**. Ese paso requiere una orden posterior del usuario.

## Identidades de GitHub y asignación

Cuentas verificadas en `Labs-Mineria`: `mrcastilla8` (Castilla), `LeonardoVera` (Vera), `GabrielPGu` (Poma), `davidAC322` (Aldana) y `MarcosBasualdoAle` (Brickzon). Se enviaron invitaciones de escritura para las cuatro cuentas de integrantes; quedan pendientes de aceptación. Hasta que acepten y GitHub confirme permisos asignables, las issues de esos responsables conservan etiquetas y nombre, sin asignación individual. No modificar permisos más allá de las invitaciones autorizadas.

## Matriz de issues


| ID | Responsable | Prioridad | Tipo | Dependencias |
|---|---|---|---|---|
| [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1) | Coordinador (mrcastilla8) | P0 | arquitectura | Ninguna |
| [PLAT-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/2) | Coordinador (mrcastilla8) | P0 | plataforma | [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1) |
| [PLAT-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/3) | Coordinador (mrcastilla8) | P1 | frontend | [PLAT-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/2) |
| [PLAT-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/4) | Coordinador (mrcastilla8) | P1 | integracion | [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1), [PLAT-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/2) |
| [PLAT-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/5) | Coordinador (mrcastilla8) | P1 | integracion | [PLAT-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/2), [PLAT-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/3), [PLAT-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/4), [MD1-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/20), [MD2-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/24), [MD3-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/10), [MD4-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/15), [HOME-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/25) |
| [MD3-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/6) | Vera | P0 | datos | Ninguna |
| [MD3-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/7) | Vera | P0 | pruebas | [MD3-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/6) |
| [MD3-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/8) | Vera | P1 | backend | [MD3-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/7), [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1) |
| [MD3-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/9) | Vera | P1 | frontend | [MD3-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/8), [PLAT-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/3) |
| [MD3-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/10) | Vera | P1 | pruebas | [MD3-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/8), [MD3-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/9) |
| [MD4-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/11) | Poma | P0 | datos | Ninguna |
| [MD4-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/12) | Poma | P1 | backend | [MD4-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/11), [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1) |
| [MD4-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/13) | Poma | P0 | backend | [MD4-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/11), [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1) |
| [MD4-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/14) | Poma | P1 | frontend | [MD4-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/12), [MD4-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/13), [PLAT-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/3) |
| [MD4-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/15) | Poma | P1 | pruebas | [MD4-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/13), [MD4-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/14) |
| [MD1-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/16) | Aldana | P0 | datos | Ninguna |
| [MD1-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/17) | Aldana | P0 | backend | [MD1-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/16) |
| [MD1-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/18) | Aldana | P1 | backend | [MD1-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/17), [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1) |
| [MD1-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/19) | Aldana | P1 | frontend | [MD1-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/18), [PLAT-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/3) |
| [MD1-05](https://github.com/mrcastilla8/Proyecto-Mineria/issues/20) | Aldana | P1 | pruebas | [MD1-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/18), [MD1-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/19) |
| [MD2-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/21) | Brickzon | P0 | datos | Ninguna |
| [MD2-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/22) | Brickzon | P1 | backend | [MD2-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/21), [PLAT-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/1) |
| [MD2-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/23) | Brickzon | P1 | frontend | [MD2-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/22), [PLAT-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/3) |
| [MD2-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/24) | Brickzon | P1 | pruebas | [MD2-02](https://github.com/mrcastilla8/Proyecto-Mineria/issues/22), [MD2-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/23) |
| [HOME-01](https://github.com/mrcastilla8/Proyecto-Mineria/issues/25) | Brickzon | P1 | frontend | [PLAT-03](https://github.com/mrcastilla8/Proyecto-Mineria/issues/3), [PLAT-04](https://github.com/mrcastilla8/Proyecto-Mineria/issues/4) |

## Referencias del repositorio

- `docs/00_INDICE_Y_PRECEDENCIA.md`
- `docs/02_MODELOS_Y_RIGOR.md`
- `docs/03_DATOS_Y_ARTEFACTOS.md`
- `docs/06_PANTALLAS_Y_FLUJOS.md`
- `docs/08_CONTRATOS_API_PRELIMINARES.md`
- `docs/10_PRUEBAS_Y_ACEPTACION.md`
- `docs/11_HOJA_DE_RUTA.md`
- `docs/13_RIESGOS_Y_DECISIONES.md`

# Sistema visual y consumo compartido

**IMPLEMENTADO:** tokens Tailwind v4 y CSS global siguiendo `05_SISTEMA_VISUAL.md`; sidebar de cinco destinos, cabecera, foco visible, enlace de salto, estados, resolución adaptable y reduced-motion. Fuentes locales del sistema sin descarga durante exposición; serif editorial en títulos, sans legible en controles. No requiere fotografías.

Usar `components/ui/button` (patrón shadcn/ui con Radix Slot y CVA), `components/ui/tooltip` (Radix accesible por foco), `shared/primitives` (Panel, Field, Reveal), `shared/state` y `shared/evaluation` (Demostración/Evaluación con flechas, Home y End). Los componentes reciben contenido del autor; ninguno contiene métricas de ejemplo. El shell se implementó en PLAT-02 para mantener ese PR ejecutable; PLAT-03 completa primitivas y evaluación.

Field liga label, hint/error y campo; preserve el tipo numérico y valide también en API. State distingue loading, error, empty y unavailable. Un vacío válido requiere respuesta real sin elementos; indisponibilidad significa ausencia de servicio/artefacto. Reveal dura 150 ms y respeta preferencias de movimiento.

Los tooltips deben aportar unidades o interpretación, nunca ocultar una limitación indispensable. Las advertencias científicas permanecen visibles. Evitar tablas extensas y máximos de precisión sin fundamento. No comparar métricas de distintos objetivos.

**PENDIENTE:** aceptación humana en proyector físico y pantallas científicas de los autores. La revisión automatizada de navegación, desbordamiento y accesibilidad se registra en el informe operativo, no se presume por existir CSS responsive.

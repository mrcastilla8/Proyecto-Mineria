# Instrucciones para agentes — Proyecto-Mineria

## Prioridad y alcance

1. La instrucción específica del usuario prevalece ante propuestas técnicas de estos documentos.
2. `README.md` y `docs/00_INDICE_Y_PRECEDENCIA.md` señalan la documentación vigente. Archivos antiguos del proyecto no sustituyen estas decisiones.
3. **Estado:** el primer commit documental en `master` ya está completado. Una solicitud explícita posterior puede autorizar planificación, issues y documentación mediante rama y PR. La autorización de planificación no autoriza implementación.

## Prohibiciones en el primer commit

- **Solo archivos Markdown** incluidos en `para_repositorio/`: `README.md`, `AGENTS.md`, `docs/**/*.md`.
- No crear `frontend/`, `backend/`, `src/`, `app/`, paquetes, lockfiles, HTML, CSS, JS/TS, Python, YAML, scripts, Docker, pruebas ejecutables, workflows ni archivos de configuración.
- No copiar notebooks, Parquet, ZIP de modelos, ZIP de evidencias, capturas, credenciales ni informes privados de carpetas adyacentes.
- No entrenar, cargar modelos serializados, instalar dependencias, descargar datasets ni ejecutar tareas de desarrollo.
- Las restricciones de esta sección describen el primer commit documental ya completado. Para encargos posteriores, seguir el alcance explícito del usuario; no inferir autorización de implementación por la existencia de issues o planes.
- No usar force-push ni sobrescribir trabajo remoto. Si el repositorio no está vacío al operar, detenerse y reportar.

## Reglas de futuras fases (no autorizan ejecutarlas ahora)

- Nunca presentar resultados sintéticos como reales. Las cifras y gráficos deben referenciar evidencia verificable.
- No confundir desarrollo, validación y test; el test de MD3 fue inspeccionado antes de la revisión del protocolo.
- No confundir registros de transacción con ventas monetarias; `price` preparado no tiene moneda validada.
- MD2 trabaja con categorías `product_type_name`, no con recomendaciones por artículo.
- MD4 realiza **similitud textual entre artículos** y no personalización de usuarios; la evaluación humana no es requisito.
- No asumir fotos oficiales disponibles; las fuentes auditadas no contienen imágenes ni URL.
- Primero paridad contra notebooks, luego endpoints, luego diseño funcional e integración.
- Ejecutar localmente en Windows, preferir comandos PowerShell y cargas de memoria acotadas.
- Los recursos privados permanecen fuera de Git; ocultar identificadores individuales y secretos.
- La interfaz definitiva contiene **cinco** pantallas: Inicio, MD1, MD2, MD3 y MD4. **No** una sexta pantalla de Metodología.
- Cada interacción de gráficos necesita utilidad analítica específica; evitar animaciones y controles decorativos.

## Normas editoriales

Escribir en español técnico, directo y verificable. Diferenciar **decisión cerrada**, **propuesta futura** y **pendiente de validación**. No declarar que la aplicación existe. Mantener nombres de modelos, unidades y cifras con sus fuentes.

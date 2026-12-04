# MD1 · Segmentación de clientes

La pantalla `/segmentacion` clasifica con K-Means de dos centros. PAM se conserva como comparador. La integración usa los modelos y las salidas exportadas, sin entrenamiento. El resultado describe actividad histórica.

## Preparación privada en Windows

La versión `md1-v2` incorpora representantes y controles adicionales. Quien tenga el paquete v1 debe volver a ejecutar la preparación. Los ZIP originales se conservan intactos. Con el entorno de plataforma instalado, ejecutar desde la raíz del proyecto.

~~~powershell
$env:HM_ARTIFACT_ROOT = '<carpeta privada fuera de Git>'
$env:PYTHONPATH = (Resolve-Path backend).Path
.\.venv\Scripts\python.exe -m pip install -r backend/app/modules/md1/requirements-preparation.txt
.\.venv\Scripts\python.exe -m app.modules.md1.prepare --dataset-zip '<dataset_limpio.zip>' --exportaciones-zip '<ZIP de modelos y métricas>'
~~~

El preparador extrae solo el Parquet de transacciones. Verifica su SHA-256 contra `entrada_y_entorno.json` y comprueba tamaños y hashes de las fuentes MD1 contra los manifiestos de exportación. Valida el paquete antes de reemplazar `md1/paquete_md1.zip` en la raíz privada. El archivo contiene la cohorte sin identificadores, los artefactos de consulta, las fuentes de contraste y el manifiesto de la ejecución. Los hashes comprueban integridad respecto de las fuentes recibidas.

DuckDB y NumPy se usan fuera de las peticiones. FastAPI lee los archivos pequeños, comprueba su integridad y conserva el resultado en memoria hasta que cambie el paquete. Si falta el paquete o falla la validación de sus componentes de consulta, MD1 devuelve 503.

## Reconstrucción de RFM

La regla de corte sigue el protocolo de modelamiento del equipo, apartados 2.1 y 3.2. El informe exportado de la semana 12 confirma la unidad de análisis, F y M. El protocolo describe el diseño previsto. Los siguientes controles muestran su concordancia con los archivos recibidos.

| Decisión | Comprobación local |
| --- | --- |
| Ventana completa del Parquet verificado | Del 20/09/2018 al 22/09/2020, inclusive. Se conservan filas repetidas, todos los canales y clientes con al menos un registro. |
| Corte común | Máximo observado de `t_dat` más un día, el 23/09/2020. R cuenta días desde la última actividad de cada cliente hasta ese corte. |
| F | Conteo de filas por cliente, incluidas las del mismo día. La suma reproduce los 31.788.324 registros originales. |
| M | Suma compensada de `price` por cliente, sin moneda acreditada. Se concilia con la suma directa del origen con tolerancias absoluta y relativa de 10⁻¹². |
| Cobertura | 1.362.281 clientes activos, en concordancia con `validar_RFM` de `estado_experimentos.csv`. Quienes carecen de actividad quedan fuera. |
| Integridad | La preparación se detiene ante claves nulas o vacías, fechas nulas o precios nulos, negativos o no finitos. Se observaron cero filas inválidas. |

Tras fijar el corte, se busca cada uno de los cuatro RFM de `md1_representantes_anonimos.csv` en la cohorte. Coinciden R y F exactamente y M dentro de 10⁻¹². Esta comprobación establece que los perfiles existen sin identificar a las personas. Las exportaciones permiten contrastar la reconstrucción con estos resultados, aunque no conservan el detalle de cada filtro ejecutado en el análisis original.

## Inferencia y casos A/B

1. Se comprueba el orden de las variables contra `modelos/estado_modelos.json`. La entrada es R, F y M en sus escalas originales.
2. Se forma el vector `(R, log1p(F), log1p(M))`. La transformación aplica `(vector - median) / scale` por componente, con los parámetros persistidos del NPZ correspondiente.
3. Se calculan las dos distancias euclidianas en ese espacio. Gana el centro más cercano. En un empate exacto se conserva el primero. Las etiquetas mantienen el orden de la exportación y las distancias expresan proximidad.
4. Se contrastan las etiquetas con las cuatro referencias exportadas. Los dos representantes de PAM coinciden con sus medoides dentro de 10⁻¹². Una segunda implementación con NumPy y `allow_pickle=False` comprueba los vectores y ambas distancias por caso con tolerancia absoluta de 10⁻¹².

**Alcance de la validación.** Las cuatro etiquetas tienen una referencia externa al adaptador. Los vectores escalados y las distancias de ambos centros se verifican numéricamente usando los mismos NPZ. Las exportaciones carecen de esos valores de referencia independientes. Esta validación cubre la integración de los modelos persistidos.

Los casos A y B son los dos representantes anónimos de K-Means, verificados en la cohorte y contra sus etiquetas. Las medianas se reservan para las barras comparativas del test. Cada barra tiene su unidad. Los valores redondeados se pueden consultar completos con puntero, teclado o pulsación.

| Operación bajo `/api/v1/md1` | Respuesta |
| --- | --- |
| `POST /segmentar` | Segmento y dos distancias. Solo se admiten los tres campos RFM. Una entrada inválida devuelve 422. |
| `GET /perfiles` | Tamaños y medianas de los dos segmentos de K-Means en test. |
| `GET /evaluacion` | Métricas de test y sensibilidad. Para conservar el contrato v1, incluye también los seis valores descriptivos de A/B en `metrics`, cada uno con su unidad y fuente. Se distinguen por `md1_representantes_anonimos.csv`, `no_aplica` y tamaño 1. El CSV omite la partición individual. |

## Evaluación y procedencia

- **Ajuste y test.** Se cruzan `estado_modelos.json`, `md1_k_congelado.json`, `md1_evaluacion_final.csv` y `md1_decision_final.json`. Ambos algoritmos usan k=2, ajuste de 4.000 y test retenido de 2.000. Se comprueban las seis cifras de silueta y ARI de test. Para cada modelo, los recuentos y proporciones de `md1_perfiles_finales.csv` deben conciliar y la silueta ponderada por tamaño debe reproducir la global. El informe de la semana 12 declara clientes disjuntos. Las tablas anónimas no permiten volver a comprobar la pertenencia individual.
- **Elección.** K-Means presenta mayor silueta y mayor ARI de remuestreo. PAM logra más acuerdo entre inicializaciones, pero supera la pérdida admisible de 0,05 de ARI de remuestreo frente a K-Means. Se respeta la decisión guardada.
- **Sensibilidad.** Se verifican las seis combinaciones de `md1_sensibilidad.csv`, cinco reinicios y dos grupos efectivos por combinación. La prueba privada compara las 30 cifras servidas con las columnas de origen. Incluyen ARI frente a la preparación principal, mediana y rango intercuartílico del ARI entre inicios y siluetas en dos espacios distintos.
- **Partición de sensibilidad.** El protocolo MD1-P03 sitúa el análisis en selección. Hay una comprobación adicional para PAM con tope p99. Su ARI frente a la preparación principal es 1 y su silueta en el espacio principal coincide con la fila de selección de k=2 de `md1_seleccion_k.csv`. Es una corroboración puntual. El CSV omite la partición explícita y su tamaño, por lo que la API indica `validacion` provisional y `sample_size=null`. La tabla de test utiliza exclusivamente los resultados finales.

## Auditoría local reproducible

En la revisión del PR #34 en Windows coincidieron las cuatro etiquetas. Frente al control NumPy, el error absoluto máximo fue cero en los vectores y 4,44 × 10⁻¹⁶ en las distancias. La preparación completa tardó 15,60 s y el proceso Python alcanzó 289,5 MiB de memoria residente máxima (`PeakWorkingSet64`). DuckDB usó un hilo, un límite interno de 512 MB y espacio temporal en disco. El equipo tenía 16 GB de RAM. El PR registra las latencias por operación y el consumo de los servicios.

Tras preparar el paquete, con Next.js compilado y Chromium de Playwright instalado, ejecutar en la misma sesión de PowerShell. La variable de auditoría obliga a fallar si faltan los recursos privados de MD1. La CI pública puede omitir los recorridos privados y las pruebas que requieren dependencias de preparación.

~~~powershell
$env:HM_MD1_REQUIRE_REAL = '1'
.\.venv\Scripts\python.exe -m pytest backend/tests -q -rs
if ($LASTEXITCODE) { throw 'Fallaron las pruebas de backend' }
& ./scripts/Start.ps1
try {
    npm --prefix frontend run test:e2e
    if ($LASTEXITCODE) { throw 'Fallaron los recorridos' }
    & ./backend/app/modules/md1/Audit.ps1 -Samples 100
} finally {
    & ./scripts/Stop.ps1
}
~~~

Playwright comprueba el RFM enviado, la asignación A → 0 y B → 1, las distancias completas, la comparación, la evaluación y accesibilidad. Al exigir recursos reales, guarda capturas en `md1/auditoria` bajo la raíz privada. El script deja allí las respuestas JSON y `medicion.json`. Se deben mantener fuera del repositorio.

El medidor consulta FastAPI por loopback, calienta cada operación, alterna A/B en segmentación y mide solicitudes secuenciales hasta leer el cuerpo. Calcula p50 y p95 por rango más próximo. Registra la memoria residente de los árboles de FastAPI y Next.js antes y después del lote. Son dos observaciones, con posible doble conteo de páginas compartidas. El alcance excluye navegador, preparación y demás módulos. Al comparar con 8 GB hay que reservar memoria para Windows, el navegador y los demás servicios.

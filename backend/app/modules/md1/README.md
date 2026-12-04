# MD1 · Segmentación de clientes

MD1 asigna perfiles RFM a los dos segmentos de K-Means desde el NPZ original. La pantalla `/segmentacion` permite clasificar, comparar las medianas del test retenido y consultar la evaluación de K-Means y PAM. El montaje utiliza los puntos de extensión de la plataforma v1.

## Preparación privada en Windows

Con el entorno de plataforma creado, ejecutar desde la raíz del proyecto. Establecer las rutas de los dos ZIP recibidos y de una raíz privada externa a Git.

~~~powershell
$env:HM_ARTIFACT_ROOT = '<raíz privada>'
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m pip install -r backend/app/modules/md1/requirements-preparation.txt
.\.venv\Scripts\python.exe -m app.modules.md1.prepare --dataset-zip '<dataset_limpio.zip>' --exportaciones-zip '<ZIP de modelos y métricas>'
pwsh -File scripts/Start.ps1
~~~

DuckDB y NumPy se usan para preparar y contrastar los artefactos offline en el mismo entorno de la plataforma. FastAPI lee las matrices numéricas y las tablas compactas con las dependencias base. El paquete queda en la subcarpeta `md1` de la raíz privada. Incluye la cohorte derivada, las fuentes verificadas y un manifiesto. La preparación valida el paquete antes de publicar el archivo completo mediante reemplazo en el mismo volumen.

El servicio usa los tres endpoints `/api/v1/md1/segmentar`, `/api/v1/md1/perfiles` y `/api/v1/md1/evaluacion`. Si falta el paquete o su contenido de consulta es inválido, MD1 informa indisponibilidad y responde 503. La demo carga las dos medianas del test como casos A y B. Los representantes anonimizados se conservan para las pruebas privadas.

## Reconstrucción y comprobación

- **Cohorte.** El Parquet de transacciones coincide con el SHA-256 de `entrada_y_entorno.json`. Se agregan 31.788.324 registros del 20/09/2018 al 22/09/2020 sobre 1.362.281 clientes activos. R es la diferencia en días entre la última actividad y el 23/09/2020, F cuenta registros y M suma `price` en la escala preparada. La fecha de referencia común se reproduce a partir de los cuatro representantes exportados. El Parquet derivado conserva únicamente los tres valores RFM. La agregación usa un hilo y un límite de memoria de DuckDB de 512 MB con espacio temporal externo.
- **Inferencia.** Se respetan el orden R/F/M y los parámetros del NPZ. `log1p` se aplica a F y M. Luego se resta la mediana persistida y se divide por la escala. Se elige el centro más cercano por distancia euclidiana escalada. Los empates exactos mantienen el primer centro.
- **Paridad disponible.** Coinciden las cuatro etiquetas de `md1_representantes_anonimos.csv`, dos de K-Means y dos de PAM. Los casos de PAM coinciden con sus medoides. La comparación independiente con NumPy (`allow_pickle=False`) usa tolerancia absoluta de 10⁻¹² para las distancias. El error máximo observado fue 4,44 × 10⁻¹⁶. La comprobación se apoya en los NPZ y las salidas disponibles. Queda pendiente el contraste directo con el notebook original y las distancias de referencia de K-Means.
- **Evaluación.** `md1_evaluacion_final.csv` y `md1_decision_final.json` coinciden en el test retenido de 2.000 perfiles y la muestra de ajuste de 4.000. La pantalla presenta silueta y ARI por algoritmo, y conserva la procedencia de `md1_sensibilidad.csv` en su panel de validación.

## Pruebas

Con la raíz privada configurada, ejecutar `.\.venv\Scripts\python.exe -m pytest backend/tests/test_md1.py -q`. Playwright recorre los dos casos reales con ambos servicios activos. La CI pública valida los contratos y los estados de error con fixtures de prueba y omite los recorridos que requieren el paquete privado.

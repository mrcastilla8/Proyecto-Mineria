"""Preparación local de RFM y comprobación de los artefactos exportados."""

import argparse
import json
from datetime import timedelta
from hashlib import file_digest, sha256
from io import BytesIO
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from ...core.settings import module_path
from .bundle import (
    KMEANS,
    PACKAGE,
    PAM,
    REPRESENTATIVES,
    RUNTIME_FILES,
    VERSION,
    csv_rows,
    read_bundle,
    rfm_from_row,
)
from .model import FEATURES, FrozenModel

TRANSACTIONS = "transacciones_preparadas.parquet"
COHORT = "cohorte_rfm.parquet"
INPUTS = "entrada_y_entorno.json"
EXPERIMENTS = "estado_experimentos.csv"
TOLERANCE = 1e-12


def _export(outer: ZipFile, name: str, paths: tuple[str, ...]) -> dict[str, bytes]:
    names = [entry for entry in outer.infolist() if entry.filename.rsplit("/", 1)[-1] == name]
    if len(names) != 1 or names[0].file_size > 1_000_000:
        raise ValueError(f"Exportación MD1 ausente o ambigua: {name}")
    with ZipFile(BytesIO(outer.read(names[0]))) as archive:
        manifest = json.loads(archive.read("md1/manifest_exportacion.json"))
        declared = {item["ruta"]: item for item in manifest["archivos"]}
        if manifest["objetivo"] != "md1" or len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("El manifiesto original o el ZIP de MD1 es inválido")
        files = {}
        for path in paths:
            entry = archive.getinfo(f"md1/{path}")
            record = declared[path]
            if entry.file_size > 65_536 or entry.file_size != record["tamano_bytes"]:
                raise ValueError(f"Longitud inválida en la exportación: {path}")
            raw = archive.read(entry)
            if sha256(raw).hexdigest() != record["sha256"]:
                raise ValueError(f"SHA-256 inválido en la exportación: {path}")
            files[path] = raw
        return files


def read_exports(path: Path) -> dict[str, bytes]:
    with ZipFile(path) as outer:
        model_files = tuple(name for name in RUNTIME_FILES if name.startswith("modelos/"))
        evidence_files = tuple(name for name in RUNTIME_FILES if name not in model_files)
        return {
            **_export(outer, "HM_MD1_Modelos_PRIVADO.zip", model_files),
            **_export(outer, "HM_MD1_Evidencias.zip", (*evidence_files, REPRESENTATIVES, INPUTS, EXPERIMENTS)),
        }


def reference_cases(files: dict[str, bytes]) -> list[dict]:
    """Cuatro etiquetas exportadas, contrastadas con el cálculo independiente en NumPy."""
    import numpy as np

    cases = []
    for name, filename in (("KMeans", KMEANS), ("PAM", PAM)):
        model = FrozenModel.from_npz(files[filename])
        rows = [row for row in csv_rows(files[REPRESENTATIVES]) if row["modelo"] == name]
        if sorted(int(row["grupo"]) for row in rows) != [0, 1]:
            raise ValueError("Falta un representante de cada grupo")
        with np.load(BytesIO(files[filename]), allow_pickle=False) as arrays:
            for row in rows:
                rfm = rfm_from_row(row)
                segment = int(row["grupo"])
                values = np.array([getattr(rfm, name) for name in FEATURES], dtype=np.float64)
                values[1:] = np.log1p(values[1:])
                scaled = (values - arrays["median"]) / arrays["scale"]
                expected = np.linalg.norm(arrays["centers"] - scaled, axis=1)
                actual = model.classify(rfm)
                error = max(
                    abs(distance.scaled_distance - float(reference))
                    for distance, reference in zip(actual.distances, expected, strict=True)
                )
                if actual.segment != segment or np.argmin(expected) != segment or error > TOLERANCE:
                    raise ValueError("Discrepancia de etiqueta o distancia en un representante MD1")
                if name == "PAM" and expected[segment] > TOLERANCE:
                    raise ValueError("El representante PAM no coincide con su medoide")
                cases.append({
                    "modelo": name,
                    "segmento_referencia": segment,
                    "rfm": rfm.model_dump(),
                    "distancias_numpy": expected.tolist(),
                    "error_absoluto_maximo": error,
                })
    return cases


def _transaction_source(dataset_zip: Path, target: Path, expected_hash: str) -> None:
    with ZipFile(dataset_zip) as archive:
        if archive.namelist().count(TRANSACTIONS) != 1:
            raise ValueError("El ZIP de datos debe contener un Parquet de transacciones")
        with archive.open(TRANSACTIONS) as source, target.open("wb") as output:
            copyfileobj(source, output, length=1024 * 1024)
    with target.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != expected_hash:
            raise ValueError("El Parquet difiere del SHA-256 de la evaluación MD1")


def _cohort(transactions: Path, output: Path, cases: list[dict], expected_customers: int) -> dict:
    import duckdb

    with duckdb.connect(config={
        "threads": "1",
        "memory_limit": "512MB",
        "temp_directory": str(output.parent / "spill"),
        "preserve_insertion_order": "false",
    }) as connection:
        connection.execute("""
            CREATE TEMP TABLE rfm_source AS
            SELECT min(t_dat) AS first_day, max(t_dat) AS last_day,
                   count(*) AS frecuencia_registros, fsum(price) AS valor_agregado_price,
                   count(*) FILTER (
                       WHERE customer_id IS NULL OR t_dat IS NULL OR price IS NULL
                       OR NOT isfinite(price) OR price < 0
                   ) AS invalid
            FROM read_parquet(?)
            GROUP BY customer_id
        """, [str(transactions)])
        customers, records, first, last, invalid = connection.execute("""
            SELECT count(*), sum(frecuencia_registros), min(first_day), max(last_day), sum(invalid)
            FROM rfm_source
        """).fetchone()
        if customers != expected_customers or invalid != 0:
            raise ValueError("La cohorte difiere del conteo validado o contiene registros inválidos")

        # La fecha de referencia se deduce de los cuatro RFM exportados y de sus
        # últimas fechas observadas. Se exige una coincidencia común única.
        candidate_dates = []
        for case in cases:
            rfm = case["rfm"]
            matching_days = connection.execute("""
                SELECT DISTINCT last_day
                FROM rfm_source
                WHERE frecuencia_registros = ? AND abs(valor_agregado_price - ?) <= ?
            """, [rfm["frecuencia_registros"], rfm["valor_agregado_price"], TOLERANCE]).fetchall()
            recency = rfm["recencia_dias"]
            if recency != int(recency):
                raise ValueError("La recencia del representante debe ser un número entero de días")
            candidate_dates.append({
                day + timedelta(days=int(recency))
                for (day,) in matching_days if day + timedelta(days=int(recency)) >= last
            })
        common_dates = set.intersection(*candidate_dates)
        if len(common_dates) != 1:
            raise ValueError("Los representantes no determinan una fecha de referencia RFM única")
        reference = common_dates.pop()

        output_path = output.as_posix().replace("'", "''")
        connection.execute(f"""
            COPY (
                SELECT date_diff('day', last_day, DATE '{reference.isoformat()}') AS recencia_dias,
                       frecuencia_registros, valor_agregado_price
                FROM rfm_source
            ) TO '{output_path}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """)
    return {
        "clientes_activos": customers,
        "registros": records,
        "periodo_inicio": first.isoformat(),
        "periodo_fin": last.isoformat(),
        "fecha_referencia": reference.isoformat(),
    }


def prepare(dataset_zip: Path, exports_zip: Path, directory: Path) -> dict:
    files = read_exports(exports_zip)
    cases = reference_cases(files)
    dataset_hash = json.loads(files[INPUTS])["sha256"]["transactions"]
    (rfm_validation,) = [
        row for row in csv_rows(files[EXPERIMENTS]) if row["etapa"] == "validar_RFM" and row["estado"] == "PASS"
    ]
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".preparacion-md1-", dir=directory) as temporary:
        stage = Path(temporary)
        _transaction_source(dataset_zip, stage / TRANSACTIONS, dataset_hash)
        counts = _cohort(stage / TRANSACTIONS, stage / COHORT, cases, int(rfm_validation["detalle"]))
        with (stage / COHORT).open("rb") as cohort:
            cohort_digest = file_digest(cohort, "sha256").hexdigest()
        manifest = {
            "version": VERSION,
            **counts,
            "transacciones_sha256": dataset_hash,
            "referencias_verificadas": len(cases),
            "distancia_error_absoluto_maximo": max(case["error_absoluto_maximo"] for case in cases),
            "sha256": {**{name: sha256(raw).hexdigest() for name, raw in files.items()}, COHORT: cohort_digest},
        }
        staged_package = stage / PACKAGE
        with ZipFile(staged_package, "w") as archive:
            archive.write(stage / COHORT, COHORT)
            for name, raw in files.items():
                archive.writestr(name, raw)
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        bundle = read_bundle(staged_package)
        if any(bundle.model.classify(profile.medians).segment != profile.segment for profile in bundle.profiles.data):
            raise ValueError("Los dos perfiles medianos deben reproducir sus segmentos para la demostración")
        staged_package.replace(directory / PACKAGE)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-zip", required=True, type=Path)
    parser.add_argument("--exportaciones-zip", required=True, type=Path)
    args = parser.parse_args()
    directory = module_path("md1")
    if directory is None:
        parser.error("Configura HM_ARTIFACT_ROOT con una carpeta externa al repositorio")
    report = prepare(args.dataset_zip, args.exportaciones_zip, directory)
    print(json.dumps({key: value for key, value in report.items() if key != "sha256"}, indent=2))


if __name__ == "__main__":
    main()

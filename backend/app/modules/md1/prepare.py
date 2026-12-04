"""Preparación local de RFM y comprobación de los artefactos exportados."""

import argparse
import json
from datetime import timedelta
from hashlib import file_digest, sha256
from io import BytesIO
from math import isclose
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
    SENSITIVITY,
    VERSION,
    csv_rows,
    read_bundle,
    rfm_from_row,
    validate_evidence,
)
from .model import FEATURES, FrozenModel

TRANSACTIONS = "transacciones_preparadas.parquet"
COHORT = "cohorte_rfm.parquet"
INPUTS = "entrada_y_entorno.json"
EXPERIMENTS = "estado_experimentos.csv"
FROZEN_K = "md1_k_congelado.json"
SELECTION = "md1_seleccion_k.csv"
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
            **_export(outer, "HM_MD1_Evidencias.zip", (*evidence_files, INPUTS, EXPERIMENTS, FROZEN_K, SELECTION)),
        }


def check_selection(files: dict[str, bytes]) -> None:
    """Contraste puntual de MD1-P03. El CSV de sensibilidad omite la partición."""
    if json.loads(files[FROZEN_K])["k"] != 2:
        raise ValueError("El k congelado en selección difiere de los modelos")
    # En esta exportación PAM con tope p99 conserva las asignaciones (ARI = 1).
    # Su silueta medida en RFM principal debe coincidir con la de selección.
    (variant,) = [r for r in csv_rows(files[SENSITIVITY]) if r["modelo"] == "PAM" and r["variante"] == "cap99"]
    (selected,) = [r for r in csv_rows(files[SELECTION]) if r["modelo"] == "PAM" and r["k"] == "2"]
    if float(variant["ari_vs_principal"]) != 1 or not isclose(
        float(variant["silueta_rfm_principal"]), float(selected["sil"]), rel_tol=0, abs_tol=TOLERANCE,
    ):
        raise ValueError("El control de sensibilidad de PAM difiere de la selección exportada")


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
                values = np.array([getattr(rfm, feature) for feature in FEATURES], dtype=np.float64)
                values[1:] = np.log1p(values[1:])
                scaled = (values - arrays["median"]) / arrays["scale"]
                transform_error = float(np.max(np.abs(model.transform(rfm) - scaled)))
                if not transform_error <= TOLERANCE:
                    raise ValueError("La transformación difiere del control numérico")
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
                    "error_transformacion": transform_error,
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
                       WHERE customer_id IS NULL OR customer_id = '' OR t_dat IS NULL OR price IS NULL
                       OR NOT isfinite(price) OR price < 0
                   ) AS invalid
            FROM read_parquet(?)
            GROUP BY customer_id
        """, [str(transactions)])
        customers, records, first, last, invalid, total = connection.execute("""
            SELECT count(*), sum(frecuencia_registros), min(first_day), max(last_day), sum(invalid),
                   fsum(valor_agregado_price)
            FROM rfm_source
        """).fetchone()
        if customers != expected_customers or invalid != 0 or not customers:
            raise ValueError("La cohorte difiere del conteo validado o contiene registros inválidos")
        original_count, original_total = connection.execute(
            "SELECT count(*), fsum(price) FROM read_parquet(?)", [str(transactions)],
        ).fetchone()
        if records != original_count or not isclose(total, original_total, rel_tol=TOLERANCE, abs_tol=TOLERANCE):
            raise ValueError("Las sumas de F y M difieren de las transacciones originales")

        # Protocolo MD1 §2.1. Los representantes contrastan el corte ya fijado.
        reference = last + timedelta(days=1)
        for case in cases:
            rfm = case["rfm"]
            recency = rfm["recencia_dias"]
            if recency != int(recency):
                raise ValueError("La recencia del representante debe ser un número entero de días")
            match = connection.execute("""
                SELECT 1 FROM rfm_source
                WHERE last_day = ? AND frecuencia_registros = ? AND abs(valor_agregado_price - ?) <= ?
                LIMIT 1
            """, [
                reference - timedelta(days=int(recency)), rfm["frecuencia_registros"],
                rfm["valor_agregado_price"], TOLERANCE,
            ]).fetchone()
            if match is None:
                raise ValueError("Un representante exportado no aparece en la cohorte con el corte del protocolo")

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
        "filas_invalidas": invalid,
        "suma_price_origen": original_total,
        "suma_price_cohorte": total,
        "representantes_en_cohorte": len(cases),
    }


def prepare(dataset_zip: Path, exports_zip: Path, directory: Path) -> dict:
    files = read_exports(exports_zip)
    validate_evidence(files)
    check_selection(files)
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
        if (
            counts["periodo_inicio"] != "2018-09-20" or counts["periodo_fin"] != "2020-09-22"
            or counts["registros"] != 31_788_324
        ):
            raise ValueError("La ventana o el total de registros difiere del histórico documentado")
        with (stage / COHORT).open("rb") as cohort:
            cohort_digest = file_digest(cohort, "sha256").hexdigest()
        manifest = {
            "version": VERSION,
            **counts,
            "transacciones_sha256": dataset_hash,
            "referencias_verificadas": len(cases),
            "error_transformacion_control_numpy": max(case["error_transformacion"] for case in cases),
            "error_distancia_control_numpy": max(case["error_absoluto_maximo"] for case in cases),
            "sha256": {**{name: sha256(raw).hexdigest() for name, raw in files.items()}, COHORT: cohort_digest},
        }
        staged_package = stage / PACKAGE
        with ZipFile(staged_package, "w") as archive:
            archive.write(stage / COHORT, COHORT)
            for name, raw in files.items():
                archive.writestr(name, raw)
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        read_bundle(staged_package)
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

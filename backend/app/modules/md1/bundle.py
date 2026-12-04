"""Lectura del paquete local verificado y de la evaluación congelada de MD1."""

import csv
import json
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from io import StringIO
from pathlib import Path
from zipfile import ZipFile

from ...core import contracts as c
from .model import FEATURES, FrozenModel

PACKAGE = "paquete_md1.zip"
VERSION = "md1-v1"
KMEANS = "modelos/kmeans_k2.npz"
PAM = "modelos/pam_k2.npz"
MODELS = "modelos/estado_modelos.json"
PROFILES = "md1_perfiles_finales.csv"
RESULTS = "md1_evaluacion_final.csv"
DECISION = "md1_decision_final.json"
SENSITIVITY = "md1_sensibilidad.csv"
REPRESENTATIVES = "md1_representantes_anonimos.csv"
RUNTIME_FILES = (KMEANS, PAM, MODELS, PROFILES, RESULTS, DECISION, SENSITIVITY)

LABELS = {"KMeans": "K-Means", "PAM": "PAM"}
VARIANTS = {"raw": "Sin transformación", "cap99": "Tope p99", "rf": "Solo R y F"}
SCORES = (
    ("silueta", "Silueta"),
    ("ari_init_test", "ARI entre inicializaciones"),
    ("ari_remuestreo_test", "ARI entre remuestreos"),
)


def csv_rows(raw: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(StringIO(raw.decode("utf-8-sig"))))


def rfm_from_row(row: dict[str, str], suffix: str = "") -> c.RFM:
    return c.RFM(**{feature: float(row[feature + suffix]) for feature in FEATURES})


def _read_small(archive: ZipFile, name: str) -> bytes:
    entry = archive.getinfo(name)
    if entry.file_size > 65_536:
        raise ValueError("El archivo de consulta supera el tamaño esperado")
    return archive.read(entry)


@dataclass(frozen=True)
class Provenance:
    start: date
    end: date
    digests: dict[str, str]

    def metadata(
        self, source: str, model: str, unit: str, partition: str, sample_size: int | None = None,
        limitations: tuple[str, ...] = (),
    ) -> c.Metadata:
        return c.Metadata(
            model=model,
            artifact_version=VERSION,
            source=f"md1/{source}",
            sha256=self.digests[source],
            unit=unit,
            period_start=self.start,
            period_end=self.end,
            partition=partition,
            sample_size=sample_size,
            limitations=list(limitations),
        )


@dataclass(frozen=True)
class Bundle:
    model: FrozenModel
    model_metadata: c.Metadata
    profiles: c.Scientific[list[c.Profile]]
    evaluation: c.Scientific[c.Evaluation]
    artifacts: tuple[c.Metadata, ...]


def _score(value: str) -> float:
    score = float(value)
    if not -1 <= score <= 1:
        raise ValueError("La silueta y el ARI deben estar en [-1, 1]")
    return score


def _results(files: dict[str, bytes]) -> dict[str, dict[str, str]]:
    rows = csv_rows(files[RESULTS])
    results = {row["modelo"]: row for row in rows}
    decision = json.loads(files[DECISION])
    if len(rows) != 2 or results.keys() != LABELS.keys() or decision["preferencia"] != "KMeans":
        raise ValueError("La decisión y los modelos evaluados no coinciden")
    references = {row["modelo"]: row for row in decision["test_resultados"]}
    if decision["k"] != 2 or references.keys() != results.keys():
        raise ValueError("La evaluación debe corresponder a k=2 en ambos modelos")
    evaluation_fields = [key for key, _ in SCORES] + ["n_test_referencia", "muestra_ajuste"]
    for model, row in results.items():
        reference = references[model]
        if row["k"] != "2" or reference["k"] != 2 or any(
            float(row[name]) != reference[name] for name in evaluation_fields
        ):
            raise ValueError("La evaluación final difiere de la decisión congelada")
        if int(row["n_test_referencia"]) <= 0 or int(row["muestra_ajuste"]) <= 0:
            raise ValueError("Tamaño de muestra inválido en MD1")
    return results


def _profiles(files: dict[str, bytes], source: Provenance, test_size: int):
    rows = [row for row in csv_rows(files[PROFILES]) if row["modelo"] == "KMeans" and row["k"] == "2"]
    profiles = sorted(
        (
            c.Profile(segment=int(row["grupo"]), count=int(row["n"]), medians=rfm_from_row(row, "_mediana"))
            for row in rows
        ),
        key=lambda profile: profile.segment,
    )
    if (
        [profile.segment for profile in profiles] != [0, 1]
        or any(profile.count <= 0 for profile in profiles)
        or sum(profile.count for profile in profiles) != test_size
    ):
        raise ValueError("Los perfiles no cubren la muestra retenida de K-Means")
    return c.Scientific[list[c.Profile]](
        data=profiles,
        metadata=source.metadata(
            PROFILES, "K-Means", "perfiles RFM agregados", "test", test_size,
            ("El agregado usa la escala preparada de price, sin moneda validada.",),
        ),
    )


def _evaluation(files: dict[str, bytes], source: Provenance, results: dict[str, dict[str, str]]):
    metrics = []
    for model, label in LABELS.items():
        row = results[model]
        for key, name in SCORES:
            unit = "Silueta" if key == "silueta" else "ARI"
            metrics.append(c.Metric(
                name=name, value=_score(row[key]),
                metadata=source.metadata(RESULTS, label, unit, "test", int(row["n_test_referencia"])),
            ))

    seen = set()
    for row in csv_rows(files[SENSITIVITY]):
        model, variant = row["modelo"], row["variante"]
        seen.add((model, variant))
        metrics.append(c.Metric(
            name=f"ARI frente a RFM principal · {VARIANTS[variant]}",
            value=_score(row["ari_vs_principal"]),
            metadata=source.metadata(SENSITIVITY, LABELS[model], "ARI", "validacion"),
        ))
    if len(metrics) != 12 or seen != {(model, variant) for model in LABELS for variant in VARIANTS}:
        raise ValueError("Comparación de sensibilidad incompleta")

    test_size = int(results["KMeans"]["n_test_referencia"])
    fit_size = int(results["KMeans"]["muestra_ajuste"])
    return c.Scientific[c.Evaluation](
        data=c.Evaluation(
            metrics=metrics,
            notes=[
                f"K-Means k=2 es el modelo seleccionado. Ajuste con {fit_size:,} y test retenido "
                f"con {test_size:,} perfiles.".replace(",", " "),
                "El ARI mide acuerdo entre asignaciones. Sensibilidad compara cada preparación "
                "con la principal, en la partición de selección.",
                "Los segmentos describen actividad histórica de los clientes.",
            ],
        ),
        metadata=source.metadata(DECISION, "K-Means y PAM", "evaluación de segmentación", "test", test_size),
    )


def read_bundle(path: Path) -> Bundle:
    with ZipFile(path) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("El paquete contiene entradas duplicadas")
        manifest = json.loads(_read_small(archive, "manifest.json"))
        if manifest["version"] != VERSION:
            raise ValueError("Versión de paquete MD1 incompatible")
        files = {name: _read_small(archive, name) for name in RUNTIME_FILES}
    source = Provenance(
        date.fromisoformat(manifest["periodo_inicio"]), date.fromisoformat(manifest["periodo_fin"]),
        manifest["sha256"],
    )
    if source.start > source.end or any(
        sha256(raw).hexdigest() != source.digests[name] for name, raw in files.items()
    ):
        raise ValueError("Integridad del paquete MD1 inválida")

    state = json.loads(files[MODELS])
    if state["estado"] != "PERSISTIDO_REUTILIZABLE" or any(
        tuple(state["modelos"][name]["features"]) != FEATURES or state["modelos"][name]["kind"] != "main"
        for name in LABELS
    ):
        raise ValueError("Orden de variables o transformación MD1 incompatible")
    model = FrozenModel.from_npz(files[KMEANS])
    results = _results(files)
    profiles = _profiles(files, source, int(results["KMeans"]["n_test_referencia"]))
    evaluation = _evaluation(files, source, results)
    model_metadata = source.metadata(
        KMEANS, "K-Means", "distancia euclidiana en espacio escalado", "no_aplica",
        limitations=("La asignación describe un perfil de actividad histórica.",),
    )
    return Bundle(
        model, model_metadata, profiles, evaluation,
        (
            model_metadata,
            source.metadata(PAM, "PAM", "artefacto comparador", "entrenamiento"),
            profiles.metadata,
            source.metadata(RESULTS, "K-Means y PAM", "silueta y ARI", "test", evaluation.metadata.sample_size),
            source.metadata(SENSITIVITY, "K-Means y PAM", "ARI", "validacion"),
            evaluation.metadata,
        ),
    )

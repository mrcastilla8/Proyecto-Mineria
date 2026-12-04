"""Lectura del paquete local verificado y de la evaluación congelada de MD1."""

import csv
import json
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from io import StringIO
from math import isclose
from pathlib import Path
from zipfile import ZipFile

from ...core import contracts as c
from .model import FEATURES, FrozenModel

PACKAGE = "paquete_md1.zip"
VERSION = "md1-v2"
FIT_SIZE = 4000
TEST_SIZE = 2000
KMEANS = "modelos/kmeans_k2.npz"
PAM = "modelos/pam_k2.npz"
MODELS = "modelos/estado_modelos.json"
PROFILES = "md1_perfiles_finales.csv"
RESULTS = "md1_evaluacion_final.csv"
DECISION = "md1_decision_final.json"
SENSITIVITY = "md1_sensibilidad.csv"
REPRESENTATIVES = "md1_representantes_anonimos.csv"
RUNTIME_FILES = (KMEANS, PAM, MODELS, PROFILES, RESULTS, DECISION, SENSITIVITY, REPRESENTATIVES)

LABELS = {"KMeans": "K-Means", "PAM": "PAM"}
VARIANTS = {"raw": "F y M sin logaritmo", "cap99": "Tope p99 en F y M", "rf": "Solo R y F"}
SENSITIVITY_SCORES = (
    ("ari_vs_principal", "ARI frente a RFM principal"),
    ("ari_mediana_entre_inicios", "ARI mediano entre inicios"),
    ("ari_iqr_entre_inicios", "Rango intercuartílico del ARI"),
    ("silueta_propia", "Silueta en el espacio de la variante"),
    ("silueta_rfm_principal", "Silueta en el espacio RFM principal"),
)
EXAMPLE_UNITS = ("días", "registros", "suma de price")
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
        limitations: tuple[str, ...] = (), provisional: bool = False,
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
            provisional=provisional,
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


def validate_evidence(files: dict[str, bytes]) -> dict[str, dict[str, str]]:
    state = json.loads(files[MODELS])
    if (
        state["objetivo"] != "MD1" or state["estado"] != "PERSISTIDO_REUTILIZABLE"
        or state["alcance"] != f"muestra_ajuste_{FIT_SIZE}"
    ):
        raise ValueError("El alcance de los modelos difiere del ajuste documentado")
    for name, path in (("KMeans", KMEANS), ("PAM", PAM)):
        info = state["modelos"][name]
        if (
            tuple(info["features"]) != FEATURES or info["kind"] != "main" or info["k"] != 2
            or info["archivo"] != Path(path).name or info[f"test_reproducible_{TEST_SIZE}"] is not True
        ):
            raise ValueError("Modelo, variables o muestra MD1 incompatibles")
    rows = csv_rows(files[RESULTS])
    results = {row["modelo"]: row for row in rows}
    decision = json.loads(files[DECISION])
    if len(rows) != 2 or results.keys() != LABELS.keys() or decision["preferencia"] != "KMeans":
        raise ValueError("La decisión y los modelos evaluados no coinciden")
    references = {row["modelo"]: row for row in decision["test_resultados"]}
    if decision["k"] != 2 or len(decision["test_resultados"]) != 2 or references.keys() != results.keys():
        raise ValueError("La evaluación debe corresponder a k=2 en ambos modelos")
    profiles = csv_rows(files[PROFILES])
    if len(profiles) != 4:
        raise ValueError("Se requieren los dos perfiles de cada algoritmo")
    evaluation_fields = [key for key, _ in SCORES] + ["n_test_referencia", "muestra_ajuste"]
    for model, row in results.items():
        reference = references[model]
        if row["k"] != "2" or reference["k"] != 2 or any(
            float(row[name]) != reference[name] for name in evaluation_fields
        ):
            raise ValueError("La evaluación final difiere de la decisión congelada")
        if int(row["n_test_referencia"]) != TEST_SIZE or int(row["muestra_ajuste"]) != FIT_SIZE:
            raise ValueError("Tamaño de muestra inválido en MD1")
        groups = [p for p in profiles if p["modelo"] == model and p["k"] == "2"]
        if sorted(p["grupo"] for p in groups) != ["0", "1"] or sum(int(p["n"]) for p in groups) != TEST_SIZE:
            raise ValueError("Los perfiles difieren del test retenido")
        if any(int(p["n"]) <= 0 or float(p["proporcion"]) != int(p["n"]) / TEST_SIZE for p in groups):
            raise ValueError("Proporciones de test incompatibles")
        weighted = sum(int(p["n"]) * _score(p["silueta"]) for p in groups) / TEST_SIZE
        if not isclose(weighted, float(row["silueta"]), rel_tol=0, abs_tol=1e-12):
            raise ValueError("La silueta ponderada por grupo difiere del resultado final")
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
    return c.Scientific[list[c.Profile]](
        data=profiles,
        metadata=source.metadata(
            PROFILES, "K-Means", "perfiles RFM agregados", "test", test_size,
            ("El agregado usa la escala preparada de price, sin moneda validada.",),
        ),
    )


def _examples(files: dict[str, bytes], source: Provenance, model: FrozenModel) -> list[c.Metric]:
    # El contrato v1 admite indicadores con unidad y fuente propias. Las medianas
    # de /perfiles siguen describiendo exclusivamente a los grupos del test.
    rows = [row for row in csv_rows(files[REPRESENTATIVES]) if row["modelo"] == "KMeans"]
    if sorted(row["grupo"] for row in rows) != ["0", "1"]:
        raise ValueError("Se requiere un representante anónimo por grupo de K-Means")
    examples = []
    for row in rows:
        rfm = rfm_from_row(row)
        if model.classify(rfm).segment != int(row["grupo"]):
            raise ValueError("El representante no reproduce su etiqueta publicada por el notebook")
        case = "A" if row["grupo"] == "0" else "B"
        for feature, unit in zip(FEATURES, EXAMPLE_UNITS, strict=True):
            examples.append(c.Metric(
                name=f"Caso {case} · {feature}", value=getattr(rfm, feature),
                metadata=source.metadata(
                    REPRESENTATIVES, "K-Means", unit, "no_aplica", 1,
                    ("Representante anónimo exportado. El CSV no identifica la partición individual.",),
                ),
            ))
    return examples


def _sensitivity_metadata(source: Provenance, model: str, unit: str):
    return source.metadata(
        SENSITIVITY, model, unit, "validacion",
        limitations=("Selección según el protocolo MD1-P03. El CSV no declara la partición ni su tamaño.",),
        provisional=True,
    )


def _evaluation(files: dict[str, bytes], source: Provenance, results: dict[str, dict[str, str]], model_fit: FrozenModel):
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
        if (
            model not in LABELS or variant not in VARIANTS or (model, variant) in seen
            or int(row["n_reinicios"]) != 5 or int(row["n_grupos_efectivos"]) != 2
        ):
            raise ValueError("Variante, grupos o reinicios incompatibles con MD1-P03")
        seen.add((model, variant))
        for key, name in SENSITIVITY_SCORES:
            score = _score(row[key])
            if key == "ari_iqr_entre_inicios" and score < 0:
                raise ValueError("El rango intercuartílico debe ser no negativo")
            unit = "Silueta" if key.startswith("silueta") else "ARI"
            metrics.append(c.Metric(
                name=f"{name} · {VARIANTS[variant]}", value=score,
                metadata=_sensitivity_metadata(source, LABELS[model], unit),
            ))
    if seen != {(model, variant) for model in LABELS for variant in VARIANTS}:
        raise ValueError("Comparación de sensibilidad incompleta")

    metrics.extend(_examples(files, source, model_fit))
    test_size = int(results["KMeans"]["n_test_referencia"])
    fit_size = int(results["KMeans"]["muestra_ajuste"])
    return c.Scientific[c.Evaluation](
        data=c.Evaluation(
            metrics=metrics,
            notes=[
                f"K-Means k=2 es el modelo seleccionado. Ajuste con {fit_size:,} y test retenido "
                f"con {test_size:,} perfiles.".replace(",", " "),
                "Se evaluaron tres variantes con cinco reinicios y dos grupos por modelo. "
                "Un ARI cercano a 1 indica mayor acuerdo. Cambiar la preparación puede alterar los grupos.",
                "K-Means obtuvo mayor silueta. PAM mostró más acuerdo entre inicializaciones, "
                "pero su ARI de remuestreo quedó más de 0,05 por debajo del de K-Means. "
                "Esa diferencia supera el margen del protocolo. Los resultados describen estas muestras históricas.",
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

    model = FrozenModel.from_npz(files[KMEANS])
    FrozenModel.from_npz(files[PAM])
    results = validate_evidence(files)
    profiles = _profiles(files, source, int(results["KMeans"]["n_test_referencia"]))
    evaluation = _evaluation(files, source, results, model)
    model_metadata = source.metadata(
        KMEANS, "K-Means", "distancia euclidiana en espacio escalado", "no_aplica",
        limitations=("Las etiquetas se contrastan con representantes exportados. Las distancias se calculan "
                     "con el NPZ. La exportación no contiene vectores escalados ni distancias de referencia.",),
    )
    return Bundle(
        model, model_metadata, profiles, evaluation,
        (
            model_metadata,
            source.metadata(PAM, "PAM", "artefacto comparador", "entrenamiento"),
            profiles.metadata,
            source.metadata(RESULTS, "K-Means y PAM", "silueta y ARI", "test", evaluation.metadata.sample_size),
            _sensitivity_metadata(source, "K-Means y PAM", "ARI y silueta"),
            source.metadata(REPRESENTATIVES, "K-Means", "dos representantes RFM anónimos", "no_aplica", 2),
            evaluation.metadata,
        ),
    )

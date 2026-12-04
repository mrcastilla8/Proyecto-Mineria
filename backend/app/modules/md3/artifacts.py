"""Carga validada y caché en memoria de artefactos privados MD3 (sin pickle en runtime)."""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from app.core import contracts as c
from app.core.settings import module_path

CUTOFF_DATE = date(2020, 6, 3)
EXPECTED_NOBS = 623

SERIES_FILENAME = "serie_diaria_y_canales.csv"
RANKING_VAL_FILENAME = "md3_ranking_validacion.csv"
METRICS_TEST_FILENAME = "md3_metricas_test.csv"
FORECAST_VAL_FILENAME = "md3_pronosticos_validacion.csv"
FORECAST_TEST_FILENAME = "md3_pronosticos_test.csv"
RESIDUALS_FILENAME = "md3_diagnosticos_residuos.csv"
STATE_FILENAME = "md3_sarima_state.json"

REQUIRED_EVIDENCE_FILES = (
    SERIES_FILENAME,
    RANKING_VAL_FILENAME,
    METRICS_TEST_FILENAME,
    FORECAST_VAL_FILENAME,
    FORECAST_TEST_FILENAME,
    RESIDUALS_FILENAME,
)

BASE_LIMITATIONS = [
    "El objetivo es recuento diario de registros de transacción, no ventas monetarias ni demanda real con stock.",
    "Corte de entrenamiento fijo el 2020-06-03 (623 días); no se reentrena ni se proyecta fuera del horizonte de 7 días.",
]

RETROSPECTIVE_LIMITATION = (
    "Test retrospectivo: la partición de test fue inspeccionada antes de la revisión v3 del protocolo; "
    "describe desempeño histórico y no reajusta la selección del modelo."
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class Md3Bundle:
    """Artefactos MD3 verificados y cargados en memoria."""

    root: Path
    state: dict[str, Any]
    state_sha256: str
    series_sha256: str
    evidence_sha256: dict[str, str]
    daily_series: list[c.Point]
    ranking_val: list[dict[str, str]]
    metrics_test: list[dict[str, str]]
    forecasts_val: list[dict[str, str]]
    forecasts_test: list[dict[str, str]]
    residuals_diag: list[dict[str, str]]


class Md3ArtifactStore:
    """Gestiona la validación, procedencia y carga diferida de artefactos MD3."""

    def __init__(self) -> None:
        self._cached_root: Path | None = None
        self._cached_bundle: Md3Bundle | None = None

    def _resolve_root(self) -> Path | None:
        try:
            return module_path("md3")
        except ValueError:
            return None

    def _resolve_evidence_dir(self, root: Path) -> Path | None:
        for candidate in (root / "evidencias" / "md3", root / "evidencias", root):
            if all((candidate / name).is_file() for name in REQUIRED_EVIDENCE_FILES):
                return candidate
        return None

    def _resolve_sarima_pkl(self, root: Path) -> Path | None:
        for candidate in (
            root / "modelos" / "md3" / "modelos" / "SARIMA_101_011_7.pkl",
            root / "modelos" / "SARIMA_101_011_7.pkl",
        ):
            if candidate.is_file():
                return candidate
        return None

    def check_availability(self) -> c.ModuleStatus:
        root = self._resolve_root()
        if root is None or not root.is_dir():
            return c.ModuleStatus(
                available=False,
                reason="Recursos privados MD3 no configurados (HM_ARTIFACT_ROOT)",
            )
        state_path = root / STATE_FILENAME
        if not state_path.is_file():
            return c.ModuleStatus(
                available=False,
                reason="Estado preparado md3_sarima_state.json pendiente de generación",
            )
        if self._resolve_evidence_dir(root) is None:
            return c.ModuleStatus(
                available=False,
                reason="Faltan archivos de evidencia MD3 requeridos",
            )
        try:
            self.load()
        except Exception:
            return c.ModuleStatus(
                available=False,
                reason="Artefactos MD3 inválidos o incompatibles en verificación",
            )
        return c.ModuleStatus(available=True)

    def _read_csv(self, path: Path) -> list[dict[str, str]]:
        with path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    def _validate_state(self, root: Path, state: dict[str, Any]) -> None:
        required_keys = {
            "schema_version",
            "source_pkl_sha256",
            "model",
            "artifact_version",
            "cutoff_date",
            "nobs",
            "horizon",
            "state_dim",
            "predicted_state",
            "design",
            "transition",
            "state_intercept",
            "obs_intercept",
        }
        if not required_keys <= state.keys():
            raise ValueError("Esquema incompleto en md3_sarima_state.json")
        if state["model"] != "SARIMA_101_011_7" or int(state["nobs"]) != EXPECTED_NOBS:
            raise ValueError("Metadatos incompatibles en md3_sarima_state.json")
        if state["cutoff_date"] != CUTOFF_DATE.isoformat() or int(state["horizon"]) != 7:
            raise ValueError("Corte u horizonte incompatible en md3_sarima_state.json")

        pkl_path = self._resolve_sarima_pkl(root)
        if pkl_path is not None and sha256_file(pkl_path) != state["source_pkl_sha256"]:
            raise ValueError("El SHA-256 de SARIMA_101_011_7.pkl no coincide con el estado preparado")

    def load(self) -> Md3Bundle:
        root = self._resolve_root()
        if root is None or not root.is_dir():
            raise FileNotFoundError("HM_ARTIFACT_ROOT no configurado para md3")

        if self._cached_bundle is not None and self._cached_root == root:
            return self._cached_bundle

        state_path = root / STATE_FILENAME
        evid_dir = self._resolve_evidence_dir(root)
        if not state_path.is_file() or evid_dir is None:
            raise FileNotFoundError("Artefactos MD3 incompletos")

        state = json.loads(state_path.read_text(encoding="utf-8"))
        self._validate_state(root, state)

        evidence_sha256 = {
            name: sha256_file(evid_dir / name) for name in REQUIRED_EVIDENCE_FILES
        }

        series_rows = self._read_csv(evid_dir / SERIES_FILENAME)
        admissible = [
            c.Point(date=date.fromisoformat(row["fecha"]), value=float(row["registros"]))
            for row in series_rows
            if date.fromisoformat(row["fecha"]) <= CUTOFF_DATE
        ]
        if len(admissible) != EXPECTED_NOBS or admissible[-1].date != CUTOFF_DATE:
            raise ValueError("Serie diaria incompatible con corte 2020-06-03 y 623 días")

        bundle = Md3Bundle(
            root=root,
            state=state,
            state_sha256=sha256_file(state_path),
            series_sha256=evidence_sha256[SERIES_FILENAME],
            evidence_sha256=evidence_sha256,
            daily_series=admissible,
            ranking_val=self._read_csv(evid_dir / RANKING_VAL_FILENAME),
            metrics_test=self._read_csv(evid_dir / METRICS_TEST_FILENAME),
            forecasts_val=self._read_csv(evid_dir / FORECAST_VAL_FILENAME),
            forecasts_test=self._read_csv(evid_dir / FORECAST_TEST_FILENAME),
            residuals_diag=self._read_csv(evid_dir / RESIDUALS_FILENAME),
        )
        self._cached_root = root
        self._cached_bundle = bundle
        return bundle

    def public_artifacts(self) -> list[c.Metadata]:
        if not self.check_availability().available:
            return []
        bundle = self.load()
        return [
            c.Metadata(
                model="SARIMA_101_011_7",
                artifact_version=str(bundle.state["artifact_version"]),
                source="hm-md3-sarima-refit-623",
                sha256=str(bundle.state["source_pkl_sha256"]),
                unit="registros diarios",
                period_start=bundle.daily_series[0].date,
                period_end=CUTOFF_DATE,
                partition="entrenamiento",
                sample_size=EXPECTED_NOBS,
                limitations=list(BASE_LIMITATIONS),
                provisional=False,
            ),
            c.Metadata(
                model="serie-diaria-hm",
                artifact_version="md3-v3",
                source="hm-md3-serie-diaria-preparada",
                sha256=bundle.series_sha256,
                unit="registros diarios",
                period_start=bundle.daily_series[0].date,
                period_end=CUTOFF_DATE,
                partition="desarrollo",
                sample_size=len(bundle.daily_series),
                limitations=[BASE_LIMITATIONS[0]],
                provisional=False,
            ),
            c.Metadata(
                model="evaluacion-md3-v3",
                artifact_version="md3-v3-semana12",
                source="hm-md3-evidencias-validacion-y-test-retrospectivo",
                sha256=bundle.evidence_sha256[METRICS_TEST_FILENAME],
                unit="registros diarios",
                period_start=date(2020, 2, 15),
                period_end=date(2020, 9, 16),
                partition="test_retrospectivo",
                sample_size=105,
                limitations=[*BASE_LIMITATIONS, RETROSPECTIVE_LIMITATION],
                provisional=False,
            ),
        ]

"""Carga validada y caché en memoria de artefactos privados MD3 (sin pickle en runtime).

Nota de integridad: las comprobaciones de esquema JSON, coherencia CSV y hashes
locales verifican consistencia interna respecto a los archivos recibidos, pero no
sustituyen una referencia de integridad independiente y confiable.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.core import contracts as c
from app.core.settings import module_path

SERIES_START_DATE = date(2018, 9, 20)
CUTOFF_DATE = date(2020, 6, 3)
EXPECTED_NOBS = 623
EXPECTED_STATE_DIM = 16
EXPECTED_ORDER = [1, 0, 1]
EXPECTED_SEASONAL_ORDER = [0, 1, 1, 7]
EXPECTED_FORECAST_DATES = [
    (CUTOFF_DATE + timedelta(days=step)).isoformat() for step in range(1, 8)
]
EXPECTED_VAL_ORIGINS = [date(2020, 2, 14) + timedelta(days=7 * w) for w in range(15)]
EXPECTED_TEST_ORIGINS = [date(2020, 6, 3) + timedelta(days=7 * w) for w in range(15)]
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
PARITY_TOLERANCE = 1e-9
METRIC_TOLERANCE = 1e-6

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


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _finite_float(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Tipo numérico inválido en {label}")
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"Valor no finito en {label}")
    return fval


def _validate_vector(vec: Any, length: int, label: str) -> list[float]:
    if not isinstance(vec, list) or len(vec) != length:
        raise ValueError(f"Dimensión inválida en {label}: se esperaba {length}")
    return [_finite_float(item, f"{label}[{idx}]") for idx, item in enumerate(vec)]


def _validate_square_matrix(mat: Any, dim: int, label: str) -> list[list[float]]:
    if not isinstance(mat, list) or len(mat) != dim:
        raise ValueError(f"Dimensión de filas inválida en {label}: se esperaba {dim}")
    return [_validate_vector(row, dim, f"{label}[{idx}]") for idx, row in enumerate(mat)]


def run_kalman_rollout(state_payload: dict[str, Any], horizon: int) -> list[float]:
    """Ejecuta la iteración espacio-estado Kalman (Z*x + d, x' = T*x + c)."""
    design: list[float] = state_payload["design"]
    transition: list[list[float]] = state_payload["transition"]
    state_intercept: list[float] = state_payload["state_intercept"]
    obs_intercept: float = float(state_payload["obs_intercept"])
    state: list[float] = [float(v) for v in state_payload["predicted_state"]]
    dim = len(state)

    predictions: list[float] = []
    for step in range(horizon):
        y_hat = math.fsum(z * s for z, s in zip(design, state)) + obs_intercept
        if not math.isfinite(y_hat) or y_hat < 0:
            raise ValueError(f"Pronóstico inválido en paso {step + 1}")
        predictions.append(y_hat)
        state = [
            math.fsum(transition[i][j] * state[j] for j in range(dim)) + state_intercept[i]
            for i in range(dim)
        ]
    return predictions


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

    def _resolve_model_base(self, root: Path) -> Path | None:
        for candidate in (root / "modelos" / "md3", root):
            if (candidate / "modelos" / "SARIMA_101_011_7.pkl").is_file():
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
            rows = list(csv.DictReader(handle))
        if not rows:
            raise ValueError(f"CSV vacío: {path.name}")
        return rows

    def _verify_evidence_manifest(self, evid_dir: Path, evidence_sha256: dict[str, str]) -> None:
        manifest_path = evid_dir / "manifest_exportacion.json"
        if not manifest_path.is_file():
            return
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        raw_entries = manifest.get("archivos")
        if not isinstance(raw_entries, list) or not raw_entries:
            raise ValueError("manifest_exportacion.json de evidencias inválido o vacío")

        evid_resolved = evid_dir.resolve()
        entries: dict[str, dict[str, Any]] = {}
        for entry in raw_entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("ruta"), str):
                raise ValueError("Entrada inválida en manifest_exportacion.json de evidencias")
            rel = entry["ruta"]
            parts = rel.replace("\\", "/").split("/")
            if rel.startswith(("/", "\\")) or any(p in ("", ".", "..") for p in parts):
                raise ValueError(f"Ruta prohibida en manifiesto de evidencias: {rel}")
            resolved = (evid_resolved / Path(*parts)).resolve()
            if resolved == evid_resolved or evid_resolved not in resolved.parents:
                raise ValueError(f"Ruta fuera de evidencias en manifiesto: {rel}")
            entries[rel] = entry

        missing = [name for name in REQUIRED_EVIDENCE_FILES if name not in entries]
        if missing:
            raise ValueError(f"Manifiesto de evidencias omite archivos obligatorios: {', '.join(missing)}")

        for name, actual_sha in evidence_sha256.items():
            expected_sha = str(entries[name]["sha256"])
            if actual_sha != expected_sha:
                raise ValueError(f"Integridad SHA-256 fallida para {name}")
            if (evid_dir / name).stat().st_size != int(entries[name]["tamano_bytes"]):
                raise ValueError(f"Tamaño inesperado para {name}")

    def _validate_state(
        self,
        root: Path,
        state: Any,
        forecasts_test: list[dict[str, str]],
    ) -> dict[str, Any]:
        if not isinstance(state, dict):
            raise ValueError("El estado SARIMA debe ser un objeto JSON")

        required_keys = {
            "schema_version",
            "source_pkl_sha256",
            "model",
            "artifact_version",
            "order",
            "seasonal_order",
            "frequency",
            "series_start",
            "cutoff_date",
            "forecast_dates",
            "nobs",
            "horizon",
            "state_dim",
            "predicted_state",
            "design",
            "transition",
            "state_intercept",
            "obs_intercept",
            "verified_forecast_7",
        }
        if not required_keys <= state.keys():
            raise ValueError("Esquema incompleto en md3_sarima_state.json")

        if state["schema_version"] != "md3-state-1.0":
            raise ValueError("Versión de esquema no soportada en md3_sarima_state.json")
        if state["model"] != "SARIMA_101_011_7":
            raise ValueError("Modelo inesperado en md3_sarima_state.json")
        if state["order"] != EXPECTED_ORDER or state["seasonal_order"] != EXPECTED_SEASONAL_ORDER:
            raise ValueError("Orden SARIMA incompatible en md3_sarima_state.json")
        if state["frequency"] != "D" or state["series_start"] != SERIES_START_DATE.isoformat():
            raise ValueError("Frecuencia o inicio de serie incompatible en md3_sarima_state.json")
        if state["cutoff_date"] != CUTOFF_DATE.isoformat():
            raise ValueError("Fecha de corte incompatible en md3_sarima_state.json")
        if state["forecast_dates"] != EXPECTED_FORECAST_DATES:
            raise ValueError("Fechas de pronóstico incompatibles en md3_sarima_state.json")
        if not _is_int(state["nobs"]) or state["nobs"] != EXPECTED_NOBS:
            raise ValueError("nobs incompatible en md3_sarima_state.json")
        if not _is_int(state["horizon"]) or state["horizon"] != 7:
            raise ValueError("Horizonte incompatible en md3_sarima_state.json")

        src_sha = state["source_pkl_sha256"]
        if not isinstance(src_sha, str) or not SHA256_RE.match(src_sha):
            raise ValueError("SHA-256 de origen inválido en md3_sarima_state.json")

        dim = state["state_dim"]
        if not _is_int(dim) or dim != EXPECTED_STATE_DIM:
            raise ValueError("state_dim incompatible en md3_sarima_state.json")

        predicted_state = _validate_vector(state["predicted_state"], dim, "predicted_state")
        design = _validate_vector(state["design"], dim, "design")
        state_intercept = _validate_vector(state["state_intercept"], dim, "state_intercept")
        transition = _validate_square_matrix(state["transition"], dim, "transition")
        obs_intercept = _finite_float(state["obs_intercept"], "obs_intercept")
        verified_fc = _validate_vector(state["verified_forecast_7"], 7, "verified_forecast_7")
        if any(v < 0 for v in verified_fc):
            raise ValueError("verified_forecast_7 contiene valores negativos")

        normalized_state = {
            **state,
            "predicted_state": predicted_state,
            "design": design,
            "state_intercept": state_intercept,
            "transition": transition,
            "obs_intercept": obs_intercept,
            "verified_forecast_7": verified_fc,
        }

        rollout = run_kalman_rollout(normalized_state, 7)
        if max(abs(a - b) for a, b in zip(rollout, verified_fc)) > PARITY_TOLERANCE:
            raise ValueError("El estado Kalman no reproduce verified_forecast_7")

        # Contrastar con md3_pronosticos_test.csv para el origen congelado 2020-06-03
        test_origin_rows = sorted(
            (
                r
                for r in forecasts_test
                if r.get("modelo") == "SARIMA_101_011_7" and r.get("origen") == CUTOFF_DATE.isoformat()
            ),
            key=lambda r: int(r["paso"]),
        )
        if len(test_origin_rows) != 7:
            raise ValueError("Faltan las 7 filas de contraste para 2020-06-03 en md3_pronosticos_test.csv")
        csv_steps = [int(r["paso"]) for r in test_origin_rows]
        csv_dates = [r["objetivo"] for r in test_origin_rows]
        if csv_steps != [1, 2, 3, 4, 5, 6, 7]:
            raise ValueError(f"Pasos de contraste inválidos para 2020-06-03: {csv_steps}")
        if csv_dates != EXPECTED_FORECAST_DATES:
            raise ValueError(f"Fechas objetivo de contraste inválidas para 2020-06-03: {csv_dates}")
        csv_preds = [_finite_float(float(r["prediccion"]), "csv test prediccion") for r in test_origin_rows]
        if max(abs(a - b) for a, b in zip(rollout, csv_preds)) > PARITY_TOLERANCE:
            raise ValueError("Paridad rota entre estado Kalman y md3_pronosticos_test.csv")

        model_base = self._resolve_model_base(root)
        if model_base is not None:
            pkl_path = model_base / "modelos" / "SARIMA_101_011_7.pkl"
            if sha256_file(pkl_path) != src_sha:
                raise ValueError("El SHA-256 de SARIMA_101_011_7.pkl no coincide con el estado preparado")
            manifest_path = model_base / "manifest_exportacion.json"
            if manifest_path.is_file():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                entries = {e["ruta"]: e["sha256"] for e in manifest.get("archivos", [])}
                if entries.get("modelos/SARIMA_101_011_7.pkl") != src_sha:
                    raise ValueError("El manifiesto del modelo no concilia con source_pkl_sha256")

        return normalized_state

    def _validate_daily_series(
        self, series_rows: list[dict[str, str]]
    ) -> tuple[list[c.Point], dict[date, float]]:
        all_dates: list[date] = []
        series_by_date: dict[date, float] = {}
        admissible: list[c.Point] = []
        for row in series_rows:
            if "fecha" not in row or "registros" not in row:
                raise ValueError("Columnas inválidas en serie_diaria_y_canales.csv")
            d = date.fromisoformat(row["fecha"])
            val = _finite_float(float(row["registros"]), f"serie[{d}]")
            if val < 0:
                raise ValueError(f"Registro negativo en serie diaria para {d}")
            all_dates.append(d)
            series_by_date[d] = val
            if d <= CUTOFF_DATE:
                admissible.append(c.Point(date=d, value=val))

        if len(set(all_dates)) != len(all_dates):
            raise ValueError("Fechas duplicadas en serie_diaria_y_canales.csv")
        for prev, curr in zip(all_dates, all_dates[1:]):
            if (curr - prev) != timedelta(days=1):
                raise ValueError(f"Serie diaria discontinua o desordenada entre {prev} y {curr}")

        if len(admissible) != EXPECTED_NOBS:
            raise ValueError(f"Serie admisible requiere {EXPECTED_NOBS} días, tiene {len(admissible)}")
        if admissible[0].date != SERIES_START_DATE or admissible[-1].date != CUTOFF_DATE:
            raise ValueError("Rango admisible de la serie diaria incompatible")
        return admissible, series_by_date

    def _validate_forecasts_and_metrics(
        self,
        forecast_rows: list[dict[str, str]],
        summary_rows: list[dict[str, str]],
        *,
        summary_model_col: str,
        required_models: tuple[str, ...],
        expected_phase: str,
        expected_origins: list[date],
        series_by_date: dict[date, float],
    ) -> None:
        by_model: dict[str, list[dict[str, str]]] = {}
        for row in forecast_rows:
            if row.get("fase") != expected_phase:
                raise ValueError(f"Fase inesperada en pronósticos ({expected_phase}): {row.get('fase')}")
            model = row["modelo"]
            by_model.setdefault(model, []).append(row)

        summary_by_model = {r[summary_model_col]: r for r in summary_rows}
        for model in required_models:
            if model not in by_model:
                raise ValueError(f"Faltan predicciones de {model} en fase {expected_phase}")
            if model not in summary_by_model:
                raise ValueError(f"Faltan métricas agregadas de {model} en fase {expected_phase}")

        for model, mrows in by_model.items():
            if len(mrows) != 105:
                raise ValueError(f"Se esperaban 105 predicciones para {model} ({expected_phase}), hay {len(mrows)}")
            targets = [date.fromisoformat(r["objetivo"]) for r in mrows]
            if len(set(targets)) != len(targets):
                raise ValueError(f"Fechas objetivo duplicadas para {model} ({expected_phase})")

            by_origin: dict[date, list[dict[str, str]]] = {}
            for r in mrows:
                orig = date.fromisoformat(r["origen"])
                by_origin.setdefault(orig, []).append(r)
            if sorted(by_origin.keys()) != expected_origins:
                raise ValueError(f"Orígenes rodantes no coinciden con las fechas congeladas para {model} ({expected_phase})")

            for orig, orows in by_origin.items():
                if len(orows) != 7:
                    raise ValueError(f"El origen {orig} de {model} ({expected_phase}) debe tener 7 pasos, tiene {len(orows)}")
                steps_sorted = sorted(int(r["paso"]) for r in orows)
                if steps_sorted != [1, 2, 3, 4, 5, 6, 7]:
                    raise ValueError(f"Pasos inválidos para {model} origen {orig} ({expected_phase}): {steps_sorted}")
                for r in orows:
                    step = int(r["paso"])
                    target_date = date.fromisoformat(r["objetivo"])
                    expected_target = orig + timedelta(days=step)
                    if target_date != expected_target:
                        raise ValueError(
                            f"Inconsistencia temporal en {model} ({expected_phase}): "
                            f"objetivo {target_date} != origen {orig} + {step} días"
                        )

            errors: list[float] = []
            for r in mrows:
                target_date = date.fromisoformat(r["objetivo"])
                obs = _finite_float(float(r["observado"]), f"{model} observado")
                pred = _finite_float(float(r["prediccion"]), f"{model} prediccion")
                if obs < 0 or pred < 0:
                    raise ValueError(f"Valores negativos en pronóstico de {model}")
                if target_date not in series_by_date:
                    raise ValueError(f"Fecha objetivo {target_date} ausente en serie_diaria_y_canales.csv")
                if abs(obs - series_by_date[target_date]) > PARITY_TOLERANCE:
                    raise ValueError(
                        f"Observado inconsistente con serie_diaria_y_canales.csv para {model} en {target_date}"
                    )
                errors.append(obs - pred)

            if model in summary_by_model:
                ref = summary_by_model[model]
                mae = sum(abs(e) for e in errors) / len(errors)
                rmse = math.sqrt(sum(e * e for e in errors) / len(errors))
                sesgo = sum(errors) / len(errors)
                if (
                    abs(mae - _finite_float(float(ref["mae"]), f"{model} mae")) > METRIC_TOLERANCE
                    or abs(rmse - _finite_float(float(ref["rmse"]), f"{model} rmse")) > METRIC_TOLERANCE
                    or abs(sesgo - _finite_float(float(ref["sesgo"]), f"{model} sesgo")) > METRIC_TOLERANCE
                ):
                    raise ValueError(f"Incoherencia entre métricas y predicciones de {model} ({expected_phase})")

    def _validate_residuals(self, residuals_rows: list[dict[str, str]]) -> None:
        by_model_lags: dict[str, set[int]] = {}
        for row in residuals_rows:
            model = row["modelo"]
            lag = int(row["lag"])
            n_obs = int(row["n"])
            pval = _finite_float(float(row["ljung_box_pvalue"]), f"ljung_box {model} lag {lag}")
            if n_obs != EXPECTED_NOBS or not (0.0 <= pval <= 1.0):
                raise ValueError(f"Diagnóstico de residuos inválido para {model} lag {lag}")
            by_model_lags.setdefault(model, set()).add(lag)

        for model in ("SARIMA_101_011_7", "ETS_tN_sN_d0"):
            if by_model_lags.get(model) != {7, 14, 21}:
                raise ValueError(f"Rezagos Ljung-Box incompletos para {model}")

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

        evidence_sha256 = {
            name: sha256_file(evid_dir / name) for name in REQUIRED_EVIDENCE_FILES
        }
        self._verify_evidence_manifest(evid_dir, evidence_sha256)

        series_rows = self._read_csv(evid_dir / SERIES_FILENAME)
        admissible, series_by_date = self._validate_daily_series(series_rows)

        ranking_val = self._read_csv(evid_dir / RANKING_VAL_FILENAME)
        metrics_test = self._read_csv(evid_dir / METRICS_TEST_FILENAME)
        forecasts_val = self._read_csv(evid_dir / FORECAST_VAL_FILENAME)
        forecasts_test = self._read_csv(evid_dir / FORECAST_TEST_FILENAME)
        residuals_diag = self._read_csv(evid_dir / RESIDUALS_FILENAME)

        self._validate_forecasts_and_metrics(
            forecasts_val,
            ranking_val,
            summary_model_col="name",
            required_models=("SARIMA_101_011_7", "ETS_tN_sN_d0"),
            expected_phase="validacion",
            expected_origins=EXPECTED_VAL_ORIGINS,
            series_by_date=series_by_date,
        )
        self._validate_forecasts_and_metrics(
            forecasts_test,
            metrics_test,
            summary_model_col="modelo",
            required_models=("SARIMA_101_011_7", "naive", "ETS_tN_sN_d0"),
            expected_phase="test",
            expected_origins=EXPECTED_TEST_ORIGINS,
            series_by_date=series_by_date,
        )
        self._validate_residuals(residuals_diag)

        raw_state = json.loads(state_path.read_text(encoding="utf-8"))
        validated_state = self._validate_state(root, raw_state, forecasts_test)

        bundle = Md3Bundle(
            root=root,
            state=validated_state,
            state_sha256=sha256_file(state_path),
            series_sha256=evidence_sha256[SERIES_FILENAME],
            evidence_sha256=evidence_sha256,
            daily_series=admissible,
            ranking_val=ranking_val,
            metrics_test=metrics_test,
            forecasts_val=forecasts_val,
            forecasts_test=forecasts_test,
            residuals_diag=residuals_diag,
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
                period_start=SERIES_START_DATE,
                period_end=date(2020, 9, 16),
                partition="no_aplica",
                sample_size=None,
                limitations=[
                    *BASE_LIMITATIONS,
                    RETROSPECTIVE_LIMITATION,
                    "Conjunto mixto de evidencias (desarrollo, validación y test retrospectivo); consultar la partición específica en cada métrica y serie.",
                ],
                provisional=False,
            ),
        ]

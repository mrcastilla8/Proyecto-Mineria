"""Auditoría y preparación offline segura de artefactos MD3.

Procedencia y modelo de confianza:
- Los artefactos privados (`SARIMA_101_011_7.pkl` y evidencias) proceden del
  entrenamiento offline del equipo (Grupo 2, protocolo MD3_v3, Python 3.13.18 /
  statsmodels 0.15.0) y nunca se versionan ni se deserializan en FastAPI.
- Un entorno virtual (`venv`) separa dependencias de Python, pero **no** ofrece
  aislamiento de seguridad frente a código arbitrario ejecutado por `pickle.load()`.
  La seguridad depende de confiar en la procedencia verificada del artefacto y,
  cuando corresponda, ejecutar este script bajo permisos restringidos o sandbox
  sin credenciales. El SHA-256 valida integridad frente al manifiesto local, no
  seguridad intrínseca de `pickle`.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import pickle
from datetime import date, datetime, timedelta, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from app.core.settings import module_path

SERIES_START_DATE = "2018-09-20"
CUTOFF_DATE = "2020-06-03"
EXPECTED_FREQUENCY = "D"
EXPECTED_ORDER = (1, 0, 1)
EXPECTED_SEASONAL_ORDER = (0, 1, 1, 7)
NOBS_EXPECTED = 623
HORIZON = 7
FORECAST_DATES = [
    (date.fromisoformat(CUTOFF_DATE) + timedelta(days=step)).isoformat()
    for step in range(1, HORIZON + 1)
]
TOLERANCE = 1e-9
SARIMA_MANIFEST_KEY = "modelos/SARIMA_101_011_7.pkl"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_md3_paths(root: Path) -> dict[str, Path]:
    """Localiza modelos y evidencias soportando estructura plana o anidada de ZIP."""
    model_candidates = [root / "modelos" / "md3", root]
    evid_candidates = [root / "evidencias" / "md3", root / "evidencias", root]

    model_dir = next(
        (p for p in model_candidates if (p / "modelos" / "SARIMA_101_011_7.pkl").is_file()),
        None,
    )
    if model_dir is None:
        raise FileNotFoundError("No se encontró modelos/SARIMA_101_011_7.pkl dentro de md3")

    evid_dir = next(
        (p for p in evid_candidates if (p / "serie_diaria_y_canales.csv").is_file()),
        None,
    )
    if evid_dir is None:
        raise FileNotFoundError("No se encontró serie_diaria_y_canales.csv dentro de md3")

    return {
        "model_base": model_dir,
        "manifest": model_dir / "manifest_exportacion.json",
        "sarima_pkl": model_dir / "modelos" / "SARIMA_101_011_7.pkl",
        "ets_pkl": model_dir / "modelos" / "ETS_tN_sN_d0.pkl",
        "estado_modelos": model_dir / "modelos" / "estado_modelos.json",
        "baseline_estado": model_dir / "modelos" / "baseline_estado.json",
        "evid_dir": evid_dir,
        "output_state": root / "md3_sarima_state.json",
    }


def _safe_manifest_path(base_dir: Path, rel_path: Any) -> Path:
    """Resuelve una ruta relativa de manifiesto rechazando escapes o rutas absolutas."""
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise ValueError("Ruta vacía o inválida en manifest_exportacion.json")
    if rel_path.startswith(("/", "\\")) or PureWindowsPath(rel_path).is_absolute() or PurePosixPath(rel_path).is_absolute():
        raise ValueError(f"Ruta absoluta rechazada en manifest_exportacion.json: {rel_path}")
    normalized_parts = rel_path.replace("\\", "/").split("/")
    if any(part in ("", ".", "..") for part in normalized_parts):
        raise ValueError(f"Ruta con segmentos prohibidos en manifest_exportacion.json: {rel_path}")

    base_resolved = base_dir.resolve()
    candidate = (base_resolved / Path(*normalized_parts)).resolve()
    if candidate == base_resolved or base_resolved not in candidate.parents:
        raise ValueError(f"Ruta fuera del directorio autorizado en manifest_exportacion.json: {rel_path}")
    return candidate


def _verify_manifest_hashes(paths: dict[str, Path]) -> dict[str, str]:
    if not paths["manifest"].is_file():
        raise FileNotFoundError("Falta manifest_exportacion.json para verificar procedencia antes de deserializar")

    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    entries = manifest.get("archivos")
    if not isinstance(entries, list) or not entries:
        raise ValueError("manifest_exportacion.json no contiene entradas válidas")

    recorded: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or "ruta" not in entry:
            raise ValueError("Entrada inválida en manifest_exportacion.json")
        rel_path = entry["ruta"]
        _safe_manifest_path(paths["model_base"], rel_path)
        recorded[str(rel_path)] = entry

    if SARIMA_MANIFEST_KEY not in recorded:
        raise ValueError(f"{SARIMA_MANIFEST_KEY} no está incluido en manifest_exportacion.json")

    verified: dict[str, str] = {}
    for rel_path, entry in recorded.items():
        candidate = _safe_manifest_path(paths["model_base"], rel_path)
        if not candidate.is_file():
            raise FileNotFoundError(f"Falta archivo declarado en manifiesto: {rel_path}")
        expected_size = int(entry["tamano_bytes"])
        actual_size = candidate.stat().st_size
        if actual_size != expected_size:
            raise ValueError(f"Tamaño inválido para {rel_path}: {actual_size} != {expected_size}")
        expected_sha = str(entry["sha256"])
        actual_sha = sha256_file(candidate)
        if actual_sha != expected_sha:
            raise ValueError(f"SHA-256 inválido para {rel_path}: {actual_sha} != {expected_sha}")
        verified[rel_path] = actual_sha
    return verified


def _load_and_verify_daily_series(series_csv: Path, baseline_json: Path) -> list[float]:
    with series_csv.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    admissible_dates: list[date] = []
    admissible_values: list[float] = []
    cutoff = date.fromisoformat(CUTOFF_DATE)
    for row in rows:
        d = date.fromisoformat(row["fecha"])
        val = float(row["registros"])
        if not math.isfinite(val) or val < 0:
            raise ValueError(f"Valor inválido en serie diaria para {d}")
        if d <= cutoff:
            admissible_dates.append(d)
            admissible_values.append(val)

    if len(admissible_dates) != NOBS_EXPECTED:
        raise ValueError(f"Observaciones admisibles esperadas={NOBS_EXPECTED}, encontradas={len(admissible_dates)}")
    if admissible_dates[0].isoformat() != SERIES_START_DATE or admissible_dates[-1].isoformat() != CUTOFF_DATE:
        raise ValueError(
            f"Rango de serie incompatible: {admissible_dates[0]}..{admissible_dates[-1]}"
        )
    for prev, curr in zip(admissible_dates, admissible_dates[1:]):
        if (curr - prev) != timedelta(days=1):
            raise ValueError(f"Brecha o duplicado de frecuencia diaria entre {prev} y {curr}")

    if baseline_json.is_file():
        baseline = json.loads(baseline_json.read_text(encoding="utf-8"))
        if baseline.get("fecha_ultimo_registro_entrenamiento") != CUTOFF_DATE:
            raise ValueError("Corte de baseline_estado.json no coincide con 2020-06-03")
        if int(baseline.get("n_dias_entrenamiento", -1)) != NOBS_EXPECTED:
            raise ValueError("n_dias_entrenamiento de baseline_estado.json no coincide con 623")
        last_28 = [float(v) for v in baseline.get("ultimos_28_registros", [])]
        if len(last_28) != 28 or last_28 != admissible_values[-28:]:
            raise ValueError("Los últimos 28 días de baseline_estado.json no concilian con la serie diaria")

    return admissible_values


def _extract_sarima_state(
    pkl_path: Path,
    expected_csv: Path,
    admissible_values: list[float],
) -> dict[str, Any]:
    # Deserialización aislada tras validar tamaño y SHA-256 en manifest_exportacion.json.
    with pkl_path.open("rb") as handle:
        result = pickle.load(handle)

    nobs = int(result.nobs)
    if nobs != NOBS_EXPECTED:
        raise ValueError(f"nobs inesperado en SARIMA: {nobs} != {NOBS_EXPECTED}")

    order = tuple(int(x) for x in result.model.order)
    seasonal_order = tuple(int(x) for x in result.model.seasonal_order)
    trend = getattr(result.model, "trend", None)
    if order != EXPECTED_ORDER:
        raise ValueError(f"Orden SARIMA inesperado: {order} != {EXPECTED_ORDER}")
    if seasonal_order != EXPECTED_SEASONAL_ORDER:
        raise ValueError(f"Orden estacional SARIMA inesperado: {seasonal_order} != {EXPECTED_SEASONAL_ORDER}")
    if trend not in ("n", None):
        raise ValueError(f"Tendencia SARIMA inesperada: {trend}")

    endog = [float(x) for x in result.model.endog[:, 0]]
    if len(endog) != NOBS_EXPECTED or max(abs(a - b) for a, b in zip(endog, admissible_values)) > TOLERANCE:
        raise ValueError("La serie endógena del Pickle SARIMA no concilia con los 623 días de serie_diaria_y_canales.csv")

    fc_statsmodels = [float(x) for x in result.forecast(steps=HORIZON)]
    if len(fc_statsmodels) != HORIZON or any(not math.isfinite(v) or v < 0 for v in fc_statsmodels):
        raise ValueError("Pronóstico SARIMA inválido o no finito")

    ssm = result.model.ssm
    transition = [[float(v) for v in row] for row in ssm["transition", :, :, 0]]
    design = [float(v) for v in ssm["design", 0, :, 0]]
    state_intercept = [float(v) for v in ssm["state_intercept", :, 0]]
    obs_intercept = float(ssm["obs_intercept", 0, 0])
    predicted_state = [float(v) for v in result.predicted_state[:, -1]]

    # Verificar paridad exacta de la iteración espacio-estado pura
    state = list(predicted_state)
    rollout: list[float] = []
    for _ in range(HORIZON):
        y_hat = math.fsum(z * s for z, s in zip(design, state)) + obs_intercept
        rollout.append(y_hat)
        state = [
            math.fsum(t_row[j] * state[j] for j in range(len(state))) + state_intercept[i]
            for i, t_row in enumerate(transition)
        ]

    max_diff_ssm = max(abs(a - b) for a, b in zip(fc_statsmodels, rollout))
    if max_diff_ssm > TOLERANCE:
        raise ValueError(f"Desviación estado-espacio excede tolerancia: {max_diff_ssm}")

    with expected_csv.open(encoding="utf-8", newline="") as handle:
        csv_rows = sorted(
            (
                row
                for row in csv.DictReader(handle)
                if row["modelo"] == "SARIMA_101_011_7" and row["origen"] == CUTOFF_DATE
            ),
            key=lambda r: int(r["paso"]),
        )
    if len(csv_rows) != HORIZON:
        raise ValueError(f"Se esperaban {HORIZON} filas de contraste en {expected_csv.name}")

    csv_dates = [row["objetivo"] for row in csv_rows]
    csv_steps = [int(row["paso"]) for row in csv_rows]
    if csv_dates != FORECAST_DATES or csv_steps != list(range(1, HORIZON + 1)):
        raise ValueError(f"Fechas o pasos de pronóstico inesperados: {csv_dates} / {csv_steps}")

    csv_preds = [float(row["prediccion"]) for row in csv_rows]
    max_diff_csv = max(abs(a - b) for a, b in zip(rollout, csv_preds))
    if max_diff_csv > TOLERANCE:
        raise ValueError(f"Desviación frente a md3_pronosticos_test.csv: {max_diff_csv}")

    return {
        "model": "SARIMA_101_011_7",
        "artifact_version": "md3-v3-refit-623",
        "order": list(order),
        "seasonal_order": list(seasonal_order),
        "frequency": EXPECTED_FREQUENCY,
        "series_start": SERIES_START_DATE,
        "cutoff_date": CUTOFF_DATE,
        "forecast_dates": FORECAST_DATES,
        "nobs": nobs,
        "horizon": HORIZON,
        "param_names": list(result.model.param_names),
        "params": [float(v) for v in result.params],
        "state_dim": len(predicted_state),
        "predicted_state": predicted_state,
        "design": design,
        "transition": transition,
        "state_intercept": state_intercept,
        "obs_intercept": obs_intercept,
        "verified_forecast_7": rollout,
        "max_abs_diff_ssm": max_diff_ssm,
        "max_abs_diff_csv": max_diff_csv,
    }


def _verify_parquet_required(root: Path, series_csv: Path) -> bool:
    parquet_path = root / "dataset" / "transacciones_preparadas.parquet"
    if not parquet_path.is_file():
        raise FileNotFoundError(
            "Se solicitó --verify-parquet pero no existe dataset/transacciones_preparadas.parquet en md3"
        )
    import duckdb  # type: ignore[import-not-found]

    con = duckdb.connect()
    pq_rows = con.execute(
        f"SELECT strftime(CAST(t_dat AS DATE), '%Y-%m-%d') AS d, COUNT(*) AS n "
        f"FROM read_parquet('{parquet_path.as_posix()}') GROUP BY 1 ORDER BY 1"
    ).fetchall()
    with series_csv.open(encoding="utf-8", newline="") as handle:
        csv_rows = [(r["fecha"], int(r["registros"])) for r in csv.DictReader(handle)]
    if pq_rows != csv_rows:
        raise ValueError("Parquet transacciones_preparadas no concilia con serie_diaria_y_canales.csv")
    return True


def prepare_md3(root: Path | None = None, *, verify_parquet: bool = False) -> Path:
    resolved_root = root or module_path("md3")
    if resolved_root is None:
        raise RuntimeError("HM_ARTIFACT_ROOT no está configurado")

    if verify_parquet:
        parquet_path = resolved_root / "dataset" / "transacciones_preparadas.parquet"
        if not parquet_path.is_file():
            raise FileNotFoundError(
                "Se solicitó --verify-parquet pero no existe dataset/transacciones_preparadas.parquet en md3"
            )

    paths = resolve_md3_paths(resolved_root)
    verified_hashes = _verify_manifest_hashes(paths)
    admissible_values = _load_and_verify_daily_series(
        paths["evid_dir"] / "serie_diaria_y_canales.csv",
        paths["baseline_estado"],
    )
    state_payload = _extract_sarima_state(
        paths["sarima_pkl"],
        paths["evid_dir"] / "md3_pronosticos_test.csv",
        admissible_values,
    )
    parquet_checked = (
        _verify_parquet_required(resolved_root, paths["evid_dir"] / "serie_diaria_y_canales.csv")
        if verify_parquet
        else False
    )

    bundle = {
        "schema_version": "md3-state-1.0",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source_pkl_sha256": verified_hashes[SARIMA_MANIFEST_KEY],
        "verified_manifest_hashes": verified_hashes,
        "parquet_reconciled": parquet_checked,
        **state_payload,
    }
    paths["output_state"].write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    return paths["output_state"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepara y audita el artefacto MD3 sin pickle en runtime.")
    parser.add_argument(
        "--verify-parquet",
        action="store_true",
        help="Concilia transacciones_preparadas.parquet con serie_diaria_y_canales.csv (falla si falta el Parquet)",
    )
    args = parser.parse_args()
    out = prepare_md3(verify_parquet=args.verify_parquet)
    print(f"Artefacto MD3 preparado y verificado en: {out}")


if __name__ == "__main__":
    main()

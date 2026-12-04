"""Auditoría y preparación offline segura de artefactos MD3.

Deserializa `SARIMA_101_011_7.pkl` en un paso aislado (fuera del runtime API),
verifica integridad SHA-256 contra `manifest_exportacion.json`, comprueba paridad
exacta de pronóstico a 7 días y exporta el estado espacio-temporal sin pickle
(`md3_sarima_state.json`) en la carpeta privada configurada por `HM_ARTIFACT_ROOT`.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pickle
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.settings import module_path

CUTOFF_DATE = "2020-06-03"
NOBS_EXPECTED = 623
HORIZON = 7
TOLERANCE = 1e-9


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


def _verify_manifest_hashes(paths: dict[str, Path]) -> dict[str, str]:
    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    recorded = {entry["ruta"]: entry["sha256"] for entry in manifest["archivos"]}
    verified: dict[str, str] = {}
    for rel_path, expected_sha in recorded.items():
        candidate = paths["model_base"] / rel_path
        if not candidate.is_file():
            raise FileNotFoundError(f"Falta archivo declarado en manifiesto: {rel_path}")
        actual_sha = sha256_file(candidate)
        if actual_sha != expected_sha:
            raise ValueError(f"SHA-256 inválido para {rel_path}: {actual_sha} != {expected_sha}")
        verified[rel_path] = actual_sha
    return verified


def _extract_sarima_state(pkl_path: Path, expected_csv: Path) -> dict[str, Any]:
    with pkl_path.open("rb") as handle:
        result = pickle.load(handle)

    nobs = int(result.nobs)
    if nobs != NOBS_EXPECTED:
        raise ValueError(f"nobs inesperado en SARIMA: {nobs} != {NOBS_EXPECTED}")

    fc_statsmodels = [float(x) for x in result.forecast(steps=HORIZON)]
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
        y_hat = sum(z * s for z, s in zip(design, state)) + obs_intercept
        rollout.append(y_hat)
        state = [
            sum(t_row[j] * state[j] for j in range(len(state))) + state_intercept[i]
            for i, t_row in enumerate(transition)
        ]

    max_diff_ssm = max(abs(a - b) for a, b in zip(fc_statsmodels, rollout))
    if max_diff_ssm > TOLERANCE:
        raise ValueError(f"Desviación estado-espacio excede tolerancia: {max_diff_ssm}")

    with expected_csv.open(encoding="utf-8", newline="") as handle:
        csv_rows = [
            row
            for row in csv.DictReader(handle)
            if row["modelo"] == "SARIMA_101_011_7" and row["origen"] == CUTOFF_DATE
        ]
    if len(csv_rows) != HORIZON:
        raise ValueError(f"Se esperaban {HORIZON} filas de contraste en {expected_csv.name}")
    csv_preds = [float(row["prediccion"]) for row in csv_rows]
    max_diff_csv = max(abs(a - b) for a, b in zip(rollout, csv_preds))
    if max_diff_csv > TOLERANCE:
        raise ValueError(f"Desviación frente a md3_pronosticos_test.csv: {max_diff_csv}")

    return {
        "model": "SARIMA_101_011_7",
        "artifact_version": "md3-v3-refit-623",
        "cutoff_date": CUTOFF_DATE,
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


def _verify_parquet_if_requested(root: Path, series_csv: Path) -> bool:
    parquet_path = root / "dataset" / "transacciones_preparadas.parquet"
    if not parquet_path.is_file():
        return False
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

    paths = resolve_md3_paths(resolved_root)
    verified_hashes = _verify_manifest_hashes(paths)
    state_payload = _extract_sarima_state(paths["sarima_pkl"], paths["evid_dir"] / "md3_pronosticos_test.csv")
    parquet_checked = _verify_parquet_if_requested(resolved_root, paths["evid_dir"] / "serie_diaria_y_canales.csv") if verify_parquet else False

    bundle = {
        "schema_version": "md3-state-1.0",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source_pkl_sha256": verified_hashes["modelos/SARIMA_101_011_7.pkl"],
        "verified_manifest_hashes": verified_hashes,
        "parquet_reconciled": parquet_checked,
        **state_payload,
    }
    paths["output_state"].write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    return paths["output_state"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepara y audita el artefacto MD3 sin pickle en runtime.")
    parser.add_argument("--verify-parquet", action="store_true", help="Concilia transacciones_preparadas.parquet con serie_diaria_y_canales.csv")
    args = parser.parse_args()
    out = prepare_md3(verify_parquet=args.verify_parquet)
    print(f"Artefacto MD3 preparado y verificado en: {out}")


if __name__ == "__main__":
    main()

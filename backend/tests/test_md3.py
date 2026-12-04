"""Pruebas contractuales, de integridad y de paridad científica del módulo MD3."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import routes
from app.main import app
from app.modules.md3.prepare import prepare_md3


def _has_real_md3_artifacts() -> bool:
    root = os.environ.get("HM_ARTIFACT_ROOT")
    if not root:
        return False
    return (Path(root) / "md3" / "md3_sarima_state.json").is_file()


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _build_synthetic_md3_bundle(base_dir: Path) -> Path:
    """Crea una copia sintética estructuralmente válida solo para pruebas de integridad."""
    md3_dir = base_dir / "md3"
    evid_dir = md3_dir / "evidencias"
    evid_dir.mkdir(parents=True, exist_ok=True)

    # Serie diaria continua de 734 días (2018-09-20 .. 2020-09-22) para cubrir desarrollo, validación y test
    start = date(2018, 9, 20)
    series_rows = [
        {"fecha": (start + timedelta(days=i)).isoformat(), "registros": 100.0, "canal_1": 50, "canal_2": 50}
        for i in range(734)
    ]
    _write_csv(evid_dir / "serie_diaria_y_canales.csv", ["fecha", "registros", "canal_1", "canal_2"], series_rows)

    # Pronósticos validación (15 orígenes * 7 pasos = 105 filas)
    val_rows: list[dict[str, object]] = []
    val_start = date(2020, 2, 14)
    for model, pred in (("SARIMA_101_011_7", 100.0), ("ETS_tN_sN_d0", 90.0)):
        for w in range(15):
            origin = val_start + timedelta(days=7 * w)
            for step in range(1, 8):
                val_rows.append({
                    "fase": "validacion",
                    "origen": origin.isoformat(),
                    "objetivo": (origin + timedelta(days=step)).isoformat(),
                    "modelo": model,
                    "paso": step,
                    "observado": 100.0,
                    "prediccion": pred,
                    "prediccion_bruta": pred,
                })
    _write_csv(
        evid_dir / "md3_pronosticos_validacion.csv",
        ["fase", "origen", "objetivo", "modelo", "paso", "observado", "prediccion", "prediccion_bruta"],
        val_rows,
    )
    _write_csv(
        evid_dir / "md3_ranking_validacion.csv",
        ["name", "familia", "k", "tiempo_s", "mae", "rmse", "sesgo", "diferencia_mejor_pct", "empate_1pct", "seleccionado"],
        [
            {"name": "SARIMA_101_011_7", "familia": "SARIMA", "k": 11, "tiempo_s": 1, "mae": 0.0, "rmse": 0.0, "sesgo": 0.0, "diferencia_mejor_pct": 0.0, "empate_1pct": True, "seleccionado": True},
            {"name": "ETS_tN_sN_d0", "familia": "ETS", "k": 3, "tiempo_s": 1, "mae": 10.0, "rmse": 10.0, "sesgo": 10.0, "diferencia_mejor_pct": 10.0, "empate_1pct": False, "seleccionado": False},
            {"name": "naive", "familia": "BASELINE", "k": 0, "tiempo_s": 0, "mae": 12.0, "rmse": 12.0, "sesgo": 12.0, "diferencia_mejor_pct": 12.0, "empate_1pct": False, "seleccionado": False},
            {"name": "SARIMA_101_111_7", "familia": "SARIMA", "k": 12, "tiempo_s": 1, "mae": 1.0, "rmse": 1.0, "sesgo": 1.0, "diferencia_mejor_pct": 1.0, "empate_1pct": True, "seleccionado": False},
            {"name": "media28", "familia": "BASELINE", "k": 0, "tiempo_s": 0, "mae": 15.0, "rmse": 15.0, "sesgo": 15.0, "diferencia_mejor_pct": 15.0, "empate_1pct": False, "seleccionado": False},
            {"name": "media7", "familia": "BASELINE", "k": 0, "tiempo_s": 0, "mae": 16.0, "rmse": 16.0, "sesgo": 16.0, "diferencia_mejor_pct": 16.0, "empate_1pct": False, "seleccionado": False},
            {"name": "snaive7", "familia": "BASELINE", "k": 0, "tiempo_s": 0, "mae": 17.0, "rmse": 17.0, "sesgo": 17.0, "diferencia_mejor_pct": 17.0, "empate_1pct": False, "seleccionado": False},
        ],
    )

    # Pronósticos test (15 orígenes * 7 pasos = 105 filas)
    test_rows: list[dict[str, object]] = []
    test_origin_0 = date(2020, 6, 3)
    for model, pred in (("SARIMA_101_011_7", 100.0), ("naive", 95.0), ("ETS_tN_sN_d0", 90.0)):
        for w in range(15):
            origin = test_origin_0 + timedelta(days=7 * w)
            for step in range(1, 8):
                test_rows.append({
                    "fase": "test",
                    "origen": origin.isoformat(),
                    "objetivo": (origin + timedelta(days=step)).isoformat(),
                    "paso": step,
                    "modelo": model,
                    "observado": 100.0,
                    "prediccion": pred,
                    "prediccion_bruta": pred,
                })
    _write_csv(
        evid_dir / "md3_pronosticos_test.csv",
        ["fase", "origen", "objetivo", "paso", "modelo", "observado", "prediccion", "prediccion_bruta"],
        test_rows,
    )
    _write_csv(
        evid_dir / "md3_metricas_test.csv",
        ["modelo", "mae", "rmse", "sesgo"],
        [
            {"modelo": "SARIMA_101_011_7", "mae": 0.0, "rmse": 0.0, "sesgo": 0.0},
            {"modelo": "naive", "mae": 5.0, "rmse": 5.0, "sesgo": 5.0},
            {"modelo": "ETS_tN_sN_d0", "mae": 10.0, "rmse": 10.0, "sesgo": 10.0},
        ],
    )
    _write_csv(
        evid_dir / "md3_diagnosticos_residuos.csv",
        ["modelo", "estado", "n", "lag", "acf", "ljung_box_stat", "ljung_box_pvalue"],
        [
            {"modelo": m, "estado": "OK", "n": 623, "lag": lag, "acf": 0.01, "ljung_box_stat": 1.0, "ljung_box_pvalue": 0.5}
            for m in ("SARIMA_101_011_7", "ETS_tN_sN_d0")
            for lag in (7, 14, 21)
        ],
    )

    # Estado Kalman identidad de 16 dimensiones que produce exactamente 100.0 en los 7 pasos
    dim = 16
    state = {
        "schema_version": "md3-state-1.0",
        "source_pkl_sha256": hashlib.sha256(b"synthetic-test-only").hexdigest(),
        "model": "SARIMA_101_011_7",
        "artifact_version": "synthetic-test",
        "order": [1, 0, 1],
        "seasonal_order": [0, 1, 1, 7],
        "frequency": "D",
        "series_start": "2018-09-20",
        "cutoff_date": "2020-06-03",
        "forecast_dates": [(date(2020, 6, 4) + timedelta(days=i)).isoformat() for i in range(7)],
        "nobs": 623,
        "horizon": 7,
        "state_dim": dim,
        "predicted_state": [100.0] + [0.0] * (dim - 1),
        "design": [1.0] + [0.0] * (dim - 1),
        "transition": [[1.0 if i == j else 0.0 for j in range(dim)] for i in range(dim)],
        "state_intercept": [0.0] * dim,
        "obs_intercept": 0.0,
        "verified_forecast_7": [100.0] * 7,
    }
    (md3_dir / "md3_sarima_state.json").write_text(json.dumps(state), encoding="utf-8")
    return md3_dir


def test_md3_unavailable_without_artifact_root(monkeypatch):
    monkeypatch.delenv("HM_ARTIFACT_ROOT", raising=False)
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        md3_status = health.json()["modules"]["md3"]
        assert md3_status["available"] is False
        assert "C:\\" not in (md3_status["reason"] or "")

        assert client.get("/api/v1/md3/serie").status_code == 503
        assert client.post("/api/v1/md3/pronosticar", json={"horizon": 7}).status_code == 503
        assert client.get("/api/v1/md3/evaluacion").status_code == 503


def test_md3_rejects_empty_artifact_dir(monkeypatch, tmp_path):
    (tmp_path / "md3").mkdir()
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    with TestClient(app) as client:
        health = client.get("/api/v1/health").json()
        assert health["modules"]["md3"]["available"] is False
        assert str(tmp_path) not in (health["modules"]["md3"]["reason"] or "")
        assert client.post("/api/v1/md3/pronosticar", json={"horizon": 7}).status_code == 503


def test_md3_input_validation_returns_422():
    with TestClient(app) as client:
        assert client.post("/api/v1/md3/pronosticar", json={"horizon": 14}).status_code == 422
        assert client.get("/api/v1/md3/serie?start=2020-06-04").status_code == 422
        assert client.get("/api/v1/md3/serie?start=2020-05-10&end=2020-05-01").status_code == 422
        assert client.get("/api/v1/md3/serie?start=2018-01-01&end=2020-06-03").status_code == 422


@pytest.mark.parametrize(
    "mutator",
    [
        "bad_schema_version",
        "bad_order",
        "bad_state_dim",
        "bad_matrix_shape",
        "nan_in_state",
        "broken_parity",
        "bad_sha_format",
    ],
)
def test_md3_rejects_tampered_sarima_state(monkeypatch, tmp_path, mutator):
    md3_dir = _build_synthetic_md3_bundle(tmp_path)
    state_path = md3_dir / "md3_sarima_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))

    if mutator == "bad_schema_version":
        state["schema_version"] = "md3-state-999"
    elif mutator == "bad_order":
        state["order"] = [2, 0, 1]
    elif mutator == "bad_state_dim":
        state["state_dim"] = 15
    elif mutator == "bad_matrix_shape":
        state["transition"][0] = state["transition"][0][:-1]
    elif mutator == "nan_in_state":
        state["predicted_state"][0] = math.nan
    elif mutator == "broken_parity":
        state["verified_forecast_7"][0] = 999.0
    elif mutator == "bad_sha_format":
        state["source_pkl_sha256"] = "not-a-sha"

    state_path.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))

    with TestClient(app) as client:
        health = client.get("/api/v1/health").json()
        assert health["modules"]["md3"]["available"] is False
        assert client.post("/api/v1/md3/pronosticar", json={"horizon": 7}).status_code == 503


@pytest.mark.parametrize(
    "corruption",
    [
        "date_gap",
        "duplicate_date",
        "metric_mismatch",
        "bad_step",
        "bad_target_date",
        "uneven_origin_count",
        "shifted_origins",
        "observed_mismatch",
        "incomplete_evidence_manifest",
    ],
)
def test_md3_rejects_corrupted_csv_evidence(monkeypatch, tmp_path, corruption):
    md3_dir = _build_synthetic_md3_bundle(tmp_path)
    evid_dir = md3_dir / "evidencias"

    if corruption in ("date_gap", "duplicate_date"):
        rows = list(csv.DictReader((evid_dir / "serie_diaria_y_canales.csv").open(encoding="utf-8")))
        if corruption == "date_gap":
            rows.pop(10)
        else:
            rows[10]["fecha"] = rows[9]["fecha"]
        _write_csv(evid_dir / "serie_diaria_y_canales.csv", ["fecha", "registros", "canal_1", "canal_2"], rows)
    elif corruption == "metric_mismatch":
        rows = list(csv.DictReader((evid_dir / "md3_metricas_test.csv").open(encoding="utf-8")))
        rows[0]["mae"] = "1234.5"
        _write_csv(evid_dir / "md3_metricas_test.csv", ["modelo", "mae", "rmse", "sesgo"], rows)
    elif corruption in ("bad_step", "bad_target_date", "uneven_origin_count", "shifted_origins"):
        fields = ["fase", "origen", "objetivo", "paso", "modelo", "observado", "prediccion", "prediccion_bruta"]
        rows = list(csv.DictReader((evid_dir / "md3_pronosticos_test.csv").open(encoding="utf-8")))
        if corruption == "bad_step":
            rows[0]["paso"] = "8"
        elif corruption == "bad_target_date":
            # Desplaza objetivo 1 día sin cambiar origen ni paso (rompe objetivo == origen + paso)
            rows[104]["objetivo"] = "2020-09-17"
        elif corruption == "uneven_origin_count":
            # Mueve la primera fila del segundo origen al primero (8 filas en origen 0, 6 en origen 1)
            rows[7]["origen"] = rows[0]["origen"]
        elif corruption == "shifted_origins":
            # Desplaza las 15 ventanas +1 día manteniendo pasos 1..7, objetivo=origen+paso y métricas idénticas
            for r in rows:
                r["origen"] = (date.fromisoformat(r["origen"]) + timedelta(days=1)).isoformat()
                r["objetivo"] = (date.fromisoformat(r["objetivo"]) + timedelta(days=1)).isoformat()
        _write_csv(evid_dir / "md3_pronosticos_test.csv", fields, rows)
    elif corruption == "observed_mismatch":
        # Altera un observado en test y ajusta las métricas agregadas para aislar la comprobación contra serie_diaria
        fields = ["fase", "origen", "objetivo", "paso", "modelo", "observado", "prediccion", "prediccion_bruta"]
        rows = list(csv.DictReader((evid_dir / "md3_pronosticos_test.csv").open(encoding="utf-8")))
        rows[0]["observado"] = "205.0"
        _write_csv(evid_dir / "md3_pronosticos_test.csv", fields, rows)
        m_rows = list(csv.DictReader((evid_dir / "md3_metricas_test.csv").open(encoding="utf-8")))
        sarima_errs = [float(r["observado"]) - float(r["prediccion"]) for r in rows if r["modelo"] == "SARIMA_101_011_7"]
        m_rows[0]["mae"] = str(sum(abs(e) for e in sarima_errs) / len(sarima_errs))
        m_rows[0]["rmse"] = str(math.sqrt(sum(e * e for e in sarima_errs) / len(sarima_errs)))
        m_rows[0]["sesgo"] = str(sum(sarima_errs) / len(sarima_errs))
        _write_csv(evid_dir / "md3_metricas_test.csv", ["modelo", "mae", "rmse", "sesgo"], m_rows)
    elif corruption == "incomplete_evidence_manifest":
        # Manifiesto de evidencias que omite archivos obligatorios
        target = evid_dir / "serie_diaria_y_canales.csv"
        (evid_dir / "manifest_exportacion.json").write_text(
            json.dumps({
                "archivos": [{
                    "ruta": "serie_diaria_y_canales.csv",
                    "tamano_bytes": target.stat().st_size,
                    "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                }]
            }),
            encoding="utf-8",
        )

    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    with TestClient(app) as client:
        assert client.get("/api/v1/health").json()["modules"]["md3"]["available"] is False
        assert client.get("/api/v1/md3/evaluacion").status_code == 503


@pytest.mark.parametrize(
    "malicious_path",
    [
        "../escape.pkl",
        "modelos/../../secret.txt",
        "/etc/passwd",
        "C:\\Windows\\System32\\cmd.exe",
    ],
)
def test_prepare_rejects_malicious_manifest_paths(tmp_path, malicious_path):
    md3_dir = tmp_path / "md3"
    modelos_dir = md3_dir / "modelos"
    evid_dir = md3_dir / "evidencias"
    modelos_dir.mkdir(parents=True)
    evid_dir.mkdir(parents=True)
    pkl_bytes = b"not-executed"
    (modelos_dir / "SARIMA_101_011_7.pkl").write_bytes(pkl_bytes)
    (evid_dir / "serie_diaria_y_canales.csv").write_text("fecha,registros\n", encoding="utf-8")
    (md3_dir / "manifest_exportacion.json").write_text(
        json.dumps({
            "archivos": [
                {
                    "ruta": "modelos/SARIMA_101_011_7.pkl",
                    "tamano_bytes": len(pkl_bytes),
                    "sha256": hashlib.sha256(pkl_bytes).hexdigest(),
                },
                {
                    "ruta": malicious_path,
                    "tamano_bytes": 1,
                    "sha256": "0" * 64,
                },
            ]
        }),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Ruta"):
        prepare_md3(md3_dir, verify_parquet=False)


def test_prepare_verify_parquet_fails_when_missing(tmp_path):
    md3_dir = tmp_path / "md3"
    modelos_dir = md3_dir / "modelos"
    evid_dir = md3_dir / "evidencias"
    modelos_dir.mkdir(parents=True)
    evid_dir.mkdir(parents=True)
    pkl_bytes = b"not-executed"
    (modelos_dir / "SARIMA_101_011_7.pkl").write_bytes(pkl_bytes)
    (md3_dir / "manifest_exportacion.json").write_text(
        json.dumps({
            "archivos": [{
                "ruta": "modelos/SARIMA_101_011_7.pkl",
                "tamano_bytes": len(pkl_bytes),
                "sha256": hashlib.sha256(pkl_bytes).hexdigest(),
            }]
        }),
        encoding="utf-8",
    )
    (evid_dir / "serie_diaria_y_canales.csv").write_text("fecha,registros\n", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="transacciones_preparadas.parquet"):
        prepare_md3(md3_dir, verify_parquet=True)


@pytest.mark.skipif(not _has_real_md3_artifacts(), reason="Requiere artefactos privados MD3 en HM_ARTIFACT_ROOT")
def test_md3_real_series_forecast_and_parity():
    root = Path(os.environ["HM_ARTIFACT_ROOT"]) / "md3"
    evid_dir = root / "evidencias" / "md3"
    if not evid_dir.is_dir():
        evid_dir = root / "evidencias"

    with (evid_dir / "md3_pronosticos_test.csv").open(encoding="utf-8", newline="") as handle:
        expected_fc = [
            (row["objetivo"], float(row["prediccion"]))
            for row in csv.DictReader(handle)
            if row["modelo"] == "SARIMA_101_011_7" and row["origen"] == "2020-06-03"
        ]
    assert len(expected_fc) == 7

    with TestClient(app) as client:
        assert "md3" in routes.providers
        health = client.get("/api/v1/health").json()
        assert health["modules"]["md3"]["available"] is True

        manifest = client.get("/api/v1/manifest").json()
        md3_artifacts = [a for a in manifest["artifacts"] if "hm-md3" in a["source"]]
        assert len(md3_artifacts) == 3
        eval_manifest = next(a for a in md3_artifacts if a["model"] == "evaluacion-md3-v3")
        assert eval_manifest["partition"] == "no_aplica"
        assert eval_manifest["sample_size"] is None
        for item in md3_artifacts:
            assert ":\\" not in item["source"]
            assert "/" not in item["source"]

        # Serie histórica completa hasta 2020-06-03
        full_series = client.get("/api/v1/md3/serie")
        assert full_series.status_code == 200
        s_payload = full_series.json()
        assert len(s_payload["data"]) == 623
        assert s_payload["data"][0]["date"] == "2018-09-20"
        assert s_payload["data"][-1]["date"] == "2020-06-03"
        assert s_payload["metadata"]["partition"] == "desarrollo"
        assert s_payload["metadata"]["unit"] == "registros diarios"

        # Filtro de rango válido
        sub_series = client.get("/api/v1/md3/serie?start=2020-05-01&end=2020-06-03")
        assert sub_series.status_code == 200
        assert len(sub_series.json()["data"]) == 34

        # Pronóstico real 7 días
        fc_resp = client.post("/api/v1/md3/pronosticar", json={"horizon": 7})
        assert fc_resp.status_code == 200
        fc_payload = fc_resp.json()
        assert fc_payload["metadata"]["model"] == "SARIMA_101_011_7"
        assert fc_payload["metadata"]["partition"] == "test_retrospectivo"
        assert len(fc_payload["data"]) == 7
        for point, (exp_date, exp_val) in zip(fc_payload["data"], expected_fc):
            assert point["date"] == exp_date
            assert abs(point["value"] - exp_val) < 1e-9

        # Evaluación y particiones separadas
        eval_resp = client.get("/api/v1/md3/evaluacion")
        assert eval_resp.status_code == 200
        eval_payload = eval_resp.json()
        assert eval_payload["metadata"]["partition"] == "no_aplica"
        assert eval_payload["metadata"]["sample_size"] is None

        ev = eval_payload["data"]
        by_name = {m["name"]: m for m in ev["metrics"]}

        assert abs(by_name["validacion_sarima_mae"]["value"] - 7768.402449610906) < 1e-9
        assert by_name["validacion_sarima_mae"]["metadata"]["partition"] == "validacion"
        assert abs(by_name["validacion_naive_mae"]["value"] - 7969.704761904762) < 1e-9
        assert abs(by_name["validacion_ets_mae"]["value"] - 8074.413149176195) < 1e-9

        assert abs(by_name["test_retrospectivo_sarima_mae"]["value"] - 7493.826259442701) < 1e-9
        assert by_name["test_retrospectivo_sarima_mae"]["metadata"]["partition"] == "test_retrospectivo"
        assert abs(by_name["test_retrospectivo_sarima_rmse"]["value"] - 12175.867942329998) < 1e-9
        assert abs(by_name["test_retrospectivo_sarima_sesgo"]["value"] - (-236.1310557275772)) < 1e-9

        series_by_name = {s["name"]: s for s in ev["series"]}
        assert series_by_name["validacion_sarima_observado"]["metadata"]["partition"] == "validacion"
        assert series_by_name["test_retrospectivo_sarima_observado"]["metadata"]["partition"] == "test_retrospectivo"
        # Ninguna serie de 15 ventanas rodantes debe tener origin único fijo
        for s in ev["series"]:
            assert s["origin"] is None
        assert any(pt["value"] < 0 for pt in series_by_name["test_retrospectivo_sarima_residuo"]["points"])
        assert len(ev["notes"]) >= 3

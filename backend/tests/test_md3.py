"""Pruebas contractuales y de paridad científica del módulo MD3."""
from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import routes
from app.main import app


def _has_real_md3_artifacts() -> bool:
    root = os.environ.get("HM_ARTIFACT_ROOT")
    if not root:
        return False
    return (Path(root) / "md3" / "md3_sarima_state.json").is_file()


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
        ev = eval_resp.json()["data"]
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
        assert any(pt["value"] < 0 for pt in series_by_name["test_retrospectivo_sarima_residuo"]["points"])
        assert len(ev["notes"]) >= 3

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.contracts import RFM, SimilarQuery
from app.main import app


def test_fifteen_operations_and_errors():
    schema = app.openapi()
    assert sum(len(v) for v in schema["paths"].values()) == 15
    for path in schema["paths"].values():
        for operation in path.values():
            assert {"404", "422", "503", "500"} <= operation["responses"].keys()


def test_absent_modules_are_honest():
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert not any(m["available"] for m in health.json()["modules"].values())
        assert client.get("/api/v1/manifest").json()["artifacts"] == []
        for path in app.openapi()["paths"]:
            if "get" in app.openapi()["paths"][path] and path not in ("/api/v1/health", "/api/v1/manifest"):
                assert client.get(path).status_code == 503
        response = client.post("/api/v1/md1/segmentar", json={"recencia_dias": 1})
        assert response.status_code == 422
        assert set(response.json()["error"]) == {"code", "message", "fields"}
        assert client.get("/missing").status_code == 404


def test_contract_fixture_and_leading_zero():
    root = Path(__file__).resolve().parents[2]
    RFM.model_validate(json.loads((root / "contracts/fixtures/rfm.json").read_text()))
    assert SimilarQuery(article_id="0000000001").article_id == "0000000001"
    with pytest.raises(ValidationError):
        SimilarQuery(article_id=1)


def test_invalid_scientific_inputs():
    with TestClient(app) as client:
        assert client.post("/api/v1/md3/pronosticar", json={"horizon": 8}).status_code == 422
        assert client.get("/api/v1/md3/serie?end=2026-01-01").status_code == 422
        assert client.post("/api/v1/md2/reglas/buscar", json={"categories": ["A", "A"]}).status_code == 422

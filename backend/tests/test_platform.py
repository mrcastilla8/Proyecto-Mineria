import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pydantic import TypeAdapter

from app.core.contracts import RFM, SimilarQuery
from app.main import app


def test_public_response_fixtures_cover_every_operation():
    root = Path(__file__).resolve().parents[2]
    fixture = json.loads((root / "contracts/fixtures/responses.json").read_text(encoding="utf-8"))
    assert fixture["purpose"] == "SYNTHETIC_CONTRACT_TEST_ONLY"
    from app.core.routes import router
    operations = {f"{method} {route.path}": route for route in router.routes for method in route.methods}
    assert operations.keys() == fixture["responses"].keys()
    for key, response in fixture["responses"].items():
        TypeAdapter(operations[key].response_model).validate_python(response)


def test_fifteen_operations_and_errors():
    schema = app.openapi()
    assert sum(len(v) for v in schema["paths"].values()) == 15
    for path in schema["paths"].values():
        for operation in path.values():
            assert {"404", "422", "503", "500"} <= operation["responses"].keys()


def test_absent_modules_are_honest(monkeypatch):
    from app.core import routes

    monkeypatch.setattr(routes, "import_module", lambda path: (_ for _ in ()).throw(
        ModuleNotFoundError(path, name=path)))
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


def test_missing_dependency_does_not_prevent_platform_start(monkeypatch):
    from app.core import routes

    def missing_dependency(path):
        raise ModuleNotFoundError("Dependencia privada", name="missing_scientific_package")

    monkeypatch.setattr(routes, "import_module", missing_dependency)
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["modules"]["md1"]["reason"] == "Dependencia del módulo no instalada"
        assert client.get("/api/v1/md1/perfiles").status_code == 503
    routes.dependency_failures.clear()


@pytest.mark.parametrize(("path", "body"), [
    ("md1/segmentar", {"recencia_dias": 1, "frecuencia_registros": 2, "valor_agregado_price": 0.1}),
    ("md2/reglas/buscar", {"categories": ["fixture-contract-only"]}),
    ("md3/pronosticar", {"horizon": 7}),
    ("md4/similares", {"article_id": "0000000001", "top_k": 5}),
])
def test_valid_queries_never_fabricate_results_without_modules(monkeypatch, path, body):
    from app.core import routes

    monkeypatch.setattr(routes, "import_module", lambda path: (_ for _ in ()).throw(
        ModuleNotFoundError(path, name=path)))
    with TestClient(app) as client:
        response = client.post(f"/api/v1/{path}", json=body)
        assert response.status_code == 503
        assert "data" not in response.json()


def test_provider_delegation_and_response_validation():
    from app.core.contracts import ModuleStatus
    from app.core.routes import providers

    class BrokenProvider:
        def status(self):
            return ModuleStatus(available=True)

        def artifacts(self):
            return []

        async def invoke(self, operation, arguments):
            assert operation == "perfiles"
            return {"invalid": "sensitive-internal-value"}

    with TestClient(app, raise_server_exceptions=False) as client:
        providers["md1"] = BrokenProvider()
        response = client.get("/api/v1/md1/perfiles")
        assert response.status_code == 500
        assert "sensitive-internal-value" not in response.text
        providers.clear()


def test_provider_failures_are_sanitized():
    from app.core.contracts import ModuleStatus
    from app.core.routes import providers

    class BrokenProvider:
        def status(self):
            return ModuleStatus(available=True)

        async def invoke(self, operation, arguments):
            raise RuntimeError("ruta privada y secreto que nunca deben salir")

    with TestClient(app, raise_server_exceptions=False) as client:
        providers["md1"] = BrokenProvider()
        response = client.get("/api/v1/md1/perfiles")
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "internal_error"
        assert "privada" not in response.text


def test_all_valid_queries_are_unavailable_without_artifacts(monkeypatch):
    from app.core import routes

    monkeypatch.setattr(routes, "import_module", lambda path: (_ for _ in ()).throw(
        ModuleNotFoundError(path, name=path)))
    with TestClient(app) as client:
        cases = [("/md1/segmentar", {"recencia_dias": 1, "frecuencia_registros": 1, "valor_agregado_price": 0}),
                 ("/md2/reglas/buscar", {"categories": ["Contrato sintético"]}),
                 ("/md3/pronosticar", {"horizon": 7}),
                 ("/md4/similares", {"article_id": "0000000001", "top_k": 5})]
        for path, body in cases:
            assert client.post("/api/v1" + path, json=body).status_code == 503


def test_private_paths_must_be_external(monkeypatch, tmp_path):
    from app.core.settings import artifact_root
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(Path(__file__).resolve().parents[2]))
    with pytest.raises(ValueError):
        artifact_root()
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    assert artifact_root() == tmp_path.resolve()

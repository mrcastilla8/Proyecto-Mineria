"""Integración HTTP sintética: nunca contiene ni certifica resultados científicos."""
import json
from copy import deepcopy
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, TypeAdapter, ValidationError

from app.core import contracts as c
from app.core import routes
from app.main import app

ROOT = Path(__file__).resolve().parents[2]
# method, path, module, operation, body, query, expected provider arguments
CASES = [
    ("GET", "/health", None, None, None, {}, {}),
    ("GET", "/manifest", None, None, None, {}, {}),
    ("GET", "/dashboard/resumen", "home", "resumen", None, {}, {}),
    ("POST", "/md1/segmentar", "md1", "segmentar",
     {"recencia_dias": 10, "frecuencia_registros": 2, "valor_agregado_price": 0.1}, {},
     {"recencia_dias": 10, "frecuencia_registros": 2, "valor_agregado_price": 0.1}),
    ("GET", "/md1/perfiles", "md1", "perfiles", None, {}, {}),
    ("GET", "/md1/evaluacion", "md1", "evaluacion", None, {}, {}),
    ("GET", "/md2/categorias", "md2", "categorias", None, {"q": "fixture"}, {"q": "fixture"}),
    ("POST", "/md2/reglas/buscar", "md2", "reglas",
     {"categories": ["fixture-a"], "sort_by": "support", "limit": 2}, {},
     {"categories": ["fixture-a"], "sort_by": "support", "limit": 2}),
    ("GET", "/md2/evaluacion", "md2", "evaluacion", None, {}, {}),
    ("GET", "/md3/serie", "md3", "serie", None,
     {"start": "2020-06-01", "end": "2020-06-03"},
     {"start": date(2020, 6, 1), "end": date(2020, 6, 3)}),
    ("POST", "/md3/pronosticar", "md3", "pronosticar", {"horizon": 7}, {}, {"horizon": 7}),
    ("GET", "/md3/evaluacion", "md3", "evaluacion", None, {}, {}),
    ("GET", "/md4/articulos", "md4", "articulos", None,
     {"q": "0000000001", "product_type_name": "fixture", "offset": 0, "limit": 2},
     {"q": "0000000001", "product_type_name": "fixture", "offset": 0, "limit": 2}),
    ("POST", "/md4/similares", "md4", "similares", {"article_id": "0000000000", "top_k": 5}, {},
     {"article_id": "0000000000", "top_k": 5}),
    ("GET", "/md4/evaluacion", "md4", "evaluacion", None, {}, {}),
]


class SyntheticProvider:
    """Doble del protocolo Provider, aislado en tests y descubierto por el registro real."""

    def __init__(self, module, operations, artifact):
        self.module = module
        self.operations = operations
        self.artifact = artifact
        self.calls = []

    def status(self) -> c.ModuleStatus:
        return c.ModuleStatus(available=True, reason="SYNTHETIC_CONTRACT_TEST_ONLY")

    def artifacts(self) -> list[c.Metadata]:
        return [self.artifact]

    async def invoke(self, operation, arguments) -> BaseModel:
        self.calls.append((operation, arguments))
        return self.operations[operation]


@pytest.fixture
def synthetic_http(monkeypatch):
    fixture = json.loads((ROOT / "contracts/fixtures/responses.json").read_text(encoding="utf-8"))
    assert fixture["purpose"] == "SYNTHETIC_CONTRACT_TEST_ONLY"
    models = {f"{method} {route.path}": route.response_model
              for route in routes.router.routes for method in route.methods}
    doubles = {}
    for module in ("md1", "md2", "md3", "md4", "home"):
        payloads = {}
        for method, path, owner, operation, *_ in CASES:
            if owner == module:
                key = f"{method} /api/v1{path}"
                payloads[operation] = TypeAdapter(models[key]).validate_python(deepcopy(fixture["responses"][key]))
        artifact = next(iter(payloads.values())).metadata.model_copy(update={
            "model": f"synthetic-{module}", "source": f"synthetic-contract-only-{module}",
        })
        doubles[module] = SyntheticProvider(module, payloads, artifact)

    imports = []

    def import_test_provider(path):
        module = path.split(".")[-2]
        assert path == f"app.modules.{module}.provider"
        imports.append(module)
        return SimpleNamespace(provider=doubles[module])

    monkeypatch.setattr(routes, "import_module", import_test_provider)
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            assert imports == ["md1", "md2", "md3", "md4", "home"]
            assert routes.providers == doubles
            assert not routes.dependency_failures
            yield client, doubles
    finally:
        # El siguiente arranque productivo vuelve a descubrir solo módulos reales.
        routes.providers.clear()
        routes.dependency_failures.clear()


@pytest.mark.parametrize("case", CASES, ids=[f"{case[0]}{case[1]}" for case in CASES])
def test_positive_public_operation_via_fastapi(synthetic_http, case):
    client, doubles = synthetic_http
    method, path, module, operation, body, query, expected_arguments = case
    response = client.request(method, f"/api/v1{path}", json=body, params=query)
    assert response.status_code == 200, response.text
    payload = response.json()
    if path == "/health":
        assert payload["status"] == "ok"
        assert set(payload["modules"]) == {"md1", "md2", "md3", "md4"}
        assert all(status["available"] for status in payload["modules"].values())
    elif path == "/manifest":
        assert payload["artifacts"] == [p.artifact.model_dump(mode="json") for p in doubles.values()]
        assert len(payload["artifacts"]) == 5
    else:
        assert set(payload) == {"data", "metadata"}
        assert payload == doubles[module].operations[operation].model_dump(mode="json")
        assert doubles[module].calls == [(operation, expected_arguments)]
        assert all(not provider.calls for name, provider in doubles.items() if name != module)
        assert payload["metadata"]["provisional"] is True
        assert "fixture" in payload["metadata"]["source"]
        if path.endswith("/evaluacion"):
            assert "metrics" in payload["data"] and "notes" in payload["data"]
            if module == "md3":
                series = payload["data"]["series"]
                assert {s["metadata"]["partition"] for s in series} == {"validacion", "test", "test_retrospectivo"}
                assert next(s for s in series if s["kind"] == "residuo")["points"][0]["value"] < 0
                assert all(s["origin"] == "2020-06-03" for s in series)
            else:
                assert payload["data"]["series"] == []  # Compatibilidad con fixtures anteriores.
                if module == "md2":
                    assert {m["metadata"]["partition"] for m in payload["data"]["metrics"]} == {"desarrollo", "test"}


def test_positive_cases_cover_exactly_the_public_contract():
    expected = {(method.upper(), path) for path, methods in app.openapi()["paths"].items() for method in methods}
    assert {(case[0], "/api/v1" + case[1]) for case in CASES} == expected
    assert len(CASES) == 15


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_evaluation_datum_rejects_non_finite_values(value):
    with pytest.raises(ValidationError):
        c.EvaluationDatum(date=date(2020, 6, 4), value=value)


def test_residual_and_legacy_evaluation_contracts():
    assert c.EvaluationDatum(date=date(2020, 6, 4), value=-2).value == -2
    first = c.Evaluation(metrics=[], notes=[])
    second = c.Evaluation(metrics=[], notes=[])
    assert first.series == second.series == []
    assert first.series is not second.series  # default_factory sin listas compartidas.
    metadata = c.Metadata.model_validate(json.loads(
        (ROOT / "contracts/fixtures/responses.json").read_text(encoding="utf-8")
    )["responses"]["GET /api/v1/md3/evaluacion"]["metadata"])
    assert c.EvaluationSeries(name="fixture", kind="residuo", points=[], metadata=metadata).origin is None
    with pytest.raises(ValidationError):
        c.Point(date=date(2020, 6, 4), value=-2)


def test_productive_start_does_not_import_test_providers():
    with TestClient(app) as client:
        assert not any(isinstance(provider, SyntheticProvider) for provider in routes.providers.values())
        assert not any(module.startswith("tests.") for module in routes.providers)
        assert client.get("/api/v1/health").status_code == 200


def test_partial_provider_availability_still_serves_available_module(monkeypatch):
    metadata = c.Metadata.model_validate(json.loads(
        (ROOT / "contracts/fixtures/responses.json").read_text(encoding="utf-8")
    )["responses"]["GET /api/v1/md1/evaluacion"]["metadata"])
    available = SyntheticProvider("md1", {"perfiles": c.Scientific[list[c.Profile]](
        data=[], metadata=metadata)}, metadata)
    monkeypatch.setattr(available, "status", lambda: c.ModuleStatus(available=True))

    def discover_partial():
        routes.providers.clear()
        routes.providers["md1"] = available
        routes.dependency_failures.clear()

    monkeypatch.setattr("app.main.discover", discover_partial)
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["modules"]["md1"]["available"] is True
        assert all(health.json()["modules"][name]["available"] is False
                   for name in ("md2", "md3", "md4"))
        assert client.get("/api/v1/md1/perfiles").status_code == 200
        assert client.get("/api/v1/md2/evaluacion").status_code == 503


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_http_rejects_non_finite_evaluation_output(synthetic_http, value):
    client, doubles = synthetic_http
    payload = doubles["md3"].operations["evaluacion"].model_dump(mode="python")
    payload["data"]["series"][2]["points"][0]["value"] = value
    doubles["md3"].operations["evaluacion"] = payload
    # Usa el mismo cliente/lifespan y el manejo HTTP real del error de respuesta.
    response = client.get("/api/v1/md3/evaluacion")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"

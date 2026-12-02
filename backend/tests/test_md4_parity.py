"""Certificación científica local sobre artefactos privados reales MD4.

Se omite automáticamente cuando HM_ARTIFACT_ROOT no está configurado (CI pública).
"""

from __future__ import annotations

import csv
import math
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import routes
from app.main import app
from app.modules.md4.artifacts import (
    EVAL_CSV_FILENAME,
    PRODUCTION_INVARIANTS,
    audit_md4_artifacts,
    resolve_md4_dir,
)
from app.modules.md4.engine import COSINE_TOLERANCE
from app.modules.md4.provider import provider

pytestmark = pytest.mark.skipif(
    not os.environ.get("HM_ARTIFACT_ROOT"),
    reason="HM_ARTIFACT_ROOT no configurado; pruebas de paridad real reservadas a entorno local privado.",
)


@pytest.fixture(autouse=True)
def _reset_real_provider():
    provider.reset()
    yield
    provider.reset()
    routes.providers.clear()


def test_real_artifacts_audit_and_invariants():
    md4_dir = resolve_md4_dir()
    audit = audit_md4_artifacts(
        md4_dir,
        invariants=PRODUCTION_INVARIANTS,
        require_manifest=True,
        full_vector_scan=True,
    )
    assert audit.article_count == 105_542
    assert audit.unique_text_count == 43_779
    assert audit.embedding_dim == 384
    assert audit.alignment_verified is True
    assert audit.has_verified_photos is False


def test_real_sbert_top5_full_parity_and_http_endpoints():
    md4_dir = resolve_md4_dir()
    ref_csv = md4_dir / EVAL_CSV_FILENAME
    by_query: dict[str, list[tuple[str, float]]] = {}
    with ref_csv.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if row["modelo"] == "SBERT" and row["regimen"] == "completo" and row["k"] == "5":
                by_query.setdefault(row["consulta"].strip(), []).append(
                    (row["vecino"].strip(), float(row["coseno"]))
                )

    assert len(by_query) == 30
    assert sum(len(v) for v in by_query.values()) == 150

    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["modules"]["md4"]["available"] is True

        manifest = client.get("/api/v1/manifest")
        assert manifest.status_code == 200
        assert len(manifest.json()["artifacts"]) >= 5
        assert str(Path(os.environ["HM_ARTIFACT_ROOT"])) not in manifest.text

        # Consulta de catálogo real con ceros iniciales y filtro por product_type_name
        cat = client.get("/api/v1/md4/articulos?q=0108775015")
        assert cat.status_code == 200
        assert cat.json()["data"]["total"] >= 1
        assert cat.json()["data"]["items"][0]["article_id"] == "0108775015"

        filtered = client.get("/api/v1/md4/articulos?product_type_name=Vest%20top&limit=5")
        assert filtered.status_code == 200
        assert filtered.json()["data"]["total"] > 0
        assert all(i["product_type_name"] == "Vest top" for i in filtered.json()["data"]["items"])

        # Paridad exacta en las 30 consultas SBERT (150 vecinos)
        for origin_id, expected_top5 in by_query.items():
            resp = client.post("/api/v1/md4/similares", json={"article_id": origin_id, "top_k": 5})
            assert resp.status_code == 200
            neighbors = resp.json()["data"]["neighbors"]
            assert len(neighbors) == 5
            actual_ids = [n["article"]["article_id"] for n in neighbors]
            expected_ids = [item[0] for item in expected_top5]
            assert actual_ids == expected_ids, f"Diferencia de ranking para {origin_id}"
            for n, (_vid, exp_cos) in zip(neighbors, expected_top5, strict=True):
                assert math.isclose(n["cosine"], exp_cos, abs_tol=COSINE_TOLERANCE)

        # Evaluación científica real (SBERT 0.66, LSA 0.54, TF-IDF 0.50)
        ev = client.get("/api/v1/md4/evaluacion")
        assert ev.status_code == 200
        metrics = {m["name"]: m for m in ev.json()["data"]["metrics"]}
        assert math.isclose(metrics["SBERT · TCTipo@5 (mismo tipo)"]["value"], 0.66, abs_tol=1e-6)
        assert math.isclose(metrics["LSA · TCTipo@5 (mismo tipo)"]["value"], 0.54, abs_tol=1e-6)
        assert math.isclose(metrics["TF-IDF · TCTipo@5 (mismo tipo)"]["value"], 0.50, abs_tol=1e-6)
        assert math.isclose(metrics["SBERT · TCC@5 (cobertura top-5)"]["value"], 1.0, abs_tol=1e-6)

"""Pruebas unitarias e integración HTTP para MD2 y Home sin exponer datos privados."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import routes
from app.main import app


@pytest.fixture
def isolated_artifacts(monkeypatch, tmp_path: Path):
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    (home_dir / "summary.json").write_text(
        json.dumps(
            {
                "records": 100,
                "customers": 20,
                "articles": 10,
                "period_start": "2018-09-20",
                "period_end": "2020-09-22",
                "source": "Fixture sintética de prueba",
                "artifact_version": "test-v1",
            }
        ),
        encoding="utf-8",
    )

    md2_dir = tmp_path / "md2"
    (md2_dir / "modelos").mkdir(parents=True)
    (md2_dir / "modelos/contrato_cestas.json").write_text(
        json.dumps(
            {
                "vocabulario": ["Swimsuit", "Swimwear bottom", "Bikini top", "Dress"],
                "n_cestas": 1000,
                "n_reglas": 2,
                "n_itemsets": 5,
            }
        ),
        encoding="utf-8",
    )
    (md2_dir / "modelos/reglas_desarrollo.csv").write_text(
        "ant,cons,support,confidence,lift,count_xy\n"
        "Swimsuit|Swimwear bottom,Bikini top,0.00485,0.8684,13.58,40\n"
        "Swimsuit,Dress,0.00200,0.3500,1.80,20\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_reglas_congeladas_test.csv").write_text(
        "ant,cons,confianza_test,lift_test,estado\n"
        "Swimsuit|Swimwear bottom,Bikini top,0.8346,12.8639,PERSISTENTE\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_estabilidad_remuestreos.csv").write_text(
        "seed,estado,jaccard20_vs_base,jaccard50_vs_base\n"
        "42,OK,0.8,0.9\n"
        "123,OK,0.6,0.9\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_sensibilidad_umbrales.csv").write_text(
        "familia,valor,estado,n_reglas\nsoporte,0.0005,OK,2\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_comparacion_algoritmos.csv").write_text(
        "algoritmo,itemsets,wall_s,rss_bytes\napriori,5,1.5,1000\nfpgrowth,5,10.2,500\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_resumen_prueba_final.json").write_text(
        json.dumps({"N_test": 5000, "reglas_congeladas": 1, "reglas_nuevas_en_test": 0}),
        encoding="utf-8",
    )
    (md2_dir / "md2_estado_semana12.json").write_text(
        json.dumps({"estado": "EVALUACION_INCOMPLETA"}),
        encoding="utf-8",
    )

    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    yield tmp_path
    routes.providers.clear()
    routes.dependency_failures.clear()


def test_md2_and_home_unavailable_without_artifact_root(monkeypatch):
    monkeypatch.delenv("HM_ARTIFACT_ROOT", raising=False)
    with TestClient(app) as client:
        health = client.get("/api/v1/health").json()
        assert health["modules"]["md2"]["available"] is False
        assert client.get("/api/v1/dashboard/resumen").status_code == 503
        assert client.get("/api/v1/md2/categorias").status_code == 503
        assert client.post("/api/v1/md2/reglas/buscar", json={"categories": ["Swimsuit"]}).status_code == 503
        assert client.get("/api/v1/md2/evaluacion").status_code == 503


def test_home_summary_with_artifacts(isolated_artifacts):
    with TestClient(app) as client:
        resp = client.get("/api/v1/dashboard/resumen")
        assert resp.status_code == 200
        body = resp.json()
        assert body["data"] == {"records": 100, "customers": 20, "articles": 10}
        assert body["metadata"]["partition"] == "no_aplica"
        assert len(body["metadata"]["sha256"]) == 64


def test_md2_categories_rules_and_evaluation(isolated_artifacts):
    with TestClient(app) as client:
        health = client.get("/api/v1/health").json()
        assert health["modules"]["md2"]["available"] is True

        cats = client.get("/api/v1/md2/categorias", params={"q": "swim"}).json()
        assert cats["data"]["product_type_names"] == ["Swimsuit", "Swimwear bottom"]

        rules = client.post(
            "/api/v1/md2/reglas/buscar",
            json={"categories": ["Swimsuit", "Swimwear bottom"], "sort_by": "lift", "limit": 5},
        )
        assert rules.status_code == 200
        payload = rules.json()
        assert len(payload["data"]) == 1
        assert payload["data"][0]["consequent"] == ["Bikini top"]
        assert payload["metadata"]["partition"] == "desarrollo"

        unknown = client.post(
            "/api/v1/md2/reglas/buscar",
            json={"categories": ["CategoriaInexistente"], "sort_by": "lift", "limit": 5},
        )
        assert unknown.status_code == 422

        ev = client.get("/api/v1/md2/evaluacion")
        assert ev.status_code == 200
        ev_body = ev.json()
        partitions = {m["metadata"]["partition"] for m in ev_body["data"]["metrics"]}
        assert partitions == {"test", "desarrollo"}
        assert any("EVALUACION_INCOMPLETA" in note for note in ev_body["data"]["notes"])

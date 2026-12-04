"""Pruebas unitarias, HTTP y de paridad para MD2 y Home sin exponer datos privados."""
import hashlib
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import routes
from app.main import app


def _real_artifact_root() -> Path | None:
    value = os.environ.get("HM_ARTIFACT_ROOT")
    return Path(value).expanduser().resolve() if value else None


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
                "n_reglas": 3,
                "n_itemsets": 5,
            }
        ),
        encoding="utf-8",
    )
    (md2_dir / "modelos/itemsets_frecuentes.csv").write_text(
        "items,longitud,support\n"
        "Swimsuit,1,0.05\n"
        "Swimwear bottom,1,0.04\n"
        "Bikini top,1,0.06\n"
        "Dress,1,0.08\n"
        "Swimsuit|Swimwear bottom,2,0.005\n",
        encoding="utf-8",
    )
    (md2_dir / "modelos/reglas_desarrollo.csv").write_text(
        "ant,cons,support,confidence,lift,count_xy\n"
        "Swimsuit|Swimwear bottom,Bikini top,0.00485,0.8684,13.58,40\n"
        "Swimsuit,Dress,0.00800,0.3500,1.80,80\n"
        "Swimsuit,Bikini top,0.00200,0.9200,5.10,20\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_reglas_congeladas_test.csv").write_text(
        "ant,cons,n_XY,confianza_test,lift_test,estado\n"
        "Dress,Swimsuit,15,0.2500,1.4000,PERSISTENTE\n"
        "Swimsuit|Swimwear bottom,Bikini top,3774,0.8346,12.8639,PERSISTENTE\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_estabilidad_remuestreos.csv").write_text(
        "seed,estado,jaccard20_vs_base,jaccard50_vs_base\n"
        "42,OK,0.8,0.9\n"
        "123,OK,0.6,0.9\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_sensibilidad_umbrales.csv").write_text(
        "familia,valor,estado,n_reglas\n"
        "soporte,0.0005,OK,368\n"
        "confianza,0.2,OK,1717\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_comparacion_algoritmos.csv").write_text(
        "algoritmo,itemsets,wall_s,rss_bytes\napriori,5,1.5,1000\nfpgrowth,5,10.2,500\n",
        encoding="utf-8",
    )
    (md2_dir / "md2_resumen_prueba_final.json").write_text(
        json.dumps({"N_test": 5000, "reglas_congeladas": 2, "reglas_nuevas_en_test": 0}),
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


def test_home_summary_and_cache_invalidation(isolated_artifacts: Path):
    with TestClient(app) as client:
        resp = client.get("/api/v1/dashboard/resumen")
        assert resp.status_code == 200
        assert resp.json()["data"] == {"records": 100, "customers": 20, "articles": 10}

        summary_path = isolated_artifacts / "home/summary.json"
        updated = json.loads(summary_path.read_text(encoding="utf-8"))
        updated["records"] = 250
        summary_path.write_text(json.dumps(updated), encoding="utf-8")

        resp2 = client.get("/api/v1/dashboard/resumen")
        assert resp2.status_code == 200
        assert resp2.json()["data"]["records"] == 250


def test_md2_filtering_sorting_limit_and_validation(isolated_artifacts: Path):
    with TestClient(app) as client:
        cats = client.get("/api/v1/md2/categorias", params={"q": "swim"}).json()
        assert cats["data"]["product_type_names"] == ["Swimsuit", "Swimwear bottom"]

        by_lift = client.post(
            "/api/v1/md2/reglas/buscar",
            json={"categories": ["Swimsuit"], "sort_by": "lift", "limit": 2},
        ).json()["data"]
        assert [r["consequent"][0] for r in by_lift] == ["Bikini top", "Bikini top"]
        assert by_lift[0]["lift"] > by_lift[1]["lift"]

        by_conf = client.post(
            "/api/v1/md2/reglas/buscar",
            json={"categories": ["Swimsuit"], "sort_by": "confidence", "limit": 1},
        ).json()["data"]
        assert len(by_conf) == 1
        assert by_conf[0]["confidence"] == pytest.approx(0.92)

        by_sup = client.post(
            "/api/v1/md2/reglas/buscar",
            json={"categories": ["Swimsuit"], "sort_by": "support", "limit": 3},
        ).json()["data"]
        assert by_sup[0]["consequent"] == ["Dress"]

        unknown_resp = client.post(
            "/api/v1/md2/reglas/buscar",
            json={"categories": ["CategoriaInexistenteSecreta"], "sort_by": "lift", "limit": 5},
        )
        assert unknown_resp.status_code == 422
        assert "CategoriaInexistenteSecreta" not in unknown_resp.text
        assert (
            client.post(
                "/api/v1/md2/reglas/buscar",
                json={"categories": ["Swimsuit", "Swimsuit"], "sort_by": "lift", "limit": 5},
            ).status_code
            == 422
        )


def test_md2_evaluation_finds_audited_rule_and_sensitivity(isolated_artifacts: Path):
    expected_itemsets_sha = hashlib.sha256(
        (isolated_artifacts / "md2/modelos/itemsets_frecuentes.csv").read_bytes()
    ).hexdigest()
    expected_rules_sha = hashlib.sha256(
        (isolated_artifacts / "md2/modelos/reglas_desarrollo.csv").read_bytes()
    ).hexdigest()

    with TestClient(app) as client:
        ev = client.get("/api/v1/md2/evaluacion")
        assert ev.status_code == 200
        ev_data = ev.json()["data"]
        metrics = {m["name"]: m for m in ev_data["metrics"]}
        assert metrics["Confianza test (Swimsuit + Swimwear bottom → Bikini top)"]["value"] == pytest.approx(0.8346)
        assert metrics["Sensibilidad soporte=0.0005 (reglas)"]["value"] == 368.0
        assert metrics["Sensibilidad confianza=0.2 (reglas)"]["value"] == 1717.0

        itemsets_metric = metrics["Itemsets frecuentes en desarrollo"]
        assert itemsets_metric["value"] == 5.0
        assert itemsets_metric["metadata"]["source"] == "itemsets_frecuentes.csv (HM_MD2_Modelos_PRIVADO)"
        assert itemsets_metric["metadata"]["sha256"] == expected_itemsets_sha
        assert itemsets_metric["metadata"]["sha256"] != expected_rules_sha
        assert itemsets_metric["metadata"]["unit"] == "itemsets"
        assert itemsets_metric["metadata"]["partition"] == "desarrollo"

        assert "Tasa de persistencia top-2 en test" in metrics
        assert "Jaccard@20 promedio (2 remuestreos 80%)" in metrics
        assert "Jaccard@50 promedio (2 remuestreos 80%)" in metrics
        assert "Tiempo Apriori (5 itemsets)" in metrics
        assert "Tiempo FP-Growth (5 itemsets)" in metrics
        assert any("Las 3 reglas del ruleset pertenecen" in note for note in ev_data["notes"])

        manifest_sources = {a["source"]: a["sha256"] for a in client.get("/api/v1/manifest").json()["artifacts"]}
        assert manifest_sources.get("itemsets_frecuentes.csv (HM_MD2_Modelos_PRIVADO)") == expected_itemsets_sha


def test_corrupted_artifacts_mark_modules_unavailable(isolated_artifacts: Path):
    with TestClient(app) as client:
        assert client.get("/api/v1/health").json()["modules"]["md2"]["available"] is True

        (isolated_artifacts / "md2/modelos/contrato_cestas.json").write_text("{corrupto", encoding="utf-8")
        (isolated_artifacts / "home/summary.json").write_text("{corrupto", encoding="utf-8")

        health = client.get("/api/v1/health").json()
        assert health["modules"]["md2"]["available"] is False
        assert client.get("/api/v1/md2/categorias").status_code == 503
        assert client.get("/api/v1/dashboard/resumen").status_code == 503


@pytest.mark.parametrize(
    ("rel_path", "content"),
    [
        (
            "md2/modelos/contrato_cestas.json",
            json.dumps(
                {
                    "vocabulario": ["Swimsuit", "Swimsuit", "Bikini top", "Dress"],
                    "n_cestas": 1000,
                    "n_reglas": 3,
                    "n_itemsets": 5,
                }
            ),
        ),
        (
            "md2/modelos/itemsets_frecuentes.csv",
            "items,longitud,support\nSwimsuit,1,0.05\n",
        ),
        (
            "md2/modelos/reglas_desarrollo.csv",
            "ant,cons,support,confidence,lift,count_xy\n"
            "Swimsuit|Swimwear bottom,Bikini top,0.00485,0.8684,13.58,40\n"
            "Swimsuit|Swimwear bottom,Bikini top,0.00485,0.8684,13.58,40\n"
            "Swimsuit,Dress,0.00800,0.3500,1.80,80\n",
        ),
        (
            "md2/modelos/reglas_desarrollo.csv",
            "ant,cons,support,confidence,lift,count_xy\n"
            "Swimsuit|Swimwear bottom,Bikini top,nan,0.8684,13.58,40\n"
            "Swimsuit,Dress,0.00800,0.3500,1.80,80\n"
            "Swimsuit,Bikini top,0.00200,0.9200,5.10,20\n",
        ),
        (
            "md2/md2_reglas_congeladas_test.csv",
            "ant,cons,confianza_test,lift_test,estado\n"
            "Dress,Swimsuit,0.2500,1.4000,PERSISTENTE\n"
            "Swimsuit|Swimwear bottom,Bikini top,0.8346,12.8639,PERSISTENTE\n",
        ),
        (
            "md2/md2_reglas_congeladas_test.csv",
            "ant,cons,n_XY,confianza_test,lift_test,estado\n"
            "Dress,Swimsuit,15,0.2500,1.4000,PERSISTENTE\n"
            "Swimsuit,Dress,10,0.3000,1.2000,PERSISTENTE\n",
        ),
        (
            "md2/md2_estabilidad_remuestreos.csv",
            "seed,estado,jaccard20_vs_base,jaccard50_vs_base\n42,FAIL,0.8,0.9\n",
        ),
        (
            "md2/md2_comparacion_algoritmos.csv",
            "algoritmo,itemsets,wall_s,rss_bytes\napriori,5,1.5,1000\n",
        ),
    ],
)
def test_md2_integrity_failures_return_503_never_500(isolated_artifacts: Path, rel_path: str, content: str):
    (isolated_artifacts / rel_path).write_text(content, encoding="utf-8")
    with TestClient(app) as client:
        health = client.get("/api/v1/health").json()
        assert health["modules"]["md2"]["available"] is False
        assert client.get("/api/v1/md2/evaluacion").status_code == 503
        assert client.get("/api/v1/md2/categorias").status_code == 503


@pytest.mark.skipif(
    not (_real_artifact_root() and (_real_artifact_root() / "md2/modelos/reglas_desarrollo.csv").is_file()),
    reason="HM_ARTIFACT_ROOT no configurado con artefactos privados MD2 en este entorno",
)
def test_real_md2_and_home_parity():
    routes.providers.clear()
    try:
        with TestClient(app) as client:
            summary = client.get("/api/v1/dashboard/resumen").json()["data"]
            assert summary == {"records": 31788324, "customers": 1371980, "articles": 105542}

            cats = client.get("/api/v1/md2/categorias").json()["data"]["product_type_names"]
            assert len(cats) == 76

            rules = client.post(
                "/api/v1/md2/reglas/buscar",
                json={"categories": ["Swimsuit", "Swimwear bottom"], "sort_by": "lift", "limit": 5},
            ).json()["data"]
            assert rules[0]["consequent"] == ["Bikini top"]
            assert rules[0]["confidence"] == pytest.approx(0.8684210526315789)
            assert rules[0]["lift"] == pytest.approx(13.582697406223852)
            assert rules[0]["support"] == pytest.approx(0.004849375459221161)

            ev = client.get("/api/v1/md2/evaluacion").json()["data"]
            metrics_by_name = {m["name"]: m for m in ev["metrics"]}
            metrics = {name: item["value"] for name, item in metrics_by_name.items()}
            assert metrics["Reglas congeladas persistentes en test"] == 20.0
            assert metrics["Tasa de persistencia top-20 en test"] == pytest.approx(1.0)
            assert metrics["Reglas en ruleset de desarrollo"] == 1717.0
            assert metrics["Itemsets frecuentes en desarrollo"] == 1831.0
            assert (
                metrics_by_name["Itemsets frecuentes en desarrollo"]["metadata"]["source"]
                == "itemsets_frecuentes.csv (HM_MD2_Modelos_PRIVADO)"
            )
            assert "Jaccard@20 promedio (3 remuestreos 80%)" in metrics
            assert "Tiempo Apriori (1,831 itemsets)" in metrics
            assert "Tiempo FP-Growth (1,831 itemsets)" in metrics
            assert metrics["Confianza test (Swimsuit + Swimwear bottom → Bikini top)"] == pytest.approx(
                0.8345864661654135
            )
            assert metrics["Lift test (Swimsuit + Swimwear bottom → Bikini top)"] == pytest.approx(
                12.863892539498957
            )
            assert metrics["Sensibilidad soporte=0.0005 (reglas)"] == 368.0
    finally:
        routes.providers.clear()
        routes.dependency_failures.clear()

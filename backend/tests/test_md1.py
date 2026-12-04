"""Pruebas de contrato públicas y paridad local cuando existe el paquete privado."""

import json
from hashlib import sha256
from io import BytesIO
from math import log, log1p, sqrt
from struct import pack
from zipfile import ZIP_STORED, ZipFile

import pytest
from fastapi.testclient import TestClient

from app.core.settings import module_path
from app.main import app
from app.modules.md1 import bundle, prepare
from app.modules.md1.model import FEATURES, FrozenModel

SYNTHETIC_RFM = {"recencia_dias": 10, "frecuencia_registros": 5, "valor_agregado_price": 0.25}


def _npy(values, shape, dtype="<f8"):
    payload = pack(f"<{len(values)}{'d' if dtype == '<f8' else 'q'}", *values)
    header = str({"descr": dtype, "fortran_order": False, "shape": shape}).encode("ascii")
    header += b" " * (-(len(header) + 11) % 64) + b"\n"
    return b"\x93NUMPY\x01\x00" + pack("<H", len(header)) + header + payload


def _model(scale=(4, 1, 1), dtype="<f8"):
    raw = BytesIO()
    with ZipFile(raw, "w") as archive:
        archive.writestr("centers.npy", _npy((0, 0, 0, 2, 2, 2), (2, 3), dtype))
        archive.writestr("median.npy", _npy((10, log(6), log1p(0.25)), (3,)))
        archive.writestr("scale.npy", _npy(scale, (3,)))
        archive.writestr("cap.npy", _npy((), (0,)))
        archive.writestr("medoid_rows.npy", _npy((), (0,), "<i8"))
    return raw.getvalue()


@pytest.fixture
def synthetic_package(tmp_path, monkeypatch):
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    directory = tmp_path / "md1"
    directory.mkdir()
    model = _model()
    decision_rows = [
        {
            "modelo": name, "k": 2, "silueta": silhouette,
            "ari_init_test": 0.4, "ari_remuestreo_test": 0.3,
            "n_test_referencia": 5, "muestra_ajuste": 8,
        }
        for name, silhouette in (("KMeans", 0.7), ("PAM", 0.6))
    ]
    files = {
        bundle.KMEANS: model,
        bundle.PAM: model,
        bundle.MODELS: json.dumps({
            "estado": "PERSISTIDO_REUTILIZABLE",
            "modelos": {name: {"features": FEATURES, "kind": "main"} for name in bundle.LABELS},
        }).encode(),
        bundle.PROFILES: (
            "modelo,k,grupo,n,recencia_dias_mediana,frecuencia_registros_mediana,valor_agregado_price_mediana\n"
            "KMeans,2,0,3,10,5,0.25\nKMeans,2,1,2,18,43,8.24\n"
        ).encode(),
        bundle.RESULTS: (
            ",".join(decision_rows[0].keys()) + "\n"
            + "".join(",".join(map(str, row.values())) + "\n" for row in decision_rows)
        ).encode(),
        bundle.DECISION: json.dumps({"preferencia": "KMeans", "k": 2, "test_resultados": decision_rows}).encode(),
        bundle.SENSITIVITY: (
            "modelo,variante,ari_vs_principal\n"
            + "".join(f"{model},{variant},0.25\n" for model in bundle.LABELS for variant in bundle.VARIANTS)
        ).encode(),
    }
    path = directory / bundle.PACKAGE
    with ZipFile(path, "w", ZIP_STORED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
        archive.writestr("manifest.json", json.dumps({
            "version": bundle.VERSION,
            "periodo_inicio": "2000-01-01",
            "periodo_fin": "2000-01-02",
            "sha256": {name: sha256(content).hexdigest() for name, content in files.items()},
        }))
    return path


def test_md1_http_inference_profiles_evaluation_and_privacy(synthetic_package):
    with TestClient(app) as client:
        assert client.get("/api/v1/health").json()["modules"]["md1"]["available"] is True
        response = client.post("/api/v1/md1/segmentar", json=SYNTHETIC_RFM)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["segment"] == 0
        assert [item["scaled_distance"] for item in data["distances"]] == pytest.approx([0, sqrt(12)])
        assert response.json()["metadata"]["source"] == "md1/modelos/kmeans_k2.npz"
        validation = client.post("/api/v1/md1/segmentar", json={**SYNTHETIC_RFM, "frecuencia_registros": 1.5})
        assert validation.status_code == 422
        assert client.post("/api/v1/md1/segmentar", json={**SYNTHETIC_RFM, "customer_id": "private"}).status_code == 422
        profiles = client.get("/api/v1/md1/perfiles").json()
        assert [profile["count"] for profile in profiles["data"]] == [3, 2]
        assert profiles["metadata"]["sample_size"] == 5
        assert profiles["metadata"]["partition"] == "test"
        evaluation = client.get("/api/v1/md1/evaluacion").json()
        metrics = evaluation["data"]["metrics"]
        assert len(metrics) == 12
        assert metrics[0]["value"] == 0.7
        assert {metric["metadata"]["partition"] for metric in metrics} == {"test", "validacion"}
        manifest = client.get("/api/v1/manifest")
        assert str(synthetic_package.parent) not in manifest.text
        assert "md1/modelos/kmeans_k2.npz" in manifest.text


def test_md1_handles_replaced_corrupt_package_and_recovers(synthetic_package):
    good_package = synthetic_package.read_bytes()
    replacement = synthetic_package.with_name("replacement.zip")
    with TestClient(app) as client:
        assert client.get("/api/v1/md1/perfiles").status_code == 200
        replacement.write_bytes(b"synthetic broken archive")
        replacement.replace(synthetic_package)
        assert client.get("/api/v1/health").json()["modules"]["md1"]["available"] is False
        assert client.get("/api/v1/md1/evaluacion").status_code == 503
        assert client.post("/api/v1/md1/segmentar", json=SYNTHETIC_RFM).status_code == 503
        replacement.write_bytes(good_package)
        replacement.replace(synthetic_package)
        assert client.get("/api/v1/health").json()["modules"]["md1"]["available"] is True


@pytest.mark.parametrize("bad_model", [_model(scale=(4, 0, 1)), _model(dtype="<i8")])
def test_md1_rejects_invalid_npy_parameters(bad_model):
    with pytest.raises(ValueError):
        FrozenModel.from_npz(bad_model)


def test_md1_real_http_matches_exported_representatives():
    root = module_path("md1")
    if root is None or not (root / bundle.PACKAGE).is_file():
        pytest.skip("Requiere el paquete privado MD1 en HM_ARTIFACT_ROOT")
    pytest.importorskip("numpy")
    with ZipFile(root / bundle.PACKAGE) as archive:
        names = (bundle.KMEANS, bundle.PAM, bundle.REPRESENTATIVES, bundle.RESULTS)
        private_files = {name: archive.read(name) for name in names}
        manifest = json.loads(archive.read("manifest.json"))
    cases = prepare.reference_cases(private_files)
    assert len(cases) == manifest["referencias_verificadas"] == 4
    expected_scores = bundle.csv_rows(private_files[bundle.RESULTS])
    with TestClient(app) as client:
        for case in cases:
            if case["modelo"] == "KMeans":
                response = client.post("/api/v1/md1/segmentar", json=case["rfm"])
                assert response.status_code == 200
                actual = response.json()["data"]
                assert actual["segment"] == case["segmento_referencia"]
                assert [distance["scaled_distance"] for distance in actual["distances"]] == pytest.approx(
                    case["distancias_numpy"], abs=prepare.TOLERANCE, rel=0,
                )
        evaluation = client.get("/api/v1/md1/evaluacion").json()["data"]
        for row in expected_scores:
            model = bundle.LABELS[row["modelo"]]
            for key, label in bundle.SCORES:
                (metric,) = [m for m in evaluation["metrics"] if m["name"] == label and m["metadata"]["model"] == model]
                assert metric["value"] == float(row[key])

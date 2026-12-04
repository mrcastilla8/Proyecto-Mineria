"""Pruebas de contrato públicas y paridad local cuando existe el paquete privado."""

import json
import os
from datetime import date
from hashlib import file_digest, sha256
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
            "n_test_referencia": 2000, "muestra_ajuste": 4000,
        }
        for name, silhouette in (("KMeans", 0.7), ("PAM", 0.6))
    ]
    files = {
        bundle.KMEANS: model,
        bundle.PAM: model,
        bundle.MODELS: json.dumps({
            "objetivo": "MD1", "estado": "PERSISTIDO_REUTILIZABLE", "alcance": "muestra_ajuste_4000",
            "modelos": {name: {
                "features": FEATURES, "kind": "main", "k": 2, "test_reproducible_2000": True,
                "archivo": f"{name.lower()}_k2.npz",
            } for name in bundle.LABELS},
        }).encode(),
        bundle.PROFILES: (
            "modelo,k,grupo,n,proporcion,silueta,recencia_dias_mediana,frecuencia_registros_mediana,"
            "valor_agregado_price_mediana\n"
            "KMeans,2,0,1200,0.6,0.7,10,5,0.25\nKMeans,2,1,800,0.4,0.7,18,43,8.24\n"
            "PAM,2,0,1200,0.6,0.6,10,5,0.25\nPAM,2,1,800,0.4,0.6,18,43,8.24\n"
        ).encode(),
        bundle.REPRESENTATIVES: (
            "modelo,grupo,recencia_dias,frecuencia_registros,valor_agregado_price\n"
            "KMeans,0,11,4,0.2\nKMeans,1,19,42,8.1\n"
        ).encode(),
        bundle.RESULTS: (
            ",".join(decision_rows[0].keys()) + "\n"
            + "".join(",".join(map(str, row.values())) + "\n" for row in decision_rows)
        ).encode(),
        bundle.DECISION: json.dumps({"preferencia": "KMeans", "k": 2, "test_resultados": decision_rows}).encode(),
        bundle.SENSITIVITY: (
            "modelo,variante,n_reinicios,n_grupos_efectivos,ari_vs_principal,ari_mediana_entre_inicios,"
            "ari_iqr_entre_inicios,silueta_propia,silueta_rfm_principal\n"
            + "".join(f"{model},{variant},5,2,0.25,0.5,0.1,0.3,0.4\n"
                      for model in bundle.LABELS for variant in bundle.VARIANTS)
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
        assert [profile["count"] for profile in profiles["data"]] == [1200, 800]
        assert profiles["metadata"]["sample_size"] == 2000
        assert profiles["metadata"]["partition"] == "test"
        evaluation = client.get("/api/v1/md1/evaluacion").json()
        metrics = evaluation["data"]["metrics"]
        assert len(metrics) == 42
        assert metrics[0]["value"] == 0.7
        assert {metric["metadata"]["partition"] for metric in metrics} == {"test", "validacion", "no_aplica"}
        examples = {m["name"]: m["value"] for m in metrics if m["metadata"]["source"].endswith(bundle.REPRESENTATIVES)}
        assert examples["Caso A · recencia_dias"] == 11
        assert examples["Caso B · frecuencia_registros"] == 42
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


@pytest.mark.parametrize(("filename", "before", "after"), [
    (bundle.PROFILES, b"0.6,0.6,10", b"0.6,0.2,10"),
    (bundle.MODELS, b"muestra_ajuste_4000", b"muestra_ajuste_3000"),
    (bundle.RESULTS, b"2000,4000", b"1999,4000"),
    (bundle.SENSITIVITY, b"raw,5,2", b"raw,4,2"),
    (bundle.SENSITIVITY, b"cap99,5,2", b"raw,5,2"),
    (bundle.REPRESENTATIVES, b"KMeans,0,11,4,0.2", b"KMeans,0,19,42,8.1"),
])
def test_md1_rejects_inconsistent_sources_even_with_valid_hashes(synthetic_package, filename, before, after):
    with ZipFile(synthetic_package) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    assert before in files[filename]
    files[filename] = files[filename].replace(before, after)
    manifest = json.loads(files["manifest.json"])
    manifest["sha256"][filename] = sha256(files[filename]).hexdigest()
    files["manifest.json"] = json.dumps(manifest).encode()
    with ZipFile(synthetic_package, "w") as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
    with pytest.raises(ValueError):
        bundle.read_bundle(synthetic_package)


def _offline_dependency(name):
    if os.environ.get("HM_MD1_REQUIRE_REAL") == "1":
        return __import__(name)
    return pytest.importorskip(name)


def test_md1_cohort_counts_repeated_rows_and_checks_cutoff(tmp_path):
    duckdb = _offline_dependency("duckdb")
    transactions, cohort = tmp_path / "source.parquet", tmp_path / "rfm.parquet"
    with duckdb.connect() as connection:
        connection.execute("CREATE TABLE tx(customer_id VARCHAR, t_dat DATE, price DOUBLE)")
        connection.executemany("INSERT INTO tx VALUES (?, ?, ?)", [
            ("x", date(2000, 1, 2), 0.25), ("x", date(2000, 1, 2), 0.25),
            ("y", date(2000, 1, 4), 0.0),
        ])
        connection.table("tx").write_parquet(str(transactions))
        report = prepare._cohort(transactions, cohort, [], 2)
        assert report["fecha_referencia"] == "2000-01-05"
        assert report["registros"] == 3
        assert report["suma_price_origen"] == report["suma_price_cohorte"] == 0.5
        assert connection.read_parquet(str(cohort)).order("recencia_dias").fetchall() == [(1, 1, 0.0), (3, 2, 0.5)]
        with pytest.raises(ValueError, match="corte"):
            prepare._cohort(transactions, cohort, [{"rfm": {**SYNTHETIC_RFM, "frecuencia_registros": 2,
                                                            "valor_agregado_price": 0.5}}], 2)
        connection.execute("INSERT INTO tx VALUES ('z', '2000-01-04', NULL)")
        connection.table("tx").write_parquet(str(transactions))
        with pytest.raises(ValueError, match="inválidos"):
            prepare._cohort(transactions, cohort, [], 3)


def test_md1_real_http_matches_exported_representatives():
    root = module_path("md1")
    if root is None or not (root / bundle.PACKAGE).is_file():
        if os.environ.get("HM_MD1_REQUIRE_REAL") == "1":
            pytest.fail("Se exigió la auditoría local y falta el paquete privado")
        pytest.skip("Requiere el paquete privado MD1 en HM_ARTIFACT_ROOT")
    _offline_dependency("numpy")
    with ZipFile(root / bundle.PACKAGE) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for name, digest in manifest["sha256"].items():
            with archive.open(name) as source:
                assert file_digest(source, "sha256").hexdigest() == digest
        names = (*bundle.RUNTIME_FILES, prepare.SELECTION, prepare.FROZEN_K)
        private_files = {name: archive.read(name) for name in names}
    prepare.check_selection(private_files)
    cases = prepare.reference_cases(private_files)
    assert len(cases) == manifest["referencias_verificadas"] == 4
    assert manifest["fecha_referencia"] == "2020-09-23"
    assert manifest["periodo_inicio"] == "2018-09-20" and manifest["periodo_fin"] == "2020-09-22"
    assert manifest["registros"] == 31_788_324 and manifest["clientes_activos"] == 1_362_281
    assert manifest["representantes_en_cohorte"] == 4 and manifest["filas_invalidas"] == 0
    assert manifest["error_transformacion_control_numpy"] <= prepare.TOLERANCE
    assert manifest["error_distancia_control_numpy"] <= prepare.TOLERANCE
    assert manifest["suma_price_origen"] == pytest.approx(manifest["suma_price_cohorte"], rel=1e-12)
    expected_scores = bundle.csv_rows(private_files[bundle.RESULTS])
    with TestClient(app) as client:
        profiles = client.get("/api/v1/md1/perfiles")
        assert profiles.status_code == 200
        assert sum(p["count"] for p in profiles.json()["data"]) == 2000
        response = client.get("/api/v1/md1/evaluacion")
        assert response.status_code == 200
        evaluation = response.json()["data"]
        for case in cases:
            if case["modelo"] == "KMeans":
                prefix = ("Caso A" if case["segmento_referencia"] == 0 else "Caso B") + " · "
                example = {m["name"].removeprefix(prefix): m["value"] for m in evaluation["metrics"]
                           if m["name"].startswith(prefix)}
                assert example == case["rfm"]
                assert example != profiles.json()["data"][case["segmento_referencia"]]["medians"]
                response = client.post("/api/v1/md1/segmentar", json=case["rfm"])
                assert response.status_code == 200
                actual = response.json()["data"]
                assert actual["segment"] == case["segmento_referencia"]
                assert [distance["scaled_distance"] for distance in actual["distances"]] == pytest.approx(
                    case["distancias_numpy"], abs=prepare.TOLERANCE, rel=0,
                )
        for row in expected_scores:
            model = bundle.LABELS[row["modelo"]]
            for key, label in bundle.SCORES:
                (metric,) = [m for m in evaluation["metrics"] if m["name"] == label and m["metadata"]["model"] == model]
                assert metric["value"] == float(row[key])
                assert metric["metadata"]["partition"] == "test" and metric["metadata"]["sample_size"] == 2000
                assert metric["metadata"]["source"] == "md1/" + bundle.RESULTS
        for row in bundle.csv_rows(private_files[bundle.SENSITIVITY]):
            model = bundle.LABELS[row["modelo"]]
            for key, label in bundle.SENSITIVITY_SCORES:
                name = label + " · " + bundle.VARIANTS[row["variante"]]
                (metric,) = [m for m in evaluation["metrics"] if m["name"] == name and m["metadata"]["model"] == model]
                assert metric["value"] == float(row[key])
                metadata = metric["metadata"]
                assert metadata["partition"] == "validacion" and metadata["sample_size"] is None
                assert metadata["provisional"] and metadata["source"] == "md1/" + bundle.SENSITIVITY

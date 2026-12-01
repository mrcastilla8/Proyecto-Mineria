"""Pruebas unitarias y contractuales de MD4 con fixtures sintéticas aisladas en tmp_path."""

from __future__ import annotations

import csv
import gzip
import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import routes
from app.main import app
from app.modules.md4.artifacts import (
    CATALOG_FILENAMES,
    EMBEDDINGS_FILENAME,
    EVAL_CSV_FILENAME,
    EVAL_DICT_FILENAME,
    MANIFEST_FILENAME,
    MAPPING_FILENAME,
    MD4ArtifactCorruptedError,
    MD4ArtifactMissingError,
    audit_md4_artifacts,
    prepare_md4_artifacts,
    sha256_file,
)
from app.modules.md4.engine import COSINE_TOLERANCE
from app.modules.md4.npy_reader import save_npy_f32, save_npy_i32
from app.modules.md4.provider import provider


def _write_synthetic_md4_bundle(
    root_dir: Path,
    *,
    articles: list[dict[str, str]] | None = None,
    embeddings: list[list[float]] | None = None,
    mapping: list[int] | None = None,
    eval_rows: list[dict[str, str]] | None = None,
    eval_dict: dict | None = None,
    with_manifest: bool = True,
) -> Path:
    """Crea un conjunto sintético (SYNTHETIC_CONTRACT_TEST_ONLY) en tmp_path/md4."""
    md4_dir = root_dir / "md4"
    md4_dir.mkdir(parents=True, exist_ok=True)

    if articles is None:
        articles = [
            {
                "article_id": "0000000001",
                "name": "Camisa Lino Clásica",
                "product_type_name": "Shirt",
                "color": "White",
                "description": "Camisa ligera de lino manga larga",
            },
            {
                "article_id": "0000000002",
                "name": "Camisa Lino Duplicada",
                "product_type_name": "Shirt",
                "color": "White",
                "description": "Camisa ligera de lino manga larga",
            },
            {
                "article_id": "0000000003",
                "name": "Blusa Lino Suave",
                "product_type_name": "Shirt",
                "color": "Beige",
                "description": "Blusa fresca de lino cuello abierto",
            },
            {
                "article_id": "0000000004",
                "name": "Camisa Algodón Empate A",
                "product_type_name": "Shirt",
                "color": "Blue",
                "description": "Camisa casual algodón cuello clásico",
            },
            {
                "article_id": "0000000005",
                "name": "Camisa Algodón Empate B",
                "product_type_name": "Shirt",
                "color": "Blue",
                "description": "Camisa casual algodón variante",
            },
            {
                "article_id": "0000000006",
                "name": "Polo Básico Diario",
                "product_type_name": "T-shirt",
                "color": "Black",
                "description": "Polo cuello redondo algodón",
            },
            {
                "article_id": "0000000007",
                "name": "Pantalón Chino Recto",
                "product_type_name": "Trousers",
                "color": "Khaki",
                "description": "Pantalón corte recto gabardina",
            },
            {
                "article_id": "0000000008",
                "name": "Chaqueta Denim",
                "product_type_name": "Jacket",
                "color": "Dark Blue",
                "description": "Chaqueta mezclilla botones metálicos",
            },
            {
                "article_id": "0000000009",
                "name": "Chaqueta Denim Repetida",
                "product_type_name": "Jacket",
                "color": "Dark Blue",
                "description": "Chaqueta mezclilla botones metálicos",
            },
        ]

    if embeddings is None:
        # 7 textos únicos en 4D para pruebas deterministas de coseno y empates.
        embeddings = [
            [1.0, 0.0, 0.0, 0.0],    # 0 -> 0000000001 y 0000000002 (texto duplicado del origen)
            [0.9, 0.43589, 0.0, 0.0],  # 1 -> 0000000003 (coseno ~0.90)
            [0.8, 0.6, 0.0, 0.0],    # 2 -> 0000000004 (empate exacto 0.80)
            [0.8, 0.0, 0.6, 0.0],    # 3 -> 0000000005 (empate exacto 0.80)
            [0.6, 0.8, 0.0, 0.0],    # 4 -> 0000000006 (coseno 0.60)
            [0.2, 0.979796, 0.0, 0.0],  # 5 -> 0000000007 (coseno 0.20)
            [0.5, 0.866025, 0.0, 0.0],  # 6 -> 0000000008 y 0000000009 (coseno 0.50, único texto)
        ]

    if mapping is None:
        mapping = [0, 0, 1, 2, 3, 4, 5, 6, 6]

    catalog_path = md4_dir / CATALOG_FILENAMES[0]
    with gzip.open(catalog_path, "wt", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["article_id", "name", "product_type_name", "color", "description"],
        )
        writer.writeheader()
        writer.writerows(articles)

    emb_path = md4_dir / EMBEDDINGS_FILENAME
    map_path = md4_dir / MAPPING_FILENAME
    save_npy_f32(emb_path, embeddings)
    save_npy_i32(map_path, mapping)

    if eval_rows is None:
        eval_rows = [
            {"model": "SBERT", "cobertura_top5": "1.0", "proporcion_mismo_tipo_5": "0.66", "sample_size": "150"},
            {"model": "LSA", "cobertura_top5": "1.0", "proporcion_mismo_tipo_5": "0.54", "sample_size": "150"},
            {"model": "TF-IDF", "cobertura_top5": "1.0", "proporcion_mismo_tipo_5": "0.50", "sample_size": "150"},
        ]

    eval_csv_path = md4_dir / EVAL_CSV_FILENAME
    with eval_csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(eval_rows[0].keys()))
        writer.writeheader()
        writer.writerows(eval_rows)

    if eval_dict is None:
        eval_dict = {
            "partition": "validacion",
            "sample_size": 150,
            "provisional": True,
            "limitations": ["SYNTHETIC_CONTRACT_TEST_ONLY: evidencia sintética solo para pruebas"],
            "metrics": {
                "cobertura_top5": {
                    "unit": "proporción",
                    "definition": "Fracción de artículos de consulta con 5 vecinos válidos recuperados",
                    "formula": "consultas_con_5_vecinos / total_consultas",
                },
                "proporcion_mismo_tipo_5": {
                    "unit": "proporción",
                    "definition": "Proporción media de vecinos top-5 con el mismo product_type_name",
                    "formula": "sum(coincidencias_tipo) / (5 * n)",
                },
            },
        }
    eval_dict_path = md4_dir / EVAL_DICT_FILENAME
    eval_dict_path.write_text(json.dumps(eval_dict, ensure_ascii=False), encoding="utf-8")

    if with_manifest:
        files_hashes = {
            p.name: sha256_file(p)
            for p in (catalog_path, emb_path, map_path, eval_csv_path, eval_dict_path)
        }
        (md4_dir / MANIFEST_FILENAME).write_text(
            json.dumps({"artifact_version": "test-1.0.0", "files": files_hashes}),
            encoding="utf-8",
        )
    return md4_dir


@pytest.fixture
def md4_env(monkeypatch, tmp_path):
    md4_dir = _write_synthetic_md4_bundle(tmp_path)
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    provider.reset()
    try:
        yield tmp_path, md4_dir
    finally:
        provider.reset()
        routes.providers.clear()
        routes.dependency_failures.clear()


def test_audit_preserves_leading_zeros_and_alignment(md4_env):
    _root, md4_dir = md4_env
    result = audit_md4_artifacts(md4_dir, expected_dim=4)
    assert result.article_count == 9
    assert result.unique_text_count == 7
    assert result.embedding_dim == 4
    assert result.has_verified_photos is False
    assert set(result.sha256) == {
        CATALOG_FILENAMES[0],
        EMBEDDINGS_FILENAME,
        MAPPING_FILENAME,
        EVAL_CSV_FILENAME,
        EVAL_DICT_FILENAME,
    }


def test_audit_rejects_wrong_dimension_and_missing_files(tmp_path):
    md4_dir = _write_synthetic_md4_bundle(tmp_path)
    with pytest.raises(MD4ArtifactCorruptedError, match="Dimensión"):
        audit_md4_artifacts(md4_dir, expected_dim=384)

    (md4_dir / EMBEDDINGS_FILENAME).unlink()
    with pytest.raises(MD4ArtifactMissingError):
        audit_md4_artifacts(md4_dir)


def test_audit_rejects_corrupted_hash_truncated_id_and_invalid_vectors(tmp_path):
    # 1. Hash alterado en manifest
    dir_hash = _write_synthetic_md4_bundle(tmp_path / "case_hash")
    manifest = json.loads((dir_hash / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    manifest["files"][EMBEDDINGS_FILENAME] = "0" * 64
    (dir_hash / MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(MD4ArtifactCorruptedError, match="SHA-256"):
        audit_md4_artifacts(dir_hash)

    # 2. article_id sin ceros iniciales (truncado)
    bad_articles = [
        {
            "article_id": "108775015",
            "name": "Prenda",
            "product_type_name": "Shirt",
            "color": "Black",
            "description": "Desc",
        }
    ]
    dir_id = _write_synthetic_md4_bundle(
        tmp_path / "case_id",
        articles=bad_articles,
        embeddings=[[1.0, 0.0]],
        mapping=[0],
        with_manifest=False,
    )
    with pytest.raises(MD4ArtifactCorruptedError, match="10 dígitos"):
        audit_md4_artifacts(dir_id)

    # 3. Vector con NaN o norma cero
    dir_nan = _write_synthetic_md4_bundle(
        tmp_path / "case_nan",
        articles=[
            {
                "article_id": "0000000001",
                "name": "Prenda",
                "product_type_name": "Shirt",
                "color": "Black",
                "description": "Desc",
            }
        ],
        embeddings=[[float("nan"), 1.0]],
        mapping=[0],
        with_manifest=False,
    )
    with pytest.raises(MD4ArtifactCorruptedError, match="NaN"):
        audit_md4_artifacts(dir_nan)

    dir_zero = _write_synthetic_md4_bundle(
        tmp_path / "case_zero",
        articles=[
            {
                "article_id": "0000000001",
                "name": "Prenda",
                "product_type_name": "Shirt",
                "color": "Black",
                "description": "Desc",
            }
        ],
        embeddings=[[0.0, 0.0]],
        mapping=[0],
        with_manifest=False,
    )
    with pytest.raises(MD4ArtifactCorruptedError, match="norma cero"):
        audit_md4_artifacts(dir_zero)

    # 4. Desalineación longitud mapping vs catálogo
    dir_misalign = _write_synthetic_md4_bundle(
        tmp_path / "case_misalign",
        articles=[
            {
                "article_id": "0000000001",
                "name": "Prenda",
                "product_type_name": "Shirt",
                "color": "Black",
                "description": "Desc",
            }
        ],
        embeddings=[[1.0, 0.0]],
        mapping=[0, 0],
        with_manifest=False,
    )
    with pytest.raises(MD4ArtifactCorruptedError, match="Desalineación"):
        audit_md4_artifacts(dir_misalign)


def test_prepare_and_audit_offline_roundtrip(tmp_path):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    src_csv = raw_dir / "articles.csv"
    with src_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["article_id", "prod_name", "product_type_name", "colour_group_name", "detail_desc"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "article_id": "108775015",  # debe normalizarse a 0108775015
                "prod_name": "Strap top",
                "product_type_name": "Vest top",
                "colour_group_name": "Black",
                "detail_desc": "Jersey top with narrow shoulder straps",
            }
        )
        writer.writerow(
            {
                "article_id": "0108775044",
                "prod_name": "Strap top",
                "product_type_name": "Vest top",
                "colour_group_name": "White",
                "detail_desc": "Ribbed strap top",
            }
        )
    emb_src = raw_dir / "emb.npy"
    map_src = raw_dir / "map.npy"
    save_npy_f32(emb_src, [[1.0, 0.0], [0.8, 0.6]])
    save_npy_i32(map_src, [0, 1])

    eval_csv = raw_dir / "eval.csv"
    eval_csv.write_text("model,metric,value\nSBERT,cobertura_top5,1.0\n", encoding="utf-8")
    eval_dict = raw_dir / "eval.json"
    eval_dict.write_text(json.dumps({"partition": "validacion", "sample_size": 2}), encoding="utf-8")

    out_dir = tmp_path / "prepared" / "md4"
    audit = prepare_md4_artifacts(
        catalog_source=src_csv,
        embeddings_source=emb_src,
        mapping_source=map_src,
        eval_csv_source=eval_csv,
        eval_dict_source=eval_dict,
        output_dir=out_dir,
        expected_dim=2,
    )
    assert audit.article_count == 2
    assert (out_dir / MANIFEST_FILENAME).is_file()


def test_http_catalog_search_filters_pagination_and_empty(md4_env):
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["modules"]["md4"]["available"] is True

        manifest = client.get("/api/v1/manifest")
        assert manifest.status_code == 200
        assert len(manifest.json()["artifacts"]) == 5
        assert str(md4_env[0]) not in manifest.text

        res = client.get("/api/v1/md4/articulos?q=0000000001")
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["total"] == 1
        assert data["items"][0]["article_id"] == "0000000001"

        filtered = client.get("/api/v1/md4/articulos?product_type_name=Shirt&offset=1&limit=2")
        assert filtered.status_code == 200
        fdata = filtered.json()["data"]
        assert fdata["total"] == 5
        assert fdata["offset"] == 1
        assert fdata["limit"] == 2
        assert len(fdata["items"]) == 2

        empty = client.get("/api/v1/md4/articulos?q=inexistente_xyz")
        assert empty.status_code == 200
        assert empty.json()["data"]["total"] == 0
        assert empty.json()["data"]["items"] == []


def test_http_similarity_cosine_dedup_tiebreak_and_errors(md4_env):
    with TestClient(app) as client:
        res = client.post("/api/v1/md4/similares", json={"article_id": "0000000001", "top_k": 5})
        assert res.status_code == 200
        payload = res.json()
        neighbors = payload["data"]["neighbors"]
        ids = [n["article"]["article_id"] for n in neighbors]

        # Excluye origen (0000000001) y su texto duplicado (0000000002).
        assert "0000000001" not in ids
        assert "0000000002" not in ids
        # Para texto 6 (0000000008 y 0000000009), solo aparece el representante de menor ID (0000000008).
        assert "0000000009" not in ids

        # Orden esperado: 0000000003 (0.9), empate 0000000004 (0.8) antes que 0000000005 (0.8),
        # luego 0000000006 (0.6) y 0000000008 (0.5).
        assert ids == ["0000000003", "0000000004", "0000000005", "0000000006", "0000000008"]
        expected_cosines = [0.9, 0.8, 0.8, 0.6, 0.5]
        for neighbor, expected in zip(neighbors, expected_cosines, strict=True):
            assert math.isclose(neighbor["cosine"], expected, abs_tol=COSINE_TOLERANCE)

        # ID inexistente -> 404
        not_found = client.post("/api/v1/md4/similares", json={"article_id": "9999999999", "top_k": 5})
        assert not_found.status_code == 404
        assert not_found.json()["error"]["code"] == "not_found"

        # Validaciones contractuales -> 422
        assert client.post("/api/v1/md4/similares", json={"article_id": "123", "top_k": 5}).status_code == 422
        assert client.post("/api/v1/md4/similares", json={"article_id": "0000000001", "top_k": 3}).status_code == 422
        assert client.get("/api/v1/md4/articulos?limit=51").status_code == 422


def test_similarity_does_not_pad_when_fewer_than_five_neighbors(monkeypatch, tmp_path):
    articles = [
        {"article_id": "0000000001", "name": "A", "product_type_name": "Shirt", "color": "Black", "description": "Uno"},
        {"article_id": "0000000002", "name": "B", "product_type_name": "Shirt", "color": "Black", "description": "Uno dup"},
        {"article_id": "0000000003", "name": "C", "product_type_name": "Shirt", "color": "White", "description": "Dos"},
    ]
    _write_synthetic_md4_bundle(
        tmp_path,
        articles=articles,
        embeddings=[[1.0, 0.0], [0.8, 0.6]],
        mapping=[0, 0, 1],
    )
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    provider.reset()
    try:
        with TestClient(app) as client:
            res = client.post("/api/v1/md4/similares", json={"article_id": "0000000001", "top_k": 5})
            assert res.status_code == 200
            neighbors = res.json()["data"]["neighbors"]
            assert len(neighbors) == 1
            assert neighbors[0]["article"]["article_id"] == "0000000003"
    finally:
        provider.reset()
        routes.providers.clear()


def test_evaluation_endpoint_and_unavailable_state(monkeypatch, md4_env):
    with TestClient(app) as client:
        res = client.get("/api/v1/md4/evaluacion")
        assert res.status_code == 200
        payload = res.json()
        assert len(payload["data"]["metrics"]) == 6
        assert any("all-MiniLM-L6-v2" in note for note in payload["data"]["notes"])

    # Sin HM_ARTIFACT_ROOT debe devolver 503 y status available=False
    monkeypatch.delenv("HM_ARTIFACT_ROOT", raising=False)
    provider.reset()
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["modules"]["md4"]["available"] is False
        assert client.get("/api/v1/md4/articulos").status_code == 503
        assert client.post("/api/v1/md4/similares", json={"article_id": "0000000001", "top_k": 5}).status_code == 503
        assert client.get("/api/v1/md4/evaluacion").status_code == 503

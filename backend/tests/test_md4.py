"""Pruebas unitarias, de regresión y contractuales de MD4 con fixtures sintéticas en tmp_path."""

from __future__ import annotations

import asyncio
import csv
import gzip
import json
import math
import os
import sys
import threading
import time
import types
import importlib.util
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core import routes
from app.main import app
from app.modules.md4.artifacts import (
    CATALOG_DERIVED_COLUMNS,
    CATALOG_FILENAMES,
    EMBEDDINGS_FILENAME,
    EVAL_COUNTS_CSV_FILENAME,
    EVAL_CSV_FILENAME,
    EVAL_DICT_FILENAME,
    EVAL_STATUS_FILENAME,
    EVAL_SUMMARY_CSV_FILENAME,
    MANIFEST_FILENAME,
    MAPPING_FILENAME,
    PARQUET_DIRECT_COLUMNS,
    PRODUCTION_INVARIANTS,
    MD4ArtifactCorruptedError,
    MD4ArtifactMissingError,
    MD4Invariants,
    audit_md4_artifacts,
    prepare_md4_artifacts,
    sha256_file,
    verify_catalog_against_parquet,
)
from app.modules.md4.catalog import MD4Catalog
from app.modules.md4.engine import COSINE_TOLERANCE, CosineSimilarityEngine
from app.modules.md4.npy_reader import load_npy, save_npy_f32, save_npy_i32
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
    with_summary_eval: bool = False,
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
                "fila_texto_unico": "0",
            },
            {
                "article_id": "0000000002",
                "name": "Camisa Lino Duplicada",
                "product_type_name": "Shirt",
                "color": "White",
                "description": "Camisa ligera de lino manga larga",
                "fila_texto_unico": "0",
            },
            {
                "article_id": "0000000003",
                "name": "Blusa Lino Suave",
                "product_type_name": "Shirt",
                "color": "Beige",
                "description": "Blusa fresca de lino cuello abierto",
                "fila_texto_unico": "1",
            },
            {
                "article_id": "0000000004",
                "name": "Camisa Algodón Empate A",
                "product_type_name": "Shirt",
                "color": "Blue",
                "description": "Camisa casual algodón cuello clásico",
                "fila_texto_unico": "2",
            },
            {
                "article_id": "0000000005",
                "name": "Camisa Algodón Empate B",
                "product_type_name": "Shirt",
                "color": "Blue",
                "description": "Camisa casual algodón variante",
                "fila_texto_unico": "3",
            },
            {
                "article_id": "0000000006",
                "name": "Polo Básico Diario",
                "product_type_name": "T-shirt",
                "color": "Black",
                "description": "Polo cuello redondo algodón",
                "fila_texto_unico": "4",
            },
            {
                "article_id": "0000000007",
                "name": "Pantalón Chino Recto",
                "product_type_name": "Trousers",
                "color": "Khaki",
                "description": "Pantalón corte recto gabardina",
                "fila_texto_unico": "5",
            },
            {
                "article_id": "0000000008",
                "name": "Chaqueta Denim",
                "product_type_name": "Jacket",
                "color": "Dark Blue",
                "description": "Chaqueta mezclilla botones metálicos",
                "fila_texto_unico": "6",
            },
            {
                "article_id": "0000000009",
                "name": "Chaqueta Denim Repetida",
                "product_type_name": "Jacket",
                "color": "Dark Blue",
                "description": "Chaqueta mezclilla botones metálicos",
                "fila_texto_unico": "6",
            },
        ]

    if embeddings is None:
        embeddings = [
            [1.0, 0.0, 0.0, 0.0],       # 0 -> 0000000001 y 0000000002
            [0.9, 0.43589, 0.0, 0.0],   # 1 -> 0000000003 (cos ~0.90)
            [0.8, 0.6, 0.0, 0.0],       # 2 -> 0000000004 (empate exacto 0.80)
            [0.8, 0.0, 0.6, 0.0],       # 3 -> 0000000005 (empate exacto 0.80)
            [0.6, 0.8, 0.0, 0.0],       # 4 -> 0000000006 (cos 0.60)
            [0.2, 0.979796, 0.0, 0.0],  # 5 -> 0000000007 (cos 0.20)
            [0.5, 0.866025, 0.0, 0.0],  # 6 -> 0000000008 y 0000000009 (cos 0.50)
        ]

    if mapping is None:
        mapping = [0, 0, 1, 2, 3, 4, 5, 6, 6]

    fieldnames = list(articles[0].keys())
    catalog_path = md4_dir / CATALOG_FILENAMES[0]
    with gzip.open(catalog_path, "wt", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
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
            "partition": "no_aplica",
            "sample_size": 150,
            "provisional": True,
            "limitations": ["SYNTHETIC_CONTRACT_TEST_ONLY: evidencia sintética solo para pruebas"],
            "metrics": {
                "cobertura_top5": {
                    "unit": "proporción de cobertura @5",
                    "definition": "Fracción de consultas con 5 vecinos válidos",
                    "formula": "recuperados / (consultas * 5)",
                    "provisional": False,
                },
                "proporcion_mismo_tipo_5": {
                    "unit": "proporción mismo tipo @5",
                    "definition": "Proporción media de vecinos top-5 con mismo product_type_name",
                    "formula": "pares_mismo_tipo / (consultas * 5)",
                    "provisional": True,
                },
            },
        }
    eval_dict_path = md4_dir / EVAL_DICT_FILENAME
    eval_dict_path.write_text(json.dumps(eval_dict, ensure_ascii=False), encoding="utf-8")

    tracked = [catalog_path, emb_path, map_path, eval_csv_path, eval_dict_path]
    if with_summary_eval:
        summary_csv = md4_dir / EVAL_SUMMARY_CSV_FILENAME
        summary_csv.write_text(
            "modelo,regimen,k,D,recuperados,vacantes,TCC_at_k,TCT_at_k_PROPUESTA,"
            "TCMG_at_k_PROPUESTA,TDIG_at_k_PROPUESTA,TCTipo_at_k_PROPUESTA,"
            "TDIT_at_k_PROPUESTA,tasa_mismo_departamento,tasa_intertipo,estado_definiciones\n"
            "SBERT,completo,5,150,150,0,1.0,1.0,0.86,0.14,0.66,0.34,0.43,0.34,PROPUESTAS_PENDIENTES_RATIFICACION\n"
            "LSA,completo,5,150,150,0,1.0,1.0,0.8133333333333334,0.18666666666666668,0.54,0.46,0.38,0.46,PROPUESTAS_PENDIENTES_RATIFICACION\n"
            "TFIDF,completo,5,150,150,0,1.0,1.0,0.7866666666666666,0.21333333333333335,0.50,0.50,0.35333333333333333,0.50,PROPUESTAS_PENDIENTES_RATIFICACION\n",
            encoding="utf-8",
        )
        counts_csv = md4_dir / EVAL_COUNTS_CSV_FILENAME
        counts_csv.write_text(
            "modelo,regimen,k,vecinos,macrogrupo_igual,departamento_igual,tipo_igual,denominador,vacantes\n"
            "SBERT,completo,5,150,129,65,99,150,0\n"
            "LSA,completo,5,150,122,57,81,150,0\n"
            "TFIDF,completo,5,150,118,53,75,150,0\n",
            encoding="utf-8",
        )
        status_json = md4_dir / EVAL_STATUS_FILENAME
        status_json.write_text(
            json.dumps(
                {
                    "estado": "EVALUACION_INCOMPLETA",
                    "invariantes_aprobadas": True,
                    "evaluacion_humana_real": False,
                }
            ),
            encoding="utf-8",
        )
        tracked.extend([summary_csv, counts_csv, status_json])

    if with_manifest:
        files_hashes = {p.name: sha256_file(p) for p in tracked}
        (md4_dir / MANIFEST_FILENAME).write_text(
            json.dumps(
                {
                    "model": PRODUCTION_INVARIANTS.model_name,
                    "artifact_version": "test-1.0.0",
                    "article_count": len(articles),
                    "unique_text_count": len(embeddings),
                    "embedding_dim": len(embeddings[0]),
                    "files": files_hashes,
                }
            ),
            encoding="utf-8",
        )
    return md4_dir


@pytest.fixture
def md4_env(monkeypatch, tmp_path):
    md4_dir = _write_synthetic_md4_bundle(tmp_path)
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    provider.configure_for_test(invariants=None, require_manifest=True)
    try:
        yield tmp_path, md4_dir
    finally:
        provider.reset()
        routes.providers.clear()
        routes.dependency_failures.clear()


def test_audit_preserves_leading_zeros_and_alignment(md4_env):
    _root, md4_dir = md4_env
    result = audit_md4_artifacts(md4_dir, invariants=None, expected_dim=4)
    assert result.article_count == 9
    assert result.unique_text_count == 7
    assert result.embedding_dim == 4
    assert result.alignment_verified is True
    assert result.has_verified_photos is False
    assert set(result.sha256) == {
        CATALOG_FILENAMES[0],
        EMBEDDINGS_FILENAME,
        MAPPING_FILENAME,
        EVAL_CSV_FILENAME,
        EVAL_DICT_FILENAME,
    }


def test_production_invariants_reject_wrong_counts_and_missing_manifest(monkeypatch, tmp_path):
    md4_dir = _write_synthetic_md4_bundle(tmp_path)
    # Con invariantes de producción activas (105542 / 43779 / 384), un bundle pequeño debe fallar.
    with pytest.raises(MD4ArtifactCorruptedError, match="105542"):
        audit_md4_artifacts(md4_dir, invariants=PRODUCTION_INVARIANTS)

    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    provider.reset()
    try:
        assert provider.status().available is False
        assert "105542" in (provider.status().reason or "")
    finally:
        provider.reset()

    # Manifest ausente obligatorio debe ser rechazado.
    (md4_dir / MANIFEST_FILENAME).unlink()
    with pytest.raises(MD4ArtifactMissingError, match="Manifest obligatorio"):
        audit_md4_artifacts(md4_dir, invariants=None, require_manifest=True)


def test_audit_rejects_incomplete_manifest_and_misaligned_fila_texto_unico(tmp_path):
    md4_dir = _write_synthetic_md4_bundle(tmp_path / "incomplete")
    manifest = json.loads((md4_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    del manifest["files"][EMBEDDINGS_FILENAME]
    (md4_dir / MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(MD4ArtifactCorruptedError, match="Hash ausente"):
        audit_md4_artifacts(md4_dir, invariants=None, require_manifest=True)

    # fila_texto_unico en catálogo distinta a articulo_a_texto_unico.npy
    bad_articles = [
        {
            "article_id": "0000000001",
            "name": "Uno",
            "product_type_name": "Shirt",
            "color": "Black",
            "description": "Desc uno",
            "fila_texto_unico": "1",
        },
        {
            "article_id": "0000000002",
            "name": "Dos",
            "product_type_name": "Shirt",
            "color": "White",
            "description": "Desc dos",
            "fila_texto_unico": "0",
        },
    ]
    dir_bad_align = _write_synthetic_md4_bundle(
        tmp_path / "bad_align",
        articles=bad_articles,
        embeddings=[[1.0, 0.0], [0.0, 1.0]],
        mapping=[0, 1],
    )
    with pytest.raises(MD4ArtifactCorruptedError, match="Desalineación fila a fila"):
        audit_md4_artifacts(dir_bad_align, invariants=None)


def test_disordered_catalog_preserves_exact_mapping_and_ranking(tmp_path):
    """Regresión MD4-OBS-01: catálogo deliberadamente desordenado + mapping no trivial."""
    # Orden intencionalmente invertido/mezclado respecto a article_id:
    articles = [
        {
            "article_id": "0000000090",
            "name": "Origen Desordenado",
            "product_type_name": "Shirt",
            "color": "White",
            "description": "Texto origen",
            "fila_texto_unico": "2",
        },
        {
            "article_id": "0000000010",
            "name": "Lejano",
            "product_type_name": "Shirt",
            "color": "Black",
            "description": "Texto lejano",
            "fila_texto_unico": "0",
        },
        {
            "article_id": "0000000050",
            "name": "Muy Cercano",
            "product_type_name": "Shirt",
            "color": "Blue",
            "description": "Texto cercano",
            "fila_texto_unico": "1",
        },
        {
            "article_id": "0000000005",
            "name": "Duplicado del Origen",
            "product_type_name": "Shirt",
            "color": "White",
            "description": "Texto origen",
            "fila_texto_unico": "2",
        },
    ]
    embeddings = [
        [0.0, 1.0],       # text 0 -> 0000000010 (coseno 0.0 con origen)
        [0.98, 0.198997], # text 1 -> 0000000050 (coseno 0.98 con origen)
        [1.0, 0.0],       # text 2 -> 0000000090 y 0000000005 (origen)
    ]
    mapping = [2, 0, 1, 2]
    md4_dir = _write_synthetic_md4_bundle(
        tmp_path,
        articles=articles,
        embeddings=embeddings,
        mapping=mapping,
    )
    audit = audit_md4_artifacts(md4_dir, invariants=None)
    assert audit.alignment_verified is True

    map_arr = load_npy(md4_dir / MAPPING_FILENAME)
    emb_arr = load_npy(md4_dir / EMBEDDINGS_FILENAME)
    catalog = MD4Catalog.load(md4_dir / CATALOG_FILENAMES[0], mapping_array=map_arr)
    engine = CosineSimilarityEngine(catalog, emb_arr, map_arr)

    res = engine.find_similar("0000000090", top_k=5)
    ids = [n.article.article_id for n in res.neighbors]
    # 0000000005 comparte text_idx 2 con 0000000090 -> debe quedar excluido aunque aparezca al final del CSV.
    # 0000000050 debe quedar primero (cos 0.98) y 0000000010 segundo (cos 0.0).
    assert ids == ["0000000050", "0000000010"]


def test_near_tie_scores_are_not_inverted_by_rounding(tmp_path):
    """Regresión MD4-OBS-04: diferencias menores a 1e-5 conservan orden exacto sin redondeo."""
    articles = [
        {"article_id": "0000000001", "name": "Origen", "product_type_name": "Shirt", "color": "Black", "description": "A", "fila_texto_unico": "0"},
        {"article_id": "0000000002", "name": "Casi Empate Menor", "product_type_name": "Shirt", "color": "Black", "description": "B", "fila_texto_unico": "1"},
        {"article_id": "0000000003", "name": "Casi Empate Mayor", "product_type_name": "Shirt", "color": "Black", "description": "C", "fila_texto_unico": "2"},
    ]
    # 0.9000001 vs 0.9000009: diferencia 8e-7 (< 1e-5); si se redondeara a 6/5 decimales,
    # 0000000002 empataría o ganaría por article_id pese a tener menor similitud coseno real.
    v1_y = math.sqrt(1.0 - 0.9000001 ** 2)
    v2_y = math.sqrt(1.0 - 0.9000009 ** 2)
    md4_dir = _write_synthetic_md4_bundle(
        tmp_path,
        articles=articles,
        embeddings=[[1.0, 0.0], [0.9000001, v1_y], [0.9000009, v2_y]],
        mapping=[0, 1, 2],
    )
    map_arr = load_npy(md4_dir / MAPPING_FILENAME)
    emb_arr = load_npy(md4_dir / EMBEDDINGS_FILENAME)
    catalog = MD4Catalog.load(md4_dir / CATALOG_FILENAMES[0], mapping_array=map_arr)
    engine = CosineSimilarityEngine(catalog, emb_arr, map_arr)

    res = engine.find_similar("0000000001", top_k=5)
    assert [n.article.article_id for n in res.neighbors] == ["0000000003", "0000000002"]
    assert res.neighbors[0].cosine > res.neighbors[1].cosine


def test_audit_rejects_corrupted_hash_truncated_id_and_invalid_vectors(tmp_path):
    dir_hash = _write_synthetic_md4_bundle(tmp_path / "case_hash")
    manifest = json.loads((dir_hash / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    manifest["files"][EMBEDDINGS_FILENAME] = "0" * 64
    (dir_hash / MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(MD4ArtifactCorruptedError, match="SHA-256"):
        audit_md4_artifacts(dir_hash, invariants=None)

    bad_articles = [
        {
            "article_id": "108775015",
            "name": "Prenda",
            "product_type_name": "Shirt",
            "color": "Black",
            "description": "Desc",
            "fila_texto_unico": "0",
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
        audit_md4_artifacts(dir_id, invariants=None, require_manifest=False)

    dir_nan = _write_synthetic_md4_bundle(
        tmp_path / "case_nan",
        articles=[
            {
                "article_id": "0000000001",
                "name": "Prenda",
                "product_type_name": "Shirt",
                "color": "Black",
                "description": "Desc",
                "fila_texto_unico": "0",
            }
        ],
        embeddings=[[float("nan"), 1.0]],
        mapping=[0],
        with_manifest=False,
    )
    with pytest.raises(MD4ArtifactCorruptedError, match="NaN"):
        audit_md4_artifacts(dir_nan, invariants=None, require_manifest=False)

    dir_zero = _write_synthetic_md4_bundle(
        tmp_path / "case_zero",
        articles=[
            {
                "article_id": "0000000001",
                "name": "Prenda",
                "product_type_name": "Shirt",
                "color": "Black",
                "description": "Desc",
                "fila_texto_unico": "0",
            }
        ],
        embeddings=[[0.0, 0.0]],
        mapping=[0],
        with_manifest=False,
    )
    with pytest.raises(MD4ArtifactCorruptedError, match="norma cero"):
        audit_md4_artifacts(dir_zero, invariants=None, require_manifest=False)


def test_atomic_prepare_preserves_previous_artifacts_on_failure(tmp_path):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    src_csv = raw_dir / "articles.csv"
    with src_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["article_id", "prod_name", "product_type_name", "colour_group_name", "detail_desc", "fila_texto_unico"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "article_id": "108775015",
                "prod_name": "Strap top",
                "product_type_name": "Vest top",
                "colour_group_name": "Black",
                "detail_desc": "Jersey top",
                "fila_texto_unico": "0",
            }
        )
        writer.writerow(
            {
                "article_id": "0108775044",
                "prod_name": "Strap top",
                "product_type_name": "Vest top",
                "colour_group_name": "White",
                "detail_desc": "Ribbed strap top",
                "fila_texto_unico": "1",
            }
        )
    emb_src = raw_dir / "emb.npy"
    map_src = raw_dir / "map.npy"
    save_npy_f32(emb_src, [[1.0, 0.0], [0.8, 0.6]])
    save_npy_i32(map_src, [0, 1])

    eval_csv = raw_dir / "eval.csv"
    eval_csv.write_text("model,metric,value\nSBERT,cobertura_top5,1.0\n", encoding="utf-8")
    eval_dict = raw_dir / "eval.json"
    eval_dict.write_text(
        json.dumps(
            {
                "partition": "no_aplica",
                "sample_size": 2,
                "metrics": {"cobertura_top5": {"unit": "proporción"}},
            }
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "prepared" / "md4"
    audit = prepare_md4_artifacts(
        catalog_source=src_csv,
        embeddings_source=emb_src,
        mapping_source=map_src,
        eval_csv_source=eval_csv,
        eval_dict_source=eval_dict,
        output_dir=out_dir,
        invariants=None,
        expected_dim=2,
    )
    assert audit.article_count == 2
    prev_manifest = (out_dir / MANIFEST_FILENAME).read_text(encoding="utf-8")

    # Si un segundo prepare falla (dimensión equivocada), los artefactos previos quedan intactos.
    with pytest.raises(MD4ArtifactCorruptedError):
        prepare_md4_artifacts(
            catalog_source=src_csv,
            embeddings_source=emb_src,
            mapping_source=map_src,
            eval_csv_source=eval_csv,
            eval_dict_source=eval_dict,
            output_dir=out_dir,
            invariants=None,
            expected_dim=384,
        )
    assert (out_dir / MANIFEST_FILENAME).read_text(encoding="utf-8") == prev_manifest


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
        # Orden esperado: 0000000003 (0.9), empate 0000000004 (0.8) antes que 0000000005 (0.8),
        # luego 0000000006 (0.6) y 0000000008 (0.5, menor ID del texto 6).
        assert ids == ["0000000003", "0000000004", "0000000005", "0000000006", "0000000008"]
        expected_cosines = [0.9, 0.8, 0.8, 0.6, 0.5]
        for neighbor, expected in zip(neighbors, expected_cosines, strict=True):
            assert math.isclose(neighbor["cosine"], expected, abs_tol=COSINE_TOLERANCE)

        not_found = client.post("/api/v1/md4/similares", json={"article_id": "9999999999", "top_k": 5})
        assert not_found.status_code == 404
        assert not_found.json()["error"]["code"] == "not_found"

        assert client.post("/api/v1/md4/similares", json={"article_id": "123", "top_k": 5}).status_code == 422
        assert client.post("/api/v1/md4/similares", json={"article_id": "0000000001", "top_k": 3}).status_code == 422
        assert client.get("/api/v1/md4/articulos?limit=51").status_code == 422


def test_similarity_does_not_pad_when_fewer_than_five_neighbors(monkeypatch, tmp_path):
    articles = [
        {"article_id": "0000000001", "name": "A", "product_type_name": "Shirt", "color": "Black", "description": "Uno", "fila_texto_unico": "0"},
        {"article_id": "0000000002", "name": "B", "product_type_name": "Shirt", "color": "Black", "description": "Uno dup", "fila_texto_unico": "0"},
        {"article_id": "0000000003", "name": "C", "product_type_name": "Shirt", "color": "White", "description": "Dos", "fila_texto_unico": "1"},
    ]
    _write_synthetic_md4_bundle(
        tmp_path,
        articles=articles,
        embeddings=[[1.0, 0.0], [0.8, 0.6]],
        mapping=[0, 0, 1],
    )
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    provider.configure_for_test(invariants=None, require_manifest=True)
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

def test_evaluation_real_summary_schema_and_unavailable_state(monkeypatch, tmp_path):
    _write_synthetic_md4_bundle(tmp_path, with_summary_eval=True)
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    provider.configure_for_test(invariants=None, require_manifest=True)
    try:
        with TestClient(app) as client:
            res = client.get("/api/v1/md4/evaluacion")
            assert res.status_code == 200
            payload = res.json()
            metrics = payload["data"]["metrics"]
            assert len(metrics) == 9
            # Ninguna métrica asume partición "validacion" arbitrariamente.
            assert all(m["metadata"]["partition"] == "no_aplica" for m in metrics)
            tcc_metrics = [m for m in metrics if "TCC@5" in m["name"]]
            proposed_metrics = [m for m in metrics if "TCMG@5" in m["name"] or "TCTipo@5" in m["name"]]
            assert all(m["metadata"]["provisional"] is False for m in tcc_metrics)
            assert all(m["metadata"]["provisional"] is True for m in proposed_metrics)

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
    finally:
        provider.reset()
        routes.providers.clear()


def _write_prepare_sources(
    base_dir: Path,
    *,
    tag: str,
    emb_rows: list[list[float]],
    map_rows: list[int],
    metric_value: str,
) -> tuple[Path, Path, Path, Path, Path]:
    base_dir.mkdir(parents=True, exist_ok=True)
    src_csv = base_dir / "articles.csv"
    with src_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["article_id", "prod_name", "product_type_name", "colour_group_name", "detail_desc", "fila_texto_unico"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "article_id": "0108775015",
                "prod_name": f"Strap top {tag}",
                "product_type_name": "Vest top",
                "colour_group_name": "Black",
                "detail_desc": f"Jersey top {tag}",
                "fila_texto_unico": str(map_rows[0]),
            }
        )
        writer.writerow(
            {
                "article_id": "0108775044",
                "prod_name": f"Strap top B {tag}",
                "product_type_name": "Vest top",
                "colour_group_name": "White",
                "detail_desc": f"Ribbed strap top {tag}",
                "fila_texto_unico": str(map_rows[1]),
            }
        )
    emb_src = base_dir / "emb.npy"
    map_src = base_dir / "map.npy"
    save_npy_f32(emb_src, emb_rows)
    save_npy_i32(map_src, map_rows)
    eval_csv = base_dir / "eval.csv"
    eval_csv.write_text(f"model,metric,value\nSBERT,cobertura_top5,{metric_value}\n", encoding="utf-8")
    eval_dict = base_dir / "eval.json"
    eval_dict.write_text(
        json.dumps(
            {
                "partition": "no_aplica",
                "sample_size": 2,
                "version_tag": tag,
                "metrics": {"cobertura_top5": {"unit": "proporción"}},
            }
        ),
        encoding="utf-8",
    )
    return src_csv, emb_src, map_src, eval_csv, eval_dict


def test_promotion_rollback_restores_previous_version_on_injected_error(tmp_path):
    """Regresión MD4-AUD-10 / AUD-17: tras promover al menos un archivo v2, fallo revierte todo a v1."""
    v1_csv, v1_emb, v1_map, v1_ev_csv, v1_ev_json = _write_prepare_sources(
        tmp_path / "raw_v1",
        tag="v1",
        emb_rows=[[1.0, 0.0], [0.8, 0.6]],
        map_rows=[0, 1],
        metric_value="1.0",
    )
    v2_csv, v2_emb, v2_map, v2_ev_csv, v2_ev_json = _write_prepare_sources(
        tmp_path / "raw_v2",
        tag="v2",
        emb_rows=[[0.6, 0.8], [0.0, 1.0]],
        map_rows=[1, 0],
        metric_value="0.9",
    )

    out_dir = tmp_path / "published" / "md4"
    prepare_md4_artifacts(
        catalog_source=v1_csv,
        embeddings_source=v1_emb,
        mapping_source=v1_map,
        eval_csv_source=v1_ev_csv,
        eval_dict_source=v1_ev_json,
        output_dir=out_dir,
        artifact_version="v1-estable",
        invariants=None,
        expected_dim=2,
    )
    v1_hashes = {
        p.name: sha256_file(p)
        for p in out_dir.iterdir()
        if p.is_file()
    }
    assert MANIFEST_FILENAME in v1_hashes
    assert len(v1_hashes) == 6

    # Permitir que el primer archivo v2 llegue realmente a out_dir y fallar en el segundo reemplazo.
    promote_calls = 0
    promoted_to_dest: list[str] = []

    def failing_replace(src: Path, dst: Path):
        nonlocal promote_calls
        if dst.parent == out_dir:
            promote_calls += 1
            if promote_calls == 1:
                os.replace(src, dst)
                assert dst.is_file()
                assert sha256_file(dst) != v1_hashes[dst.name]
                promoted_to_dest.append(dst.name)
                return None
            if promote_calls >= 2:
                raise PermissionError("Archivo bloqueado simulado en Windows durante promoción")
        return os.replace(src, dst)

    with pytest.raises(PermissionError, match="durante promoción"):
        prepare_md4_artifacts(
            catalog_source=v2_csv,
            embeddings_source=v2_emb,
            mapping_source=v2_map,
            eval_csv_source=v2_ev_csv,
            eval_dict_source=v2_ev_json,
            output_dir=out_dir,
            artifact_version="v2-fallida",
            invariants=None,
            expected_dim=2,
            _replace_fn=failing_replace,
        )

    assert len(promoted_to_dest) == 1
    assert [p.name for p in out_dir.iterdir() if p.is_dir()] == []
    assert {p.name for p in out_dir.iterdir() if p.is_file()} == set(v1_hashes.keys())
    for fname, expected_hash in v1_hashes.items():
        assert sha256_file(out_dir / fname) == expected_hash

    restored = audit_md4_artifacts(out_dir, invariants=None, require_manifest=True)
    assert restored.artifact_version == "v1-estable"
    assert restored.sha256[CATALOG_FILENAMES[0]] == v1_hashes[CATALOG_FILENAMES[0]]


def test_promotion_rollback_restores_previous_version_on_backup_error(tmp_path):
    """Regresión AUD-17: si falla durante la fase de respaldo previo, revierte archivos ya respaldados."""
    v1_csv, v1_emb, v1_map, v1_ev_csv, v1_ev_json = _write_prepare_sources(
        tmp_path / "raw_v1",
        tag="v1",
        emb_rows=[[1.0, 0.0], [0.8, 0.6]],
        map_rows=[0, 1],
        metric_value="1.0",
    )
    v2_csv, v2_emb, v2_map, v2_ev_csv, v2_ev_json = _write_prepare_sources(
        tmp_path / "raw_v2",
        tag="v2",
        emb_rows=[[0.6, 0.8], [0.0, 1.0]],
        map_rows=[1, 0],
        metric_value="0.9",
    )

    out_dir = tmp_path / "published_backup_fail" / "md4"
    prepare_md4_artifacts(
        catalog_source=v1_csv,
        embeddings_source=v1_emb,
        mapping_source=v1_map,
        eval_csv_source=v1_ev_csv,
        eval_dict_source=v1_ev_json,
        output_dir=out_dir,
        artifact_version="v1-estable",
        invariants=None,
        expected_dim=2,
    )
    v1_hashes = {p.name: sha256_file(p) for p in out_dir.iterdir() if p.is_file()}

    backup_calls = 0

    def failing_backup_replace(src: Path, dst: Path):
        nonlocal backup_calls
        if dst.parent != out_dir:
            backup_calls += 1
            if backup_calls >= 2:
                raise PermissionError("Archivo bloqueado simulado durante respaldo")
        return os.replace(src, dst)

    with pytest.raises(PermissionError, match="durante respaldo"):
        prepare_md4_artifacts(
            catalog_source=v2_csv,
            embeddings_source=v2_emb,
            mapping_source=v2_map,
            eval_csv_source=v2_ev_csv,
            eval_dict_source=v2_ev_json,
            output_dir=out_dir,
            artifact_version="v2-fallida",
            invariants=None,
            expected_dim=2,
            _replace_fn=failing_backup_replace,
        )

    assert [p.name for p in out_dir.iterdir() if p.is_dir()] == []
    assert {p.name for p in out_dir.iterdir() if p.is_file()} == set(v1_hashes.keys())
    for fname, expected_hash in v1_hashes.items():
        assert sha256_file(out_dir / fname) == expected_hash
    restored = audit_md4_artifacts(out_dir, invariants=None, require_manifest=True)
    assert restored.artifact_version == "v1-estable"


def test_strict_scientific_identity_rejects_incompatible_model_and_unverified_alignment(tmp_path):
    """Regresión MD4-AUD-11: exige modelo exacto y alignment_verified=True con invariantes activas."""
    inv = MD4Invariants(
        article_count=9,
        unique_text_count=7,
        embedding_dim=4,
        model_name="sentence-transformers/all-MiniLM-L6-v2",
    )
    md4_dir = _write_synthetic_md4_bundle(tmp_path / "ok")
    manifest = json.loads((md4_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    manifest["model"] = "modelo-distinto"
    (md4_dir / MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(MD4ArtifactCorruptedError, match="Modelo incompatible"):
        audit_md4_artifacts(md4_dir, invariants=inv, require_manifest=True)

    # Sin columna fila_texto_unico, alignment_verified es False y debe rechazarse con invariantes activas.
    no_tid_articles = [
        {
            "article_id": f"000000000{i + 1}",
            "name": f"Prenda {i}",
            "product_type_name": "Shirt",
            "color": "Black",
            "description": f"Desc {i}",
        }
        for i in range(9)
    ]
    dir_no_tid = _write_synthetic_md4_bundle(tmp_path / "no_tid", articles=no_tid_articles)
    m2 = json.loads((dir_no_tid / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    m2["model"] = inv.model_name
    (dir_no_tid / MANIFEST_FILENAME).write_text(json.dumps(m2), encoding="utf-8")
    with pytest.raises(MD4ArtifactCorruptedError, match="fila_texto_unico"):
        audit_md4_artifacts(dir_no_tid, invariants=inv, require_manifest=True)


def test_evaluation_rejects_duplicate_missing_inconsistent_d_and_count_mismatch(monkeypatch, tmp_path):
    """Regresión MD4-AUD-14: rechaza duplicados, modelos faltantes, D inconsistente y conteos rotos."""
    cases = ["duplicate_model", "missing_model", "inconsistent_d", "count_mismatch"]
    for case in cases:
        case_root = tmp_path / case
        md4_dir = _write_synthetic_md4_bundle(case_root, with_summary_eval=True)
        summary_path = md4_dir / EVAL_SUMMARY_CSV_FILENAME
        counts_path = md4_dir / EVAL_COUNTS_CSV_FILENAME
        if case == "duplicate_model":
            summary_path.write_text(
                summary_path.read_text(encoding="utf-8")
                + "SBERT,completo,5,150,150,0,1.0,1.0,0.86,0.14,0.66,0.34,0.43,0.34,PROPUESTAS\n",
                encoding="utf-8",
            )
        elif case == "missing_model":
            lines = summary_path.read_text(encoding="utf-8").splitlines()
            summary_path.write_text("\n".join(line for line in lines if not line.startswith("TFIDF,")) + "\n", encoding="utf-8")
        elif case == "inconsistent_d":
            text = summary_path.read_text(encoding="utf-8").replace("LSA,completo,5,150,", "LSA,completo,5,140,")
            summary_path.write_text(text, encoding="utf-8")
        elif case == "count_mismatch":
            counts_path.write_text(
                counts_path.read_text(encoding="utf-8").replace("99,150,0", "98,150,0"),
                encoding="utf-8",
            )

        manifest = json.loads((md4_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
        manifest["files"][EVAL_SUMMARY_CSV_FILENAME] = sha256_file(summary_path)
        manifest["files"][EVAL_COUNTS_CSV_FILENAME] = sha256_file(counts_path)
        (md4_dir / MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding="utf-8")

        monkeypatch.setenv("HM_ARTIFACT_ROOT", str(case_root))
        provider.configure_for_test(invariants=None, require_manifest=True)
        try:
            assert provider.status().available is False
            assert "corruptos" in (provider.status().reason or "").lower()
        finally:
            provider.reset()


def test_async_invoke_does_not_block_event_loop(monkeypatch, md4_env):
    """Regresión MD4-AUD-12: una petición ligera progresa mientras otra similitud corre en executor."""
    state = provider._ensure_loaded()
    assert state is not None
    original_find = state.engine.find_similar

    def slow_find(article_id: str, *, top_k: int = 5):
        time.sleep(0.25)
        return original_find(article_id, top_k=top_k)

    monkeypatch.setattr(state.engine, "find_similar", slow_find)

    async def scenario():
        order: list[str] = []

        async def run_slow():
            res = await provider.invoke("similares", {"article_id": "0000000001", "top_k": 5})
            order.append("slow")
            return res

        async def run_fast():
            await asyncio.sleep(0.03)
            ev = await provider.invoke("evaluacion", {})
            order.append("fast")
            return ev

        res_slow, res_fast = await asyncio.gather(run_slow(), run_fast())
        return order, res_slow, res_fast

    order, res_slow, _res_fast = asyncio.run(scenario())
    assert order == ["fast", "slow"]
    assert res_slow.data.origin == "0000000001"


def test_provider_recovers_after_fixing_artifacts_without_changing_env(monkeypatch, tmp_path):
    """P2: tras corregir artefactos ausentes manteniendo HM_ARTIFACT_ROOT, el proveedor se recupera."""
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    provider.configure_for_test(invariants=None, require_manifest=True)
    try:
        assert provider.status().available is False
        _write_synthetic_md4_bundle(tmp_path)
        assert provider.status().available is True
    finally:
        provider.reset()


def test_http_cold_start_and_warm_requests_do_not_block_event_loop(monkeypatch, tmp_path):
    """Regresión AUD-18 / AUD-12: ni la carga en frío vía routes.py ni consultas en caliente bloquean el event loop."""
    import app.modules.md4.provider as provider_mod

    _write_synthetic_md4_bundle(tmp_path)
    monkeypatch.setenv("HM_ARTIFACT_ROOT", str(tmp_path))
    previous_providers = dict(routes.providers)
    routes.providers["md4"] = provider
    routes.providers.pop("md1", None)
    provider.configure_for_test(invariants=None, require_manifest=True)

    original_audit = provider_mod.audit_md4_artifacts
    cold_started = threading.Event()
    release_cold = threading.Event()
    cold_released_before_timeout = False
    warm_started = threading.Event()
    release_warm = threading.Event()
    warm_released_before_timeout = False

    def slow_cold_audit(*args, **kwargs):
        nonlocal cold_released_before_timeout
        cold_started.set()
        cold_released_before_timeout = release_cold.wait(timeout=2.0)
        return original_audit(*args, **kwargs)

    try:
        # 1. Arranque en frío sin precarga: routes.invoke() delega provider.status en run_in_threadpool.
        monkeypatch.setattr(provider_mod, "audit_md4_artifacts", slow_cold_audit)

        async def run_cold_scenario():
            cold_order: list[str] = []
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                t0 = time.perf_counter()

                async def trigger_cold():
                    res = await client.get("/api/v1/md4/articulos")
                    cold_order.append("cold")
                    return res, time.perf_counter() - t0

                async def light_probe():
                    while not cold_started.is_set():
                        if time.perf_counter() - t0 > 2.0:
                            raise TimeoutError("La carga inicial no inició en el threadpool")
                        await asyncio.sleep(0.005)
                    res_openapi = await client.get("/openapi.json")
                    res_missing_mod = await client.get("/api/v1/md1/perfiles")
                    light_elapsed = time.perf_counter() - t0
                    cold_order.append("light")
                    release_cold.set()
                    return res_openapi, res_missing_mod, light_elapsed

                cold_task = asyncio.create_task(trigger_cold())
                probe_task = asyncio.create_task(light_probe())
                (res_cold, cold_elapsed), (res_openapi, res_missing_mod, light_elapsed) = await asyncio.gather(
                    cold_task, probe_task
                )
                return cold_order, res_cold, cold_elapsed, res_openapi, res_missing_mod, light_elapsed

        cold_order, res_cold, cold_elapsed, res_openapi, res_missing_mod, light_elapsed = asyncio.run(
            run_cold_scenario()
        )
        assert cold_released_before_timeout is True
        assert res_cold.status_code == 200
        assert res_openapi.status_code == 200
        assert res_missing_mod.status_code == 503
        assert cold_order == ["light", "cold"]
        assert light_elapsed < cold_elapsed

        # 2. Estado caliente (ya inicializado): /evaluacion progresa mientras /similares corre en executor.
        monkeypatch.setattr(provider_mod, "audit_md4_artifacts", original_audit)
        state = provider._state
        assert state is not None
        original_find = state.engine.find_similar

        def slow_warm_find(article_id: str, *, top_k: int = 5):
            nonlocal warm_released_before_timeout
            warm_started.set()
            warm_released_before_timeout = release_warm.wait(timeout=2.0)
            return original_find(article_id, top_k=top_k)

        monkeypatch.setattr(state.engine, "find_similar", slow_warm_find)

        async def run_warm_scenario():
            order: list[str] = []
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                t0 = time.perf_counter()

                async def run_slow_http():
                    res = await client.post("/api/v1/md4/similares", json={"article_id": "0000000001", "top_k": 5})
                    order.append("slow")
                    return res, time.perf_counter() - t0

                async def run_fast_http():
                    while not warm_started.is_set():
                        if time.perf_counter() - t0 > 2.0:
                            raise TimeoutError("La consulta de similitud no inició en el executor")
                        await asyncio.sleep(0.005)
                    res = await client.get("/api/v1/md4/evaluacion")
                    fast_elapsed = time.perf_counter() - t0
                    order.append("fast")
                    release_warm.set()
                    return res, fast_elapsed

                slow_task = asyncio.create_task(run_slow_http())
                fast_task = asyncio.create_task(run_fast_http())
                (res_slow, slow_elapsed), (res_fast, fast_elapsed) = await asyncio.gather(slow_task, fast_task)
                return order, res_slow, slow_elapsed, res_fast, fast_elapsed

        order, res_slow, slow_elapsed, res_fast, fast_elapsed = asyncio.run(run_warm_scenario())
        assert warm_released_before_timeout is True
        assert res_slow.status_code == 200
        assert res_fast.status_code == 200
        assert order == ["fast", "slow"]
        assert fast_elapsed < slow_elapsed
    finally:
        release_cold.set()
        release_warm.set()
        provider.reset()
        routes.providers.clear()
        routes.providers.update(previous_providers)


def test_parquet_crosscheck_marks_omitted_explicitly_when_pyarrow_unavailable(monkeypatch, tmp_path):
    """Regresión AUD-19: declara explícitamente omisión y columnas esperadas/derivadas sin pyarrow."""
    cat_path = tmp_path / CATALOG_FILENAMES[0]
    with gzip.open(cat_path, mode="wt", encoding="utf-8", newline="") as fh:
        fh.write("article_id,product_code,prod_name,product_type_name,product_group_name,descripcion_normalizada,fila_texto_unico\n")
        fh.write("0108775015,108775,Strap top,Vest top,Garment Upper body,Jersey top,0\n")
    pq_path = tmp_path / "articles_preparado.parquet"
    pq_path.write_bytes(b"PAR1synthetic")

    real_find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, package=None: None if name == "pyarrow" else real_find_spec(name, package),
    )

    result = verify_catalog_against_parquet(cat_path, pq_path)
    assert result["status"] == "omitted_pyarrow_not_installed"
    assert result["executed"] is False
    assert result["rows_checked"] == 0
    assert result["compared_columns"] == []
    assert result["comparable_columns_expected"] == list(PARQUET_DIRECT_COLUMNS)
    assert result["derived_catalog_columns"] == list(CATALOG_DERIVED_COLUMNS)


def test_parquet_crosscheck_requires_all_five_direct_columns_and_detects_mismatch(monkeypatch, tmp_path):
    """Regresión AUD-20: exige las 5 columnas directas obligatorias y rechaza Parquet/catálogo incompleto o divergente."""
    pq_state: dict[str, dict[str, list]] = {"data": {}}

    class _FakeColumn:
        def __init__(self, values: list):
            self._values = values

        def to_pylist(self) -> list:
            return list(self._values)

    class _FakeTable:
        def __init__(self, data: dict[str, list]):
            self._data = data
            self.num_rows = len(next(iter(data.values()), []))

        def __getitem__(self, col: str) -> _FakeColumn:
            return _FakeColumn(self._data[col])

    class _FakeSchema:
        def __init__(self, names: list[str]):
            self.names = names

    fake_pa = types.ModuleType("pyarrow")
    fake_pq = types.ModuleType("pyarrow.parquet")
    fake_pq.read_schema = lambda _path: _FakeSchema(list(pq_state["data"].keys()))  # type: ignore[attr-defined]
    fake_pq.read_table = lambda _path, columns=None: _FakeTable(  # type: ignore[attr-defined]
        {c: pq_state["data"][c] for c in (columns or pq_state["data"].keys())}
    )
    fake_pa.parquet = fake_pq  # type: ignore[attr-defined]

    real_find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, package=None: object() if name == "pyarrow" else real_find_spec(name, package),
    )
    monkeypatch.setitem(sys.modules, "pyarrow", fake_pa)
    monkeypatch.setitem(sys.modules, "pyarrow.parquet", fake_pq)

    cat_full = tmp_path / "catalogo_full.csv.gz"
    with gzip.open(cat_full, mode="wt", encoding="utf-8", newline="") as fh:
        fh.write("article_id,product_code,prod_name,product_type_name,product_group_name,descripcion_normalizada,fila_texto_unico\n")
        fh.write("0108775015,108775,Strap top,Vest top,Garment Upper body,Jersey top,0\n")
        fh.write("0108775044,108775,Strap top B,Vest top,Garment Upper body,Ribbed top,1\n")

    pq_dummy = tmp_path / "articles_preparado.parquet"
    pq_dummy.write_bytes(b"PAR1synthetic")

    # 1. Parquet sin product_code/prod_name/product_group_name debe rechazarse (AUD-20).
    for missing_col in ("product_code", "prod_name", "product_group_name"):
        base_pq = {
            "article_id": ["0108775015", "0108775044"],
            "product_code": [108775, 108775],
            "prod_name": ["Strap top", "Strap top B"],
            "product_type_name": ["Vest top", "Vest top"],
            "product_group_name": ["Garment Upper body", "Garment Upper body"],
        }
        del base_pq[missing_col]
        pq_state["data"] = base_pq
        with pytest.raises(MD4ArtifactCorruptedError, match="Columnas obligatorias ausentes"):
            verify_catalog_against_parquet(cat_full, pq_dummy)

    # 2. Catálogo incompleto frente a Parquet completo debe rechazarse.
    pq_state["data"] = {
        "article_id": ["0108775015", "0108775044"],
        "product_code": [108775, 108775],
        "prod_name": ["Strap top", "Strap top B"],
        "product_type_name": ["Vest top", "Vest top"],
        "product_group_name": ["Garment Upper body", "Garment Upper body"],
    }
    cat_incomplete = tmp_path / "catalogo_incomplete.csv.gz"
    with gzip.open(cat_incomplete, mode="wt", encoding="utf-8", newline="") as fh:
        fh.write("article_id,product_type_name,descripcion_normalizada,fila_texto_unico\n")
        fh.write("0108775015,Vest top,Jersey top,0\n")
        fh.write("0108775044,Vest top,Ribbed top,1\n")
    with pytest.raises(MD4ArtifactCorruptedError, match="Columnas obligatorias ausentes"):
        verify_catalog_against_parquet(cat_incomplete, pq_dummy)

    # 3. Divergencia de valor en prod_name debe rechazarse.
    pq_state["data"]["prod_name"] = ["Strap top", "Otro nombre"]
    with pytest.raises(MD4ArtifactCorruptedError, match="Desalineación en columna 'prod_name'"):
        verify_catalog_against_parquet(cat_full, pq_dummy)

    # 4. Coincidencia exacta en las 5 columnas aprueba con verified_exact_pyarrow.
    pq_state["data"]["prod_name"] = ["Strap top", "Strap top B"]
    ok = verify_catalog_against_parquet(cat_full, pq_dummy)
    assert ok["status"] == "verified_exact_pyarrow"
    assert ok["executed"] is True
    assert ok["compared_columns"] == list(PARQUET_DIRECT_COLUMNS)
    assert ok["rows_checked"] == 2

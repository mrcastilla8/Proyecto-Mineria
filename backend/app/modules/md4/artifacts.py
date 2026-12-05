"""Auditoría estricta, verificación de manifests y publicación segura con rollback de artefactos MD4."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.settings import module_path

from .npy_reader import HAS_NUMPY, load_npy, save_npy_f32, save_npy_i32

CATALOG_FILENAMES = ("catalogo_indice.csv.gz", "catalogo_indice.csv")
EMBEDDINGS_FILENAME = "sbert_unicos.npy"
MAPPING_FILENAME = "articulo_a_texto_unico.npy"
EVAL_SUMMARY_CSV_FILENAME = "md4_aporte_vs_jerarquia.csv"
EVAL_COUNTS_CSV_FILENAME = "md4_aporte_vs_jerarquia_conteos.csv"
EVAL_CSV_FILENAME = "md4_comparacion_topk_modelos.csv"
EVAL_DICT_FILENAME = "md4_diccionario_metricas.json"
EVAL_STATUS_FILENAME = "md4_estado_semana12.json"
MANIFEST_FILENAME = "manifest.json"

DEFAULT_SBERT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_SBERT_DIM = 384
ARTICLE_ID_RE = re.compile(r"^[0-9]{10}$")


@dataclass(slots=True, frozen=True)
class MD4Invariants:
    article_count: int
    unique_text_count: int
    embedding_dim: int
    model_name: str = DEFAULT_SBERT_MODEL


PRODUCTION_INVARIANTS = MD4Invariants(
    article_count=105_542,
    unique_text_count=43_779,
    embedding_dim=384,
    model_name=DEFAULT_SBERT_MODEL,
)


class MD4ArtifactConfigError(RuntimeError):
    """Error de configuración de HM_ARTIFACT_ROOT para MD4."""


class MD4ArtifactMissingError(FileNotFoundError):
    """Faltan artefactos obligatorios de MD4."""


class MD4ArtifactCorruptedError(ValueError):
    """Los artefactos de MD4 están corruptos, incompletos o desalineados."""


@dataclass(slots=True, frozen=True)
class MD4ArtifactPaths:
    root: Path
    catalog: Path
    embeddings: Path
    mapping: Path
    eval_csv: Path
    eval_dict: Path
    eval_summary_csv: Path | None
    eval_counts_csv: Path | None
    eval_status_json: Path | None
    manifest: Path | None


@dataclass(slots=True, frozen=True)
class MD4AuditResult:
    article_count: int
    unique_text_count: int
    embedding_dim: int
    product_type_count: int
    color_coverage: float
    description_coverage: float
    has_verified_photos: bool
    sha256: dict[str, str]
    artifact_version: str
    alignment_verified: bool


@dataclass(slots=True, frozen=True)
class PrivateSourcesLayout:
    md4_root: Path
    models_dir: Path
    evidences_dir: Path
    articles_parquet: Path | None
    source_manifests: dict[str, Any]
    source_sha256: dict[str, str]


def sha256_file(path: Path) -> str:
    """Calcula el digest SHA-256 en streaming sin cargar archivos grandes en RAM."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_md4_dir() -> Path:
    """Obtiene la ruta de artefactos MD4 a partir de HM_ARTIFACT_ROOT."""
    try:
        path = module_path("md4")
    except ValueError as exc:
        raise MD4ArtifactConfigError(str(exc)) from exc
    if path is None:
        raise MD4ArtifactConfigError("Variable HM_ARTIFACT_ROOT no configurada")
    if not path.exists() or not path.is_dir():
        raise MD4ArtifactMissingError("Directorio de artefactos MD4 no encontrado")
    return path


def locate_md4_files(md4_dir: Path) -> MD4ArtifactPaths:
    """Ubica los artefactos preparados dentro de HM_ARTIFACT_ROOT/md4 sin exponer rutas."""
    catalog_path: Path | None = None
    for candidate in CATALOG_FILENAMES:
        p = md4_dir / candidate
        if p.is_file():
            catalog_path = p
            break

    embeddings = md4_dir / EMBEDDINGS_FILENAME
    mapping = md4_dir / MAPPING_FILENAME
    eval_csv = md4_dir / EVAL_CSV_FILENAME
    eval_dict = md4_dir / EVAL_DICT_FILENAME
    eval_summary = md4_dir / EVAL_SUMMARY_CSV_FILENAME
    eval_counts = md4_dir / EVAL_COUNTS_CSV_FILENAME
    eval_status = md4_dir / EVAL_STATUS_FILENAME
    manifest = md4_dir / MANIFEST_FILENAME

    missing: list[str] = []
    if catalog_path is None:
        missing.append(CATALOG_FILENAMES[0])
    for required in (embeddings, mapping, eval_csv, eval_dict):
        if not required.is_file():
            missing.append(required.name)
    if missing:
        raise MD4ArtifactMissingError(f"Artefactos MD4 faltantes: {', '.join(missing)}")

    assert catalog_path is not None
    return MD4ArtifactPaths(
        root=md4_dir,
        catalog=catalog_path,
        embeddings=embeddings,
        mapping=mapping,
        eval_csv=eval_csv,
        eval_dict=eval_dict,
        eval_summary_csv=eval_summary if eval_summary.is_file() else None,
        eval_counts_csv=eval_counts if eval_counts.is_file() else None,
        eval_status_json=eval_status if eval_status.is_file() else None,
        manifest=manifest if manifest.is_file() else None,
    )


def _open_csv_text(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, mode="rt", encoding="utf-8", newline="")
    return path.open(mode="r", encoding="utf-8", newline="")


def _pick_column(fieldnames: list[str], *candidates: str) -> str | None:
    lowered = {name.strip(): name for name in fieldnames}
    for candidate in candidates:
        if candidate in lowered:
            return lowered[candidate]
    return None


def _validate_embeddings_and_mapping(
    embeddings: Any,
    mapping: Any,
    article_count: int,
    catalog_text_indices: list[int | None],
    invariants: MD4Invariants | None,
    *,
    full_vector_scan: bool,
) -> tuple[int, int, bool]:
    if getattr(mapping, "ndim", 0) != 1:
        raise MD4ArtifactCorruptedError("El mapping articulo_a_texto_unico debe ser un vector 1D")
    if len(mapping) != article_count:
        raise MD4ArtifactCorruptedError(
            f"Desalineación: catálogo={article_count} artículos, mapping={len(mapping)} entradas"
        )

    if getattr(embeddings, "ndim", 0) != 2:
        raise MD4ArtifactCorruptedError("La matriz sbert_unicos debe ser 2D")
    unique_count, dim = int(embeddings.shape[0]), int(embeddings.shape[1])
    if unique_count <= 0 or dim <= 0:
        raise MD4ArtifactCorruptedError("La matriz sbert_unicos no puede estar vacía")

    if invariants is not None:
        if article_count != invariants.article_count:
            raise MD4ArtifactCorruptedError(
                f"Cantidad de artículos incompatible: esperado {invariants.article_count}, obtenido {article_count}"
            )
        if unique_count != invariants.unique_text_count:
            raise MD4ArtifactCorruptedError(
                f"Cantidad de textos únicos incompatible: esperado {invariants.unique_text_count}, obtenido {unique_count}"
            )
        if dim != invariants.embedding_dim:
            raise MD4ArtifactCorruptedError(
                f"Dimensión de embeddings inválida: esperada {invariants.embedding_dim}, obtenida {dim}"
            )

    alignment_verified = False
    has_catalog_tid = all(val is not None for val in catalog_text_indices)

    if HAS_NUMPY:
        import numpy as np  # type: ignore[import-not-found]

        if not np.issubdtype(mapping.dtype, np.integer):
            raise MD4ArtifactCorruptedError("El mapping debe tener tipo entero")
        if int(mapping.min()) < 0 or int(mapping.max()) >= unique_count:
            raise MD4ArtifactCorruptedError("El mapping contiene índices de texto fuera de rango")
        if has_catalog_tid:
            expected_arr = np.asarray(catalog_text_indices, dtype=mapping.dtype)
            if not bool(np.array_equal(mapping, expected_arr)):
                raise MD4ArtifactCorruptedError(
                    "Desalineación fila a fila entre catálogo (fila_texto_unico) y articulo_a_texto_unico.npy"
                )
            alignment_verified = True
        if not np.issubdtype(embeddings.dtype, np.floating):
            raise MD4ArtifactCorruptedError("La matriz de embeddings debe tener tipo flotante")
        if full_vector_scan:
            if not bool(np.isfinite(embeddings).all()):
                raise MD4ArtifactCorruptedError("La matriz de embeddings contiene valores NaN o infinitos")
            norms = np.linalg.norm(embeddings, axis=1)
            if not bool(np.all(norms > 0.0)):
                raise MD4ArtifactCorruptedError("La matriz de embeddings contiene vectores de norma cero")
    else:
        if mapping.kind not in ("i", "u"):
            raise MD4ArtifactCorruptedError("El mapping debe tener tipo entero")
        for row_idx, idx in enumerate(mapping.flat):
            if idx < 0 or idx >= unique_count:
                raise MD4ArtifactCorruptedError("El mapping contiene índices de texto fuera de rango")
            if has_catalog_tid and int(idx) != catalog_text_indices[row_idx]:
                raise MD4ArtifactCorruptedError(
                    "Desalineación fila a fila entre catálogo (fila_texto_unico) y articulo_a_texto_unico.npy"
                )
        alignment_verified = has_catalog_tid
        if embeddings.kind != "f":
            raise MD4ArtifactCorruptedError("La matriz de embeddings debe tener tipo flotante")
        if full_vector_scan:
            flat = embeddings.flat
            for row_idx in range(unique_count):
                start = row_idx * dim
                norm_sq = 0.0
                for val in flat[start : start + dim]:
                    if not math.isfinite(val):
                        raise MD4ArtifactCorruptedError(
                            "La matriz de embeddings contiene valores NaN o infinitos"
                        )
                    norm_sq += val * val
                if norm_sq <= 0.0:
                    raise MD4ArtifactCorruptedError("La matriz de embeddings contiene vectores de norma cero")

    return unique_count, dim, alignment_verified


def audit_md4_artifacts(
    md4_dir: Path,
    *,
    invariants: MD4Invariants | None = PRODUCTION_INVARIANTS,
    expected_dim: int | None = None,
    require_manifest: bool = True,
    full_vector_scan: bool = True,
) -> MD4AuditResult:
    """Audita integridad SHA-256, manifest obligatorio, invariantes y alineación catálogo/mapping/embeddings."""
    effective_invariants = invariants
    if expected_dim is not None and effective_invariants is not None and expected_dim != effective_invariants.embedding_dim:
        effective_invariants = MD4Invariants(
            article_count=effective_invariants.article_count,
            unique_text_count=effective_invariants.unique_text_count,
            embedding_dim=expected_dim,
            model_name=effective_invariants.model_name,
        )

    paths = locate_md4_files(md4_dir)
    tracked_paths = [paths.catalog, paths.embeddings, paths.mapping, paths.eval_csv, paths.eval_dict]
    for opt_path in (paths.eval_summary_csv, paths.eval_counts_csv, paths.eval_status_json):
        if opt_path is not None:
            tracked_paths.append(opt_path)

    hashes = {p.name: sha256_file(p) for p in tracked_paths}

    artifact_version = "unverified"
    if require_manifest and paths.manifest is None:
        raise MD4ArtifactMissingError(f"Manifest obligatorio ausente: {MANIFEST_FILENAME}")

    manifest_data: dict[str, Any] | None = None
    if paths.manifest is not None:
        try:
            loaded = json.loads(paths.manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise MD4ArtifactCorruptedError("El archivo manifest.json de MD4 es inválido") from exc
        if not isinstance(loaded, dict):
            raise MD4ArtifactCorruptedError("Estructura de manifest.json inválida")
        manifest_data = loaded

        raw_ver = manifest_data.get("artifact_version")
        if not isinstance(raw_ver, str) or not raw_ver.strip():
            raise MD4ArtifactCorruptedError("manifest.json sin artifact_version válido")
        artifact_version = raw_ver.strip()

        raw_model = manifest_data.get("model")
        if effective_invariants is not None:
            if not isinstance(raw_model, str) or raw_model.strip() != effective_invariants.model_name:
                raise MD4ArtifactCorruptedError(
                    f"Modelo incompatible en manifest.json: esperado {effective_invariants.model_name}"
                )
        elif raw_model is not None and (not isinstance(raw_model, str) or not raw_model.strip()):
            raise MD4ArtifactCorruptedError("Campo model inválido en manifest.json")

        manifest_files = manifest_data.get("files")
        if not isinstance(manifest_files, dict) or not manifest_files:
            raise MD4ArtifactCorruptedError("manifest.json sin diccionario 'files' de hashes")

        for fname, actual_hash in hashes.items():
            expected_hash = manifest_files.get(fname)
            if not isinstance(expected_hash, str) or not re.match(r"^[a-f0-9]{64}$", expected_hash):
                raise MD4ArtifactCorruptedError(f"Hash ausente o inválido en manifest.json para {fname}")
            if expected_hash != actual_hash:
                raise MD4ArtifactCorruptedError(f"SHA-256 incompatible en artefacto {fname}")

    seen_ids: set[str] = set()
    product_types: set[str] = set()
    catalog_text_indices: list[int | None] = []
    color_present = 0
    description_present = 0
    article_count = 0

    try:
        with _open_csv_text(paths.catalog) as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames:
                raise MD4ArtifactCorruptedError("Catálogo MD4 sin encabezados")
            col_id = _pick_column(reader.fieldnames, "article_id")
            col_name = _pick_column(reader.fieldnames, "name", "prod_name")
            col_type = _pick_column(reader.fieldnames, "product_type_name")
            col_color = _pick_column(reader.fieldnames, "color", "colour_group_name")
            col_desc = _pick_column(
                reader.fieldnames,
                "description",
                "descripcion_normalizada",
                "detail_desc",
            )
            col_tid = _pick_column(reader.fieldnames, "fila_texto_unico", "id_texto_unico")
            if not col_id or not col_name or not col_type:
                raise MD4ArtifactCorruptedError(
                    "Catálogo MD4 sin columnas obligatorias (article_id, name/prod_name, product_type_name)"
                )
            for row in reader:
                aid = (row.get(col_id) or "").strip()
                if not ARTICLE_ID_RE.match(aid):
                    raise MD4ArtifactCorruptedError(
                        "article_id inválido o sin 10 dígitos con ceros iniciales"
                    )
                if aid in seen_ids:
                    raise MD4ArtifactCorruptedError("Catálogo MD4 contiene article_id duplicados")
                seen_ids.add(aid)

                name = (row.get(col_name) or "").strip()
                ptype = (row.get(col_type) or "").strip()
                if not name or not ptype:
                    raise MD4ArtifactCorruptedError("Artículo con nombre o tipo de producto vacío")
                product_types.add(ptype)

                if col_tid:
                    raw_tid = (row.get(col_tid) or "").strip()
                    if not raw_tid:
                        raise MD4ArtifactCorruptedError("Artículo sin fila_texto_unico")
                    try:
                        catalog_text_indices.append(int(raw_tid))
                    except ValueError as exc:
                        raise MD4ArtifactCorruptedError("fila_texto_unico no entero en catálogo") from exc
                else:
                    catalog_text_indices.append(None)

                if col_color and (row.get(col_color) or "").strip():
                    color_present += 1
                if col_desc and (row.get(col_desc) or "").strip():
                    description_present += 1
                article_count += 1
    except (OSError, UnicodeDecodeError, gzip.BadGzipFile, csv.Error) as exc:
        raise MD4ArtifactCorruptedError("No se pudo leer el catálogo MD4") from exc

    if article_count == 0:
        raise MD4ArtifactCorruptedError("El catálogo MD4 está vacío")

    try:
        mapping = load_npy(paths.mapping)
        embeddings = load_npy(paths.embeddings)
    except (OSError, ValueError) as exc:
        raise MD4ArtifactCorruptedError(f"Error al cargar arreglos .npy: {exc}") from exc

    unique_count, dim, alignment_verified = _validate_embeddings_and_mapping(
        embeddings,
        mapping,
        article_count,
        catalog_text_indices,
        effective_invariants,
        full_vector_scan=full_vector_scan,
    )

    if effective_invariants is not None and not alignment_verified:
        raise MD4ArtifactCorruptedError(
            "El catálogo oficial debe incluir fila_texto_unico verificada fila a fila contra el mapping"
        )

    if effective_invariants is None and expected_dim is not None and dim != expected_dim:
        raise MD4ArtifactCorruptedError(
            f"Dimensión de embeddings inválida: esperada {expected_dim}, obtenida {dim}"
        )

    if manifest_data is not None:
        if "article_count" in manifest_data and manifest_data["article_count"] != article_count:
            raise MD4ArtifactCorruptedError("Conteo de artículos incompatible con manifest.json")
        if "unique_text_count" in manifest_data and manifest_data["unique_text_count"] != unique_count:
            raise MD4ArtifactCorruptedError("Conteo de textos únicos incompatible con manifest.json")
        if "embedding_dim" in manifest_data and manifest_data["embedding_dim"] != dim:
            raise MD4ArtifactCorruptedError("Dimensión de embeddings incompatible con manifest.json")

    try:
        with paths.eval_csv.open("r", encoding="utf-8", newline="") as fh:
            eval_rows = list(csv.DictReader(fh))
        if not eval_rows:
            raise MD4ArtifactCorruptedError("El archivo de comparación top-k está vacío")
        eval_dict = json.loads(paths.eval_dict.read_text(encoding="utf-8"))
        if not isinstance(eval_dict, dict) or not eval_dict:
            raise MD4ArtifactCorruptedError("El diccionario de métricas MD4 está vacío o inválido")
    except (OSError, json.JSONDecodeError, csv.Error) as exc:
        raise MD4ArtifactCorruptedError("Evidencias de evaluación MD4 inválidas o corruptas") from exc

    return MD4AuditResult(
        article_count=article_count,
        unique_text_count=unique_count,
        embedding_dim=dim,
        product_type_count=len(product_types),
        color_coverage=round(color_present / article_count, 6),
        description_coverage=round(description_present / article_count, 6),
        has_verified_photos=False,
        sha256=hashes,
        artifact_version=artifact_version,
        alignment_verified=alignment_verified,
    )


def safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    """Extrae un ZIP verificando que ninguna entrada escriba fuera de dest_dir (anti zip-slip)."""
    resolved_dest = dest_dir.resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            target = (resolved_dest / member.filename).resolve()
            if target != resolved_dest and resolved_dest not in target.parents:
                raise MD4ArtifactCorruptedError(
                    f"Entrada ZIP insegura detectada fuera del directorio destino: {member.filename}"
                )
        zf.extractall(resolved_dest)


def _verify_export_manifest(base_dir: Path, manifest_path: Path, label: str) -> tuple[dict[str, Any], dict[str, str]]:
    if not manifest_path.is_file():
        raise MD4ArtifactMissingError(f"Falta manifest original de {label}: {manifest_path.name}")
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MD4ArtifactCorruptedError(f"Manifest original inválido en {label}") from exc

    entries = payload.get("archivos")
    if not isinstance(entries, list) or not entries:
        raise MD4ArtifactCorruptedError(f"Manifest original de {label} sin lista 'archivos'")

    verified_hashes: dict[str, str] = {}
    for entry in entries:
        rel = entry.get("ruta")
        expected_sha = entry.get("sha256")
        expected_size = entry.get("tamano_bytes")
        if not isinstance(rel, str) or not isinstance(expected_sha, str):
            raise MD4ArtifactCorruptedError(f"Entrada mal formada en manifest original de {label}")
        target = (base_dir / rel).resolve()
        if base_dir.resolve() not in target.parents and target != base_dir.resolve():
            raise MD4ArtifactCorruptedError(f"Ruta fuera de alcance en manifest original de {label}")
        if not target.is_file():
            raise MD4ArtifactMissingError(f"Archivo declarado en manifest de {label} no encontrado: {rel}")
        if isinstance(expected_size, int) and target.stat().st_size != expected_size:
            raise MD4ArtifactCorruptedError(f"Tamaño incompatible para {rel} en {label}")
        actual_sha = sha256_file(target)
        if actual_sha != expected_sha:
            raise MD4ArtifactCorruptedError(f"SHA-256 original incompatible para {rel} en {label}")
        verified_hashes[f"{label}/{rel}"] = actual_sha

    return payload, verified_hashes


def discover_private_sources(md4_root: Path) -> PrivateSourcesLayout:
    """Descubre y verifica los artefactos originales dentro de Proyecto-Mineria-artefactos/md4."""
    modelos_container = md4_root / "modelos" / "MD4"
    if not modelos_container.is_dir():
        raise MD4ArtifactMissingError("Subcarpeta privada modelos/MD4 no encontrada")

    models_base = modelos_container / "HM_MD4_Modelos_PRIVADO" / "md4"
    models_zip = modelos_container / "HM_MD4_Modelos_PRIVADO.zip"
    if not models_base.is_dir() and models_zip.is_file():
        safe_extract_zip(models_zip, modelos_container / "HM_MD4_Modelos_PRIVADO")

    evidences_base = modelos_container / "HM_MD4_Evidencias" / "md4"
    evidences_zip = modelos_container / "HM_MD4_Evidencias.zip"
    if not evidences_base.is_dir() and evidences_zip.is_file():
        safe_extract_zip(evidences_zip, modelos_container / "HM_MD4_Evidencias")

    if not models_base.is_dir():
        raise MD4ArtifactMissingError("No se encontró la carpeta extraída HM_MD4_Modelos_PRIVADO/md4")
    if not evidences_base.is_dir():
        raise MD4ArtifactMissingError("No se encontró la carpeta extraída HM_MD4_Evidencias/md4")

    mod_manifest, mod_hashes = _verify_export_manifest(
        models_base, models_base / "manifest_exportacion.json", "modelos_privado"
    )
    ev_manifest, ev_hashes = _verify_export_manifest(
        evidences_base, evidences_base / "manifest_exportacion.json", "evidencias"
    )

    all_source_hashes = {**mod_hashes, **ev_hashes}
    source_manifests: dict[str, Any] = {
        "modelos_generado_utc": mod_manifest.get("generado_utc"),
        "evidencias_generado_utc": ev_manifest.get("generado_utc"),
    }

    parquet_path = md4_root / "dataset" / "articles_preparado.parquet"
    if parquet_path.is_file():
        parquet_sha = sha256_file(parquet_path)
        all_source_hashes["dataset/articles_preparado.parquet"] = parquet_sha
        entrada_path = evidences_base / "entrada_y_entorno.json"
        if entrada_path.is_file():
            entrada_data = json.loads(entrada_path.read_text(encoding="utf-8"))
            expected_articles_sha = (entrada_data.get("sha256") or {}).get("articles")
            if expected_articles_sha and expected_articles_sha != parquet_sha:
                raise MD4ArtifactCorruptedError(
                    "SHA-256 de articles_preparado.parquet no coincide con entrada_y_entorno.json"
                )
            source_manifests["articles_parquet_sha256_verificado"] = parquet_sha

    return PrivateSourcesLayout(
        md4_root=md4_root,
        models_dir=models_base / "modelos",
        evidences_dir=evidences_base,
        articles_parquet=parquet_path if parquet_path.is_file() else None,
        source_manifests=source_manifests,
        source_sha256=all_source_hashes,
    )


def _normalize_article_id(raw_value: Any) -> str:
    text = str(raw_value).strip()
    if text.isdigit() and len(text) <= 10:
        text = text.zfill(10)
    if not ARTICLE_ID_RE.match(text):
        raise MD4ArtifactCorruptedError("article_id de entrada no puede normalizarse a 10 dígitos")
    return text


def _iter_source_catalog(source_path: Path):
    suffixes = "".join(source_path.suffixes).lower()
    if suffixes.endswith(".parquet"):
        if importlib.util.find_spec("pyarrow") is None:
            raise MD4ArtifactConfigError(
                "Leer Parquet requiere pyarrow; use catalogo_indice.csv.gz o instale pyarrow offline"
            )
        import pyarrow.parquet as pq  # type: ignore[import-not-found]

        table = pq.read_table(source_path)
        cols = table.column_names
        for batch in table.to_batches(max_chunksize=10_000):
            data = batch.to_pydict()
            n = len(next(iter(data.values()))) if data else 0
            for idx in range(n):
                yield {col: data[col][idx] for col in cols}
        return

    with _open_csv_text(source_path) as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            yield row


PARQUET_DIRECT_COLUMNS = (
    "article_id",
    "product_code",
    "prod_name",
    "product_type_name",
    "product_group_name",
)
CATALOG_DERIVED_COLUMNS = (
    "descripcion_normalizada",
    "fila_texto_unico",
)

MANAGED_ARTIFACT_FILENAMES = (
    CATALOG_FILENAMES[0],
    CATALOG_FILENAMES[1],
    EMBEDDINGS_FILENAME,
    MAPPING_FILENAME,
    EVAL_CSV_FILENAME,
    EVAL_DICT_FILENAME,
    EVAL_SUMMARY_CSV_FILENAME,
    EVAL_COUNTS_CSV_FILENAME,
    EVAL_STATUS_FILENAME,
    MANIFEST_FILENAME,
)


def verify_catalog_against_parquet(catalog_path: Path, parquet_path: Path) -> dict[str, Any]:
    """Comprueba offline correspondencia entre catálogo preparado y articles_preparado.parquet si pyarrow existe."""
    if importlib.util.find_spec("pyarrow") is None:
        return {
            "status": "omitted_pyarrow_not_installed",
            "executed": False,
            "compared_columns": [],
            "comparable_columns_expected": list(PARQUET_DIRECT_COLUMNS),
            "derived_catalog_columns": list(CATALOG_DERIVED_COLUMNS),
            "rows_checked": 0,
            "reason": (
                "pyarrow no instalado en el entorno; se verificó únicamente SHA-256 de "
                "articles_preparado.parquet contra entrada_y_entorno.json"
            ),
        }

    import pyarrow.parquet as pq  # type: ignore[import-not-found]

    pq_cols = set(pq.read_schema(parquet_path).names)
    with _open_csv_text(catalog_path) as fh:
        reader = csv.DictReader(fh)
        cat_cols = set(reader.fieldnames or [])
        missing_pq = [c for c in PARQUET_DIRECT_COLUMNS if c not in pq_cols]
        missing_cat = [c for c in PARQUET_DIRECT_COLUMNS if c not in cat_cols]
        if missing_pq or missing_cat:
            raise MD4ArtifactCorruptedError(
                "Columnas obligatorias ausentes para verificación exacta contra Parquet "
                f"(faltan en Parquet: {missing_pq}; faltan en catálogo: {missing_cat})"
            )
        comparable = list(PARQUET_DIRECT_COLUMNS)
        cat_rows = list(reader)

    table = pq.read_table(parquet_path, columns=comparable)
    if len(cat_rows) != table.num_rows:
        raise MD4ArtifactCorruptedError(
            f"Cantidad de artículos difiere entre catálogo ({len(cat_rows)}) y Parquet ({table.num_rows})"
        )

    for col in comparable:
        pq_vals = table[col].to_pylist()
        if col == "article_id":
            pq_norm = [_normalize_article_id(v) for v in pq_vals]
            cat_norm = [_normalize_article_id(row.get(col, "")) for row in cat_rows]
        else:
            pq_norm = [str(v or "").strip() for v in pq_vals]
            cat_norm = [str(row.get(col) or "").strip() for row in cat_rows]
        if cat_norm != pq_norm:
            raise MD4ArtifactCorruptedError(
                f"Desalineación en columna '{col}' entre catalogo_indice y articles_preparado.parquet"
            )

    return {
        "status": "verified_exact_pyarrow",
        "executed": True,
        "compared_columns": comparable,
        "comparable_columns_expected": list(PARQUET_DIRECT_COLUMNS),
        "derived_catalog_columns": list(CATALOG_DERIVED_COLUMNS),
        "rows_checked": len(cat_rows),
        "reason": None,
    }


def _promote_staging_dir(
    staging_dir: Path,
    output_dir: Path,
    *,
    _replace_fn: Callable[[Path, Path], Any] = os.replace,
) -> None:
    """Publica artefactos preparados con respaldo previo y rollback ante fallos en Windows/POSIX.

    Límites explícitos de atomicidad:
    - NTFS/Windows no provee transacciones multiarchivo nativas para renombrar varios archivos a la vez.
    - Para evitar mezclar generaciones ante PermissionError, archivos abiertos o fallos de E/S,
      se mueven primero los archivos previos a `.prepare_backup_<pid>`, se promueven los nuevos
      dejando `manifest.json` al final y ante cualquier excepción se revierte al respaldo previo.
    - Si ocurriera una pérdida abrupta de energía durante el rollback, reejecutar `prepare-private`.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    backup_dir = output_dir / f".prepare_backup_{os.getpid()}"
    if backup_dir.exists():
        shutil.rmtree(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)

    backed_up: list[Path] = []
    promoted: list[Path] = []
    try:
        for fname in MANAGED_ARTIFACT_FILENAMES:
            existing = output_dir / fname
            if existing.is_file():
                _replace_fn(existing, backup_dir / fname)
                backed_up.append(existing)

        files_to_promote = sorted(
            [p for p in staging_dir.iterdir() if p.is_file()],
            key=lambda p: (p.name == MANIFEST_FILENAME, p.name),
        )
        for item in files_to_promote:
            target = output_dir / item.name
            _replace_fn(item, target)
            promoted.append(target)
    except Exception:
        for new_file in promoted:
            if new_file.exists():
                new_file.unlink(missing_ok=True)
        for prev_file in reversed(backed_up):
            backup_copy = backup_dir / prev_file.name
            if backup_copy.is_file():
                os.replace(backup_copy, prev_file)
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise

    shutil.rmtree(backup_dir, ignore_errors=True)


def prepare_from_private_layout(
    md4_root: Path,
    *,
    invariants: MD4Invariants | None = PRODUCTION_INVARIANTS,
    _replace_fn: Callable[[Path, Path], Any] = os.replace,
) -> MD4AuditResult:
    """Prepara de forma segura los artefactos MD4 en <HM_ARTIFACT_ROOT>/md4 sin tocar originales."""
    layout = discover_private_sources(md4_root)
    config_path = layout.models_dir / "configuracion.json"
    config_data: dict[str, Any] = {}
    if config_path.is_file():
        config_data = json.loads(config_path.read_text(encoding="utf-8"))

    if invariants is not None and config_data:
        if config_data.get("modelo_SentenceBERT") != invariants.model_name:
            raise MD4ArtifactCorruptedError("configuracion.json incompatible en modelo_SentenceBERT")
        if config_data.get("N_articulos") != invariants.article_count:
            raise MD4ArtifactCorruptedError("configuracion.json incompatible en N_articulos")
        if config_data.get("N_textos_unicos") != invariants.unique_text_count:
            raise MD4ArtifactCorruptedError("configuracion.json incompatible en N_textos_unicos")
        if config_data.get("dimension_SentenceBERT") != invariants.embedding_dim:
            raise MD4ArtifactCorruptedError("configuracion.json incompatible en dimension_SentenceBERT")

    staging_dir = md4_root / f".prepare_tmp_{os.getpid()}"
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    try:
        src_catalog = layout.models_dir / CATALOG_FILENAMES[0]
        src_emb = layout.models_dir / EMBEDDINGS_FILENAME
        src_map = layout.models_dir / MAPPING_FILENAME
        src_eval_csv = layout.evidences_dir / EVAL_CSV_FILENAME
        src_eval_dict = layout.evidences_dir / EVAL_DICT_FILENAME
        src_summary = layout.evidences_dir / EVAL_SUMMARY_CSV_FILENAME
        src_counts = layout.evidences_dir / EVAL_COUNTS_CSV_FILENAME
        src_status = layout.evidences_dir / EVAL_STATUS_FILENAME

        for req in (src_catalog, src_emb, src_map, src_eval_csv, src_eval_dict, src_summary, src_counts, src_status):
            if not req.is_file():
                raise MD4ArtifactMissingError(f"Archivo fuente requerido ausente: {req.name}")
            shutil.copy2(req, staging_dir / req.name)

        parquet_crosscheck: dict[str, Any] = {
            "status": "no_parquet_present",
            "executed": False,
            "compared_columns": [],
            "comparable_columns_expected": list(PARQUET_DIRECT_COLUMNS),
            "derived_catalog_columns": list(CATALOG_DERIVED_COLUMNS),
            "rows_checked": 0,
            "reason": "articles_preparado.parquet no presente en dataset/",
        }
        if layout.articles_parquet is not None:
            parquet_crosscheck = verify_catalog_against_parquet(
                staging_dir / CATALOG_FILENAMES[0], layout.articles_parquet
            )

        pre_audit = audit_md4_artifacts(
            staging_dir,
            invariants=invariants,
            require_manifest=False,
            full_vector_scan=True,
        )
        version = str(
            layout.source_manifests.get("modelos_generado_utc") or "md4-semana12-v1"
        )[:32]
        source_manifests = {**layout.source_manifests, "parquet_crosscheck": parquet_crosscheck["status"]}
        manifest_payload = {
            "module": "md4",
            "model": invariants.model_name if invariants else DEFAULT_SBERT_MODEL,
            "artifact_version": version,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "article_count": pre_audit.article_count,
            "unique_text_count": pre_audit.unique_text_count,
            "embedding_dim": pre_audit.embedding_dim,
            "product_type_count": pre_audit.product_type_count,
            "color_coverage": pre_audit.color_coverage,
            "description_coverage": pre_audit.description_coverage,
            "alignment_verified": pre_audit.alignment_verified,
            "has_verified_photos": False,
            "source_manifests": source_manifests,
            "parquet_crosscheck": parquet_crosscheck,
            "source_sha256": layout.source_sha256,
            "files": pre_audit.sha256,
        }
        (staging_dir / MANIFEST_FILENAME).write_text(
            json.dumps(manifest_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        final_audit = audit_md4_artifacts(
            staging_dir,
            invariants=invariants,
            require_manifest=True,
            full_vector_scan=True,
        )
        _promote_staging_dir(staging_dir, md4_root, _replace_fn=_replace_fn)
        return final_audit
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)


def prepare_md4_artifacts(
    *,
    catalog_source: Path,
    embeddings_source: Path,
    mapping_source: Path,
    eval_csv_source: Path,
    eval_dict_source: Path,
    output_dir: Path,
    artifact_version: str = "1.0.0",
    invariants: MD4Invariants | None = PRODUCTION_INVARIANTS,
    expected_dim: int | None = None,
    _replace_fn: Callable[[Path, Path], Any] = os.replace,
) -> MD4AuditResult:
    """Prepara artefactos MD4 en output_dir con respaldo previo y rollback ante fallos."""
    output_dir.mkdir(parents=True, exist_ok=True)
    staging_dir = output_dir / f".prepare_tmp_{os.getpid()}"
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    try:
        out_catalog = staging_dir / CATALOG_FILENAMES[0]
        with gzip.open(out_catalog, mode="wt", encoding="utf-8", newline="") as out_fh:
            fieldnames = ["article_id", "name", "product_type_name", "color", "description", "fila_texto_unico"]
            writer = csv.DictWriter(out_fh, fieldnames=fieldnames)
            writer.writeheader()
            for row in _iter_source_catalog(catalog_source):
                aid = _normalize_article_id(row.get("article_id", ""))
                name = str(row.get("name") or row.get("prod_name") or "").strip()
                ptype = str(row.get("product_type_name") or "").strip()
                color = str(row.get("color") or row.get("colour_group_name") or "").strip()
                desc = str(
                    row.get("description")
                    or row.get("descripcion_normalizada")
                    or row.get("detail_desc")
                    or ""
                ).strip()
                tid = str(row.get("fila_texto_unico") or row.get("id_texto_unico") or "").strip()
                writer.writerow(
                    {
                        "article_id": aid,
                        "name": name,
                        "product_type_name": ptype,
                        "color": color,
                        "description": desc,
                        "fila_texto_unico": tid,
                    }
                )

        if not any(row_has_tid := _check_catalog_has_tid(out_catalog)):
            pass  # Si la fuente no tenía fila_texto_unico, limpiamos columna vacía abajo.
        if not row_has_tid:
            _strip_empty_tid_column(out_catalog)

        emb_dest = staging_dir / EMBEDDINGS_FILENAME
        map_dest = staging_dir / MAPPING_FILENAME
        csv_dest = staging_dir / EVAL_CSV_FILENAME
        dict_dest = staging_dir / EVAL_DICT_FILENAME

        # Validar sin convertir toda la matriz a listas Python cuando no es necesario.
        load_npy(embeddings_source)
        load_npy(mapping_source)
        shutil.copy2(embeddings_source, emb_dest)
        shutil.copy2(mapping_source, map_dest)
        shutil.copy2(eval_csv_source, csv_dest)
        shutil.copy2(eval_dict_source, dict_dest)

        pre_audit = audit_md4_artifacts(
            staging_dir,
            invariants=invariants,
            expected_dim=expected_dim,
            require_manifest=False,
            full_vector_scan=True,
        )
        manifest_payload = {
            "module": "md4",
            "model": invariants.model_name if invariants else DEFAULT_SBERT_MODEL,
            "artifact_version": artifact_version,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "article_count": pre_audit.article_count,
            "unique_text_count": pre_audit.unique_text_count,
            "embedding_dim": pre_audit.embedding_dim,
            "product_type_count": pre_audit.product_type_count,
            "color_coverage": pre_audit.color_coverage,
            "description_coverage": pre_audit.description_coverage,
            "alignment_verified": pre_audit.alignment_verified,
            "has_verified_photos": False,
            "source_sha256": {
                catalog_source.name: sha256_file(catalog_source),
                embeddings_source.name: sha256_file(embeddings_source),
                mapping_source.name: sha256_file(mapping_source),
                eval_csv_source.name: sha256_file(eval_csv_source),
                eval_dict_source.name: sha256_file(eval_dict_source),
            },
            "files": pre_audit.sha256,
        }
        (staging_dir / MANIFEST_FILENAME).write_text(
            json.dumps(manifest_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        final_audit = audit_md4_artifacts(
            staging_dir,
            invariants=invariants,
            expected_dim=expected_dim,
            require_manifest=True,
            full_vector_scan=True,
        )
        _promote_staging_dir(staging_dir, output_dir, _replace_fn=_replace_fn)
        return final_audit
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)


def _check_catalog_has_tid(catalog_gz: Path) -> tuple[bool]:
    with gzip.open(catalog_gz, mode="rt", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            return (bool((row.get("fila_texto_unico") or "").strip()),)
    return (False,)


def _strip_empty_tid_column(catalog_gz: Path) -> None:
    tmp_gz = catalog_gz.with_suffix(".tmp.gz")
    with gzip.open(catalog_gz, mode="rt", encoding="utf-8", newline="") as in_fh, gzip.open(
        tmp_gz, mode="wt", encoding="utf-8", newline=""
    ) as out_fh:
        reader = csv.DictReader(in_fh)
        cols = [c for c in (reader.fieldnames or []) if c != "fila_texto_unico"]
        writer = csv.DictWriter(out_fh, fieldnames=cols)
        writer.writeheader()
        for row in reader:
            writer.writerow({k: row[k] for k in cols})
    os.replace(tmp_gz, catalog_gz)


def _build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Herramienta offline de auditoría y preparación MD4")
    sub = parser.add_subparsers(dest="command", required=True)

    audit_p = sub.add_parser("audit", help="Audita artefactos MD4 en un directorio privado")
    audit_p.add_argument("--dir", required=True, type=Path, help="Directorio de artefactos MD4")
    audit_p.add_argument("--expected-dim", type=int, default=DEFAULT_SBERT_DIM)
    audit_p.add_argument("--allow-custom-counts", action="store_true")

    prep_priv = sub.add_parser(
        "prepare-private",
        help="Audita y publica con respaldo y rollback los artefactos desde dataset/modelos/evidencias en HM_ARTIFACT_ROOT/md4",
    )
    prep_priv.add_argument("--dir", required=True, type=Path, help="Carpeta <HM_ARTIFACT_ROOT>/md4")

    prep_p = sub.add_parser("prepare", help="Prepara artefactos compactos MD4 desde archivos explícitos")
    prep_p.add_argument("--catalog", required=True, type=Path)
    prep_p.add_argument("--embeddings", required=True, type=Path)
    prep_p.add_argument("--mapping", required=True, type=Path)
    prep_p.add_argument("--eval-csv", required=True, type=Path)
    prep_p.add_argument("--eval-dict", required=True, type=Path)
    prep_p.add_argument("--out", required=True, type=Path)
    prep_p.add_argument("--version", default="1.0.0")
    prep_p.add_argument("--expected-dim", type=int, default=DEFAULT_SBERT_DIM)
    prep_p.add_argument("--allow-custom-counts", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_cli()
    args = parser.parse_args(argv)
    if args.command == "audit":
        inv = None if args.allow_custom_counts else PRODUCTION_INVARIANTS
        result = audit_md4_artifacts(args.dir, invariants=inv, expected_dim=args.expected_dim)
    elif args.command == "prepare-private":
        result = prepare_from_private_layout(args.dir, invariants=PRODUCTION_INVARIANTS)
    else:
        inv = None if args.allow_custom_counts else PRODUCTION_INVARIANTS
        result = prepare_md4_artifacts(
            catalog_source=args.catalog,
            embeddings_source=args.embeddings,
            mapping_source=args.mapping,
            eval_csv_source=args.eval_csv,
            eval_dict_source=args.eval_dict,
            output_dir=args.out,
            artifact_version=args.version,
            invariants=inv,
            expected_dim=args.expected_dim,
        )
    print(
        json.dumps(
            {
                "article_count": result.article_count,
                "unique_text_count": result.unique_text_count,
                "embedding_dim": result.embedding_dim,
                "product_type_count": result.product_type_count,
                "color_coverage": result.color_coverage,
                "description_coverage": result.description_coverage,
                "alignment_verified": result.alignment_verified,
                "has_verified_photos": result.has_verified_photos,
                "artifact_version": result.artifact_version,
                "sha256": result.sha256,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


__all__ = [
    "ARTICLE_ID_RE",
    "CATALOG_DERIVED_COLUMNS",
    "CATALOG_FILENAMES",
    "DEFAULT_SBERT_DIM",
    "DEFAULT_SBERT_MODEL",
    "EMBEDDINGS_FILENAME",
    "EVAL_COUNTS_CSV_FILENAME",
    "EVAL_CSV_FILENAME",
    "EVAL_DICT_FILENAME",
    "EVAL_STATUS_FILENAME",
    "EVAL_SUMMARY_CSV_FILENAME",
    "MANIFEST_FILENAME",
    "MAPPING_FILENAME",
    "MD4ArtifactConfigError",
    "MD4ArtifactCorruptedError",
    "MD4ArtifactMissingError",
    "MD4ArtifactPaths",
    "MD4AuditResult",
    "MD4Invariants",
    "PARQUET_DIRECT_COLUMNS",
    "PRODUCTION_INVARIANTS",
    "PrivateSourcesLayout",
    "audit_md4_artifacts",
    "discover_private_sources",
    "locate_md4_files",
    "main",
    "prepare_from_private_layout",
    "prepare_md4_artifacts",
    "resolve_md4_dir",
    "safe_extract_zip",
    "save_npy_f32",
    "save_npy_i32",
    "sha256_file",
    "verify_catalog_against_parquet",
]


if __name__ == "__main__":
    raise SystemExit(main())

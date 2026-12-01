"""Auditoría, validación de integridad y preparación offline de artefactos MD4."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import importlib.util
import json
import math
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.settings import module_path

from .npy_reader import HAS_NUMPY, load_npy, save_npy_f32, save_npy_i32

CATALOG_FILENAMES = ("catalogo_indice.csv.gz", "catalogo_indice.csv")
EMBEDDINGS_FILENAME = "sbert_unicos.npy"
MAPPING_FILENAME = "articulo_a_texto_unico.npy"
EVAL_CSV_FILENAME = "md4_comparacion_topk_modelos.csv"
EVAL_DICT_FILENAME = "md4_diccionario_metricas.json"
MANIFEST_FILENAME = "manifest.json"

DEFAULT_SBERT_MODEL = "all-MiniLM-L6-v2"
DEFAULT_SBERT_DIM = 384
ARTICLE_ID_RE = re.compile(r"^[0-9]{10}$")


class MD4ArtifactConfigError(RuntimeError):
    """Error de configuración de HM_ARTIFACT_ROOT para MD4."""


class MD4ArtifactMissingError(FileNotFoundError):
    """Faltan artefactos obligatorios de MD4."""


class MD4ArtifactCorruptedError(ValueError):
    """Los artefactos de MD4 están corruptos o desalineados."""


@dataclass(slots=True, frozen=True)
class MD4ArtifactPaths:
    root: Path
    catalog: Path
    embeddings: Path
    mapping: Path
    eval_csv: Path
    eval_dict: Path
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
    """Ubica los artefactos requeridos dentro del directorio MD4 sin exponer rutas en errores."""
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
    expected_dim: int | None,
) -> tuple[int, int]:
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
    if expected_dim is not None and dim != expected_dim:
        raise MD4ArtifactCorruptedError(
            f"Dimensión de embeddings inválida: esperada {expected_dim}, obtenida {dim}"
        )

    if HAS_NUMPY:
        import numpy as np  # type: ignore[import-not-found]

        if not np.issubdtype(mapping.dtype, np.integer):
            raise MD4ArtifactCorruptedError("El mapping debe tener tipo entero")
        if int(mapping.min()) < 0 or int(mapping.max()) >= unique_count:
            raise MD4ArtifactCorruptedError("El mapping contiene índices de texto fuera de rango")
        if not np.issubdtype(embeddings.dtype, np.floating):
            raise MD4ArtifactCorruptedError("La matriz de embeddings debe tener tipo flotante")
        if not bool(np.isfinite(embeddings).all()):
            raise MD4ArtifactCorruptedError("La matriz de embeddings contiene valores NaN o infinitos")
        norms = np.linalg.norm(embeddings, axis=1)
        if not bool(np.all(norms > 0.0)):
            raise MD4ArtifactCorruptedError("La matriz de embeddings contiene vectores de norma cero")
    else:
        if mapping.kind not in ("i", "u"):
            raise MD4ArtifactCorruptedError("El mapping debe tener tipo entero")
        for idx in mapping.flat:
            if idx < 0 or idx >= unique_count:
                raise MD4ArtifactCorruptedError("El mapping contiene índices de texto fuera de rango")
        if embeddings.kind != "f":
            raise MD4ArtifactCorruptedError("La matriz de embeddings debe tener tipo flotante")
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

    return unique_count, dim


def audit_md4_artifacts(md4_dir: Path, *, expected_dim: int | None = None) -> MD4AuditResult:
    """Audita integridad SHA-256, formatos, alineación 105542->43779 y finitud de vectores."""
    paths = locate_md4_files(md4_dir)
    hashes = {
        paths.catalog.name: sha256_file(paths.catalog),
        paths.embeddings.name: sha256_file(paths.embeddings),
        paths.mapping.name: sha256_file(paths.mapping),
        paths.eval_csv.name: sha256_file(paths.eval_csv),
        paths.eval_dict.name: sha256_file(paths.eval_dict),
    }

    artifact_version = "1.0.0"
    if paths.manifest is not None:
        try:
            manifest_data = json.loads(paths.manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise MD4ArtifactCorruptedError("El archivo manifest.json de MD4 es inválido") from exc
        if not isinstance(manifest_data, dict):
            raise MD4ArtifactCorruptedError("Estructura de manifest.json inválida")
        if isinstance(manifest_data.get("artifact_version"), str) and manifest_data["artifact_version"].strip():
            artifact_version = manifest_data["artifact_version"].strip()
        manifest_files = manifest_data.get("files")
        if isinstance(manifest_files, dict):
            for fname, actual_hash in hashes.items():
                expected_hash = manifest_files.get(fname)
                if expected_hash is not None and expected_hash != actual_hash:
                    raise MD4ArtifactCorruptedError(
                        f"SHA-256 incompatible en artefacto {fname}"
                    )

    seen_ids: set[str] = set()
    product_types: set[str] = set()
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
            col_desc = _pick_column(reader.fieldnames, "description", "detail_desc")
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

    unique_count, dim = _validate_embeddings_and_mapping(embeddings, mapping, article_count, expected_dim)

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
                "Leer Parquet requiere pyarrow; use CSV exportado o instale pyarrow offline"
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


def prepare_md4_artifacts(
    *,
    catalog_source: Path,
    embeddings_source: Path,
    mapping_source: Path,
    eval_csv_source: Path,
    eval_dict_source: Path,
    output_dir: Path,
    artifact_version: str = "1.0.0",
    expected_dim: int | None = None,
) -> MD4AuditResult:
    """Prepara de forma reproducible los artefactos compactos MD4 y genera manifest.json."""
    output_dir.mkdir(parents=True, exist_ok=True)
    out_catalog = output_dir / CATALOG_FILENAMES[0]

    with gzip.open(out_catalog, mode="wt", encoding="utf-8", newline="") as out_fh:
        writer = csv.DictWriter(
            out_fh,
            fieldnames=["article_id", "name", "product_type_name", "color", "description"],
        )
        writer.writeheader()
        for row in _iter_source_catalog(catalog_source):
            aid = _normalize_article_id(row.get("article_id", ""))
            name = str(row.get("name") or row.get("prod_name") or "").strip()
            ptype = str(row.get("product_type_name") or "").strip()
            color = str(row.get("color") or row.get("colour_group_name") or "").strip()
            desc = str(row.get("description") or row.get("detail_desc") or "").strip()
            writer.writerow(
                {
                    "article_id": aid,
                    "name": name,
                    "product_type_name": ptype,
                    "color": color,
                    "description": desc,
                }
            )

    emb_dest = output_dir / EMBEDDINGS_FILENAME
    map_dest = output_dir / MAPPING_FILENAME
    csv_dest = output_dir / EVAL_CSV_FILENAME
    dict_dest = output_dir / EVAL_DICT_FILENAME

    if embeddings_source.resolve() != emb_dest.resolve():
        emb_arr = load_npy(embeddings_source)
        if HAS_NUMPY:
            shutil.copy2(embeddings_source, emb_dest)
        else:
            save_npy_f32(emb_dest, emb_arr.tolist())

    if mapping_source.resolve() != map_dest.resolve():
        map_arr = load_npy(mapping_source)
        if HAS_NUMPY:
            shutil.copy2(mapping_source, map_dest)
        else:
            save_npy_i32(map_dest, map_arr.tolist())

    if eval_csv_source.resolve() != csv_dest.resolve():
        shutil.copy2(eval_csv_source, csv_dest)
    if eval_dict_source.resolve() != dict_dest.resolve():
        shutil.copy2(eval_dict_source, dict_dest)

    manifest_path = output_dir / MANIFEST_FILENAME
    if manifest_path.exists():
        manifest_path.unlink()

    audit = audit_md4_artifacts(output_dir, expected_dim=expected_dim)
    manifest_payload = {
        "module": "md4",
        "model": DEFAULT_SBERT_MODEL,
        "artifact_version": artifact_version,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "article_count": audit.article_count,
        "unique_text_count": audit.unique_text_count,
        "embedding_dim": audit.embedding_dim,
        "product_type_count": audit.product_type_count,
        "color_coverage": audit.color_coverage,
        "description_coverage": audit.description_coverage,
        "has_verified_photos": False,
        "files": audit.sha256,
    }
    manifest_path.write_text(json.dumps(manifest_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return audit_md4_artifacts(output_dir, expected_dim=expected_dim)


def _build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Herramienta offline de auditoría y preparación MD4")
    sub = parser.add_subparsers(dest="command", required=True)

    audit_p = sub.add_parser("audit", help="Audita artefactos MD4 en un directorio privado")
    audit_p.add_argument("--dir", required=True, type=Path, help="Directorio de artefactos MD4")
    audit_p.add_argument("--expected-dim", type=int, default=DEFAULT_SBERT_DIM)

    prep_p = sub.add_parser("prepare", help="Prepara artefactos compactos MD4 y genera manifest.json")
    prep_p.add_argument("--catalog", required=True, type=Path)
    prep_p.add_argument("--embeddings", required=True, type=Path)
    prep_p.add_argument("--mapping", required=True, type=Path)
    prep_p.add_argument("--eval-csv", required=True, type=Path)
    prep_p.add_argument("--eval-dict", required=True, type=Path)
    prep_p.add_argument("--out", required=True, type=Path)
    prep_p.add_argument("--version", default="1.0.0")
    prep_p.add_argument("--expected-dim", type=int, default=DEFAULT_SBERT_DIM)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_cli()
    args = parser.parse_args(argv)
    if args.command == "audit":
        result = audit_md4_artifacts(args.dir, expected_dim=args.expected_dim)
    else:
        result = prepare_md4_artifacts(
            catalog_source=args.catalog,
            embeddings_source=args.embeddings,
            mapping_source=args.mapping,
            eval_csv_source=args.eval_csv,
            eval_dict_source=args.eval_dict,
            output_dir=args.out,
            artifact_version=args.version,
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
                "has_verified_photos": result.has_verified_photos,
                "artifact_version": result.artifact_version,
                "sha256": result.sha256,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

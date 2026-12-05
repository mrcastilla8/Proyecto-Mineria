"""Proveedor contractual de MD4 para registro automático en FastAPI."""

from __future__ import annotations

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import HTTPException

from app.core import contracts as c

from .artifacts import (
    DEFAULT_SBERT_MODEL,
    MANIFEST_FILENAME,
    PRODUCTION_INVARIANTS,
    MD4ArtifactConfigError,
    MD4ArtifactCorruptedError,
    MD4ArtifactMissingError,
    MD4ArtifactPaths,
    MD4AuditResult,
    MD4Invariants,
    audit_md4_artifacts,
    locate_md4_files,
    resolve_md4_dir,
)
from .catalog import MD4Catalog
from .engine import COSINE_TOLERANCE, CosineSimilarityEngine
from .evaluation import MD4EvaluationData, load_md4_evaluation
from .npy_reader import HAS_NUMPY, load_npy


@dataclass(slots=True)
class _LoadedState:
    root_env: str | None
    md4_dir: Path
    paths: MD4ArtifactPaths
    audit: MD4AuditResult
    catalog: MD4Catalog
    engine: CosineSimilarityEngine
    evaluation: MD4EvaluationData
    artifacts_meta: list[c.Metadata]


class MD4Provider:
    """Implementa el protocolo Provider sin cargar artefactos pesados al importar."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="md4-worker")
        self._state: _LoadedState | None = None
        self._last_error: str | None = None
        self._last_env: str | None = None
        self._last_probe_sig: tuple[bool, int | None] | None = None
        self._invariants: MD4Invariants | None = PRODUCTION_INVARIANTS
        self._require_manifest: bool = True

    def configure_for_test(
        self,
        *,
        invariants: MD4Invariants | None = None,
        require_manifest: bool = True,
    ) -> None:
        """Permite configurar invariantes específicas únicamente para fixtures sintéticas en tests."""
        with self._lock:
            self._invariants = invariants
            self._require_manifest = require_manifest
            self._state = None
            self._last_error = None
            self._last_env = None
            self._last_probe_sig = None

    def reset(self) -> None:
        with self._lock:
            self._state = None
            self._last_error = None
            self._last_env = None
            self._last_probe_sig = None
            self._invariants = PRODUCTION_INVARIANTS
            self._require_manifest = True

    @staticmethod
    def _probe_signature() -> tuple[bool, int | None]:
        try:
            md4_dir = resolve_md4_dir()
        except (MD4ArtifactConfigError, MD4ArtifactMissingError):
            return (False, None)
        manifest_path = md4_dir / MANIFEST_FILENAME
        try:
            mtime = manifest_path.stat().st_mtime_ns if manifest_path.is_file() else None
        except OSError:
            mtime = None
        return (True, mtime)

    def _build_artifacts_metadata(
        self,
        paths: MD4ArtifactPaths,
        audit: MD4AuditResult,
    ) -> list[c.Metadata]:
        limitations = [
            "Catálogo histórico H&M sin fotografías ni URLs verificadas.",
            "Sin evaluación humana PPS/Kappa; similitud puramente textual entre artículos.",
        ]
        entries: list[tuple[str, str, str, int | None]] = [
            (paths.catalog.name, "Catálogo índice MD4", "artículos", audit.article_count),
            (
                paths.embeddings.name,
                f"Embeddings SBERT {DEFAULT_SBERT_MODEL}",
                f"vectores {audit.embedding_dim}D",
                audit.unique_text_count,
            ),
            (paths.mapping.name, "Mapping artículo a texto único", "índices", audit.article_count),
            (paths.eval_csv.name, "Comparación automática top-k", "rankings top-k", None),
            (paths.eval_dict.name, "Diccionario de métricas MD4", "definiciones", None),
        ]
        if paths.eval_summary_csv is not None:
            entries.append(
                (paths.eval_summary_csv.name, "Resumen aporte vs jerarquía", "proporciones @5/@10", None)
            )
        if paths.eval_status_json is not None:
            entries.append(
                (paths.eval_status_json.name, "Estado de evaluación Semana 12", "estado", None)
            )
        return [
            c.Metadata(
                model=model_label,
                artifact_version=audit.artifact_version,
                source=filename,
                sha256=audit.sha256[filename],
                unit=unit,
                period_start=None,
                period_end=None,
                partition="no_aplica",
                sample_size=sample_size,
                limitations=limitations,
                provisional=False,
            )
            for filename, model_label, unit, sample_size in entries
            if filename in audit.sha256
        ]

    def _ensure_loaded(self) -> _LoadedState | None:
        current_env = os.environ.get("HM_ARTIFACT_ROOT")
        with self._lock:
            if self._state is not None and self._state.root_env == current_env:
                return self._state
            current_sig = self._probe_signature()
            if (
                self._last_error is not None
                and self._last_env == current_env
                and self._last_probe_sig == current_sig
            ):
                return None

            self._state = None
            self._last_error = None
            self._last_env = current_env
            self._last_probe_sig = current_sig

            try:
                md4_dir = resolve_md4_dir()
                paths = locate_md4_files(md4_dir)
                # Cuando HAS_NUMPY es False y el manifest SHA-256 ya valida el archivo,
                # CosineSimilarityEngine verifica finitud/normas en una sola pasada al cargar.
                audit = audit_md4_artifacts(
                    md4_dir,
                    invariants=self._invariants,
                    require_manifest=self._require_manifest,
                    full_vector_scan=HAS_NUMPY,
                )
                mapping = load_npy(paths.mapping)
                catalog = MD4Catalog.load(paths.catalog, mapping_array=mapping)
                embeddings = load_npy(paths.embeddings)
                engine = CosineSimilarityEngine(catalog, embeddings, mapping)
                eval_data = load_md4_evaluation(
                    eval_csv_path=paths.eval_csv,
                    eval_dict_path=paths.eval_dict,
                    eval_csv_sha256=audit.sha256[paths.eval_csv.name],
                    artifact_version=audit.artifact_version,
                    eval_summary_csv_path=paths.eval_summary_csv,
                    eval_counts_csv_path=paths.eval_counts_csv,
                    eval_status_json_path=paths.eval_status_json,
                )
                artifacts_meta = self._build_artifacts_metadata(paths, audit)
                self._state = _LoadedState(
                    root_env=current_env,
                    md4_dir=md4_dir,
                    paths=paths,
                    audit=audit,
                    catalog=catalog,
                    engine=engine,
                    evaluation=eval_data,
                    artifacts_meta=artifacts_meta,
                )
                return self._state
            except MD4ArtifactConfigError:
                self._last_error = "Artefactos privados MD4 no configurados (HM_ARTIFACT_ROOT)"
            except MD4ArtifactMissingError as exc:
                self._last_error = str(exc)
            except MD4ArtifactCorruptedError as exc:
                self._last_error = f"Artefactos MD4 inválidos o corruptos: {exc}"
            except Exception:
                self._last_error = "No se pudieron cargar los artefactos MD4"
            return None

    def status(self) -> c.ModuleStatus:
        state = self._ensure_loaded()
        if state is not None:
            return c.ModuleStatus(available=True)
        return c.ModuleStatus(available=False, reason=self._last_error or "Artefactos MD4 no disponibles")

    def artifacts(self) -> list[c.Metadata]:
        state = self._ensure_loaded()
        return list(state.artifacts_meta) if state is not None else []

    def _catalog_metadata(self, state: _LoadedState) -> c.Metadata:
        return c.Metadata(
            model=f"Catálogo MD4 ({DEFAULT_SBERT_MODEL})",
            artifact_version=state.audit.artifact_version,
            source=state.paths.catalog.name,
            sha256=state.audit.sha256[state.paths.catalog.name],
            unit="artículos",
            period_start=None,
            period_end=None,
            partition="no_aplica",
            sample_size=state.audit.article_count,
            limitations=[
                "No incluye fotografías verificadas; se muestran placeholders neutros.",
                "Sin consulta de transacciones ni precios monetarios.",
            ],
            provisional=False,
        )

    def _similarity_metadata(self, state: _LoadedState) -> c.Metadata:
        return c.Metadata(
            model=f"{DEFAULT_SBERT_MODEL} ({state.audit.embedding_dim}D)",
            artifact_version=state.audit.artifact_version,
            source=state.paths.embeddings.name,
            sha256=state.audit.sha256[state.paths.embeddings.name],
            unit="similitud coseno [-1, 1]",
            period_start=None,
            period_end=None,
            partition="no_aplica",
            sample_size=state.audit.unique_text_count,
            limitations=[
                "Similitud puramente textual basada en vectores precomputados; no es personalización por cliente.",
                f"Excluye artículo origen y textos idénticos; orden exacto float32 y desempate lexicográfico (tolerancia de paridad {COSINE_TOLERANCE:.0e}).",
                "El score coseno no representa probabilidad ni porcentaje de preferencia humana.",
            ],
            provisional=False,
        )

    async def invoke(self, operation: str, arguments: dict[str, Any]) -> Any:
        loop = asyncio.get_running_loop()
        state = self._state
        if state is None or state.root_env != os.environ.get("HM_ARTIFACT_ROOT"):
            state = await loop.run_in_executor(self._executor, self._ensure_loaded)
        if state is None:
            raise HTTPException(503, self._last_error or "Módulo MD4 no disponible")

        if operation == "articulos":
            q = str(arguments.get("q") or "")
            ptype = arguments.get("product_type_name")
            offset = int(arguments.get("offset", 0))
            limit = int(arguments.get("limit", 20))
            page = await loop.run_in_executor(
                self._executor,
                lambda: state.catalog.search(
                    q=q,
                    product_type_name=str(ptype) if ptype is not None else None,
                    offset=offset,
                    limit=limit,
                ),
            )
            return c.Scientific[c.ArticlePage](
                data=page,
                metadata=self._catalog_metadata(state),
            )

        if operation == "similares":
            article_id = str(arguments.get("article_id") or "")
            top_k = int(arguments.get("top_k", 5))
            try:
                similarity = await loop.run_in_executor(
                    self._executor,
                    lambda: state.engine.find_similar(article_id, top_k=top_k),
                )
            except KeyError as exc:
                raise HTTPException(404, "Artículo no encontrado en el catálogo MD4") from exc
            return c.Scientific[c.Similarity](
                data=similarity,
                metadata=self._similarity_metadata(state),
            )

        if operation == "evaluacion":
            return c.Scientific[c.Evaluation](
                data=state.evaluation.evaluation,
                metadata=state.evaluation.metadata,
            )

        raise HTTPException(404, "Operación no soportada por MD4")


provider = MD4Provider()

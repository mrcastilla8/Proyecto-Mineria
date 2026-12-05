"""Motor de similitud coseno determinista sobre embeddings SBERT precomputados."""

from __future__ import annotations

import array
import heapq
import math
from typing import Any

from app.core import contracts as c

from .artifacts import MD4ArtifactCorruptedError
from .catalog import MD4Catalog
from .npy_reader import HAS_NUMPY

# Tolerancia numérica documentada únicamente para verificar paridad float32 contra referencias.
COSINE_TOLERANCE = 1e-5


class CosineSimilarityEngine:
    """Recupera hasta top_k vecinos por similitud coseno sin matriz completa U x U."""

    def __init__(
        self,
        catalog: MD4Catalog,
        embeddings: Any,
        article_to_text: Any,
    ) -> None:
        self.catalog = catalog
        self._unique_count = int(embeddings.shape[0])
        self._dim = int(embeddings.shape[1])

        for rec in self.catalog.records:
            if rec.text_idx < 0 or rec.text_idx >= self._unique_count:
                raise MD4ArtifactCorruptedError("Índice de texto en catálogo fuera de rango")

        # Verifica consistencia básica cuando se entrega mapping explícito.
        if hasattr(article_to_text, "shape") and int(article_to_text.shape[0]) != len(catalog.records):
            raise MD4ArtifactCorruptedError("Longitud del mapping incompatible con el catálogo")

        if HAS_NUMPY:
            import numpy as np  # type: ignore[import-not-found]

            mat = np.asarray(embeddings, dtype=np.float32)
            if not bool(np.isfinite(mat).all()):
                raise MD4ArtifactCorruptedError("Embeddings no finitos en motor de similitud")
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            if not bool(np.all(norms > 0.0)):
                raise MD4ArtifactCorruptedError("Vector de norma cero en motor de similitud")
            # Si ya viene normalizado (norma ~1.0), conserva float32 exacto para máxima paridad.
            if bool(np.all(np.abs(norms - 1.0) <= 1e-6)):
                self._unit_np = mat
            else:
                self._unit_np = mat / norms
            self._unit_flat = None
        else:
            # Almacenamiento plano en array('f') (~64 MiB para 43779x384) sin listas de objetos.
            src_flat = embeddings.flat
            unit_flat = array.array("f", src_flat)
            dim = self._dim
            for row_idx in range(self._unique_count):
                start = row_idx * dim
                end = start + dim
                norm_sq = 0.0
                for idx in range(start, end):
                    val = unit_flat[idx]
                    if not math.isfinite(val):
                        raise MD4ArtifactCorruptedError("Embeddings no finitos en motor de similitud")
                    norm_sq += val * val
                if norm_sq <= 0.0:
                    raise MD4ArtifactCorruptedError("Vector de norma cero en motor de similitud")
                norm = math.sqrt(norm_sq)
                if abs(norm - 1.0) > 1e-6:
                    inv = 1.0 / norm
                    for idx in range(start, end):
                        unit_flat[idx] = unit_flat[idx] * inv
            self._unit_np = None
            self._unit_flat = unit_flat

    def _compute_scores(self, origin_text_idx: int) -> list[float]:
        if self._unit_np is not None:
            origin_vec = self._unit_np[origin_text_idx]
            scores = self._unit_np @ origin_vec
            return scores.tolist()

        assert self._unit_flat is not None
        dim = self._dim
        flat = self._unit_flat
        o_start = origin_text_idx * dim
        origin_slice = flat[o_start : o_start + dim]
        scores_py: list[float] = [0.0] * self._unique_count
        for row_idx in range(self._unique_count):
            r_start = row_idx * dim
            dot = 0.0
            for offset in range(dim):
                dot += flat[r_start + offset] * origin_slice[offset]
            scores_py[row_idx] = dot
        return scores_py

    def find_similar(self, article_id: str, *, top_k: int = 5) -> c.Similarity:
        origin_rec = self.catalog.get_record(article_id)
        if origin_rec is None:
            raise KeyError(article_id)

        origin_text_idx = origin_rec.text_idx
        raw_scores = self._compute_scores(origin_text_idx)

        candidate_texts: list[tuple[float, int]] = []
        for text_idx, raw_score in enumerate(raw_scores):
            if text_idx == origin_text_idx:
                continue
            if text_idx not in self.catalog.text_to_articles:
                continue
            score = float(raw_score)
            if not math.isfinite(score):
                raise MD4ArtifactCorruptedError("Similitud coseno no finita calculada")
            clamped = max(-1.0, min(1.0, score))
            candidate_texts.append((clamped, text_idx))

        if not candidate_texts:
            return c.Similarity(origin=article_id, neighbors=[])

        top_texts = heapq.nlargest(top_k, candidate_texts, key=lambda pair: (pair[0], -pair[1]))
        cutoff = top_texts[-1][0]

        # Incluye cualquier empate exacto en la frontera cutoff sin redondear scores.
        expanded: list[tuple[float, str, int]] = []
        for score, text_idx in candidate_texts:
            if score < cutoff:
                continue
            for art_idx in self.catalog.text_to_articles[text_idx]:
                rec = self.catalog.records[art_idx]
                if rec.article_id == article_id:
                    continue
                expanded.append((-score, rec.article_id, art_idx))

        best = heapq.nsmallest(top_k, expanded, key=lambda item: (item[0], item[1]))
        neighbors = [
            c.Neighbor(
                article=self.catalog.records[item[2]].to_contract(),
                cosine=-item[0],
            )
            for item in best
        ]
        return c.Similarity(origin=article_id, neighbors=neighbors)

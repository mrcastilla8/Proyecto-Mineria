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
        self._article_to_text: dict[int, int] = {}
        self._text_to_article: dict[int, int] = {}

        raw_map = article_to_text.tolist() if hasattr(article_to_text, "tolist") else list(article_to_text)
        if len(raw_map) != len(catalog.records):
            raise MD4ArtifactCorruptedError("Longitud del mapping incompatible con el catálogo")

        # catalog.records ya está ordenado lexicográficamente por article_id ascendente;
        # el primer artículo que referencia un text_idx es su representante determinista.
        for article_idx, text_idx_raw in enumerate(raw_map):
            text_idx = int(text_idx_raw)
            self._article_to_text[article_idx] = text_idx
            if text_idx not in self._text_to_article:
                self._text_to_article[text_idx] = article_idx

        self._unique_count = int(embeddings.shape[0])
        self._dim = int(embeddings.shape[1])

        if HAS_NUMPY:
            import numpy as np  # type: ignore[import-not-found]

            mat = np.asarray(embeddings, dtype=np.float32)
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            if not bool(np.all(norms > 0.0)) or not bool(np.isfinite(mat).all()):
                raise MD4ArtifactCorruptedError("Embeddings inválidos en motor de similitud")
            self._unit_np = mat / norms
            self._unit_rows = None
        else:
            unit_rows: list[array.array] = []
            flat = embeddings.flat
            for row_idx in range(self._unique_count):
                start = row_idx * self._dim
                chunk = flat[start : start + self._dim]
                norm_sq = 0.0
                for val in chunk:
                    if not math.isfinite(val):
                        raise MD4ArtifactCorruptedError("Embeddings no finitos en motor de similitud")
                    norm_sq += val * val
                if norm_sq <= 0.0:
                    raise MD4ArtifactCorruptedError("Vector de norma cero en motor de similitud")
                inv_norm = 1.0 / math.sqrt(norm_sq)
                unit_rows.append(array.array("f", (val * inv_norm for val in chunk)))
            self._unit_np = None
            self._unit_rows = unit_rows

    def _compute_scores(self, origin_text_idx: int) -> list[float]:
        if self._unit_np is not None:
            origin_vec = self._unit_np[origin_text_idx]
            scores = self._unit_np @ origin_vec
            return scores.tolist()

        assert self._unit_rows is not None
        origin_row = self._unit_rows[origin_text_idx]
        scores_py: list[float] = []
        for row in self._unit_rows:
            dot = math.fsum(a * b for a, b in zip(origin_row, row, strict=True))
            scores_py.append(dot)
        return scores_py

    def find_similar(self, article_id: str, *, top_k: int = 5) -> c.Similarity:
        origin_idx = self.catalog.get_index(article_id)
        if origin_idx is None:
            raise KeyError(article_id)

        origin_text_idx = self._article_to_text[origin_idx]
        raw_scores = self._compute_scores(origin_text_idx)

        candidates: list[tuple[float, str, float, int]] = []
        for text_idx, raw_score in enumerate(raw_scores):
            # Excluye el texto origen (y por tanto al artículo origen y sus duplicados exactos).
            if text_idx == origin_text_idx:
                continue
            rep_article_idx = self._text_to_article.get(text_idx)
            if rep_article_idx is None:
                continue
            rep_record = self.catalog.records[rep_article_idx]
            if rep_record.article_id == article_id:
                continue
            score = float(raw_score)
            if not math.isfinite(score):
                raise MD4ArtifactCorruptedError("Similitud coseno no finita calculada")
            clamped = max(-1.0, min(1.0, score))
            rounded = round(clamped, 6)
            candidates.append((-rounded, rep_record.article_id, rounded, rep_article_idx))

        best = heapq.nsmallest(top_k, candidates, key=lambda item: (item[0], item[1]))
        neighbors = [
            c.Neighbor(
                article=self.catalog.records[item[3]].to_contract(),
                cosine=item[2],
            )
            for item in best
        ]
        return c.Similarity(origin=article_id, neighbors=neighbors)

"""Repositorio en memoria acotada del catálogo de artículos MD4."""

from __future__ import annotations

import csv
import gzip
from dataclasses import dataclass
from pathlib import Path

from app.core import contracts as c

from .artifacts import ARTICLE_ID_RE, MD4ArtifactCorruptedError, _open_csv_text, _pick_column


@dataclass(slots=True, frozen=True)
class ArticleRecord:
    article_id: str
    name: str
    product_type_name: str
    color: str | None
    description: str
    name_lower: str
    type_lower: str
    search_blob: str

    def to_contract(self) -> c.Article:
        return c.Article(
            article_id=self.article_id,
            name=self.name,
            product_type_name=self.product_type_name,
            color=self.color,
            description=self.description,
        )


class MD4Catalog:
    """Catálogo indexado de artículos MD4 con conservación de ceros iniciales."""

    def __init__(self, records: list[ArticleRecord]) -> None:
        sorted_records = sorted(records, key=lambda rec: rec.article_id)
        self.records: tuple[ArticleRecord, ...] = tuple(sorted_records)
        self.by_id: dict[str, int] = {
            rec.article_id: idx for idx, rec in enumerate(self.records)
        }
        self.product_types: tuple[str, ...] = tuple(
            sorted({rec.product_type_name for rec in self.records}, key=str.lower)
        )

    @classmethod
    def load(cls, path: Path) -> MD4Catalog:
        records: list[ArticleRecord] = []
        seen: set[str] = set()
        try:
            with _open_csv_text(path) as fh:
                reader = csv.DictReader(fh)
                if not reader.fieldnames:
                    raise MD4ArtifactCorruptedError("Catálogo MD4 sin encabezados")
                col_id = _pick_column(reader.fieldnames, "article_id")
                col_name = _pick_column(reader.fieldnames, "name", "prod_name")
                col_type = _pick_column(reader.fieldnames, "product_type_name")
                col_color = _pick_column(reader.fieldnames, "color", "colour_group_name")
                col_desc = _pick_column(reader.fieldnames, "description", "detail_desc")
                if not col_id or not col_name or not col_type:
                    raise MD4ArtifactCorruptedError("Catálogo MD4 sin columnas obligatorias")

                for row in reader:
                    aid = (row.get(col_id) or "").strip()
                    if not ARTICLE_ID_RE.match(aid):
                        raise MD4ArtifactCorruptedError("article_id inválido en catálogo")
                    if aid in seen:
                        raise MD4ArtifactCorruptedError("article_id duplicado en catálogo")
                    seen.add(aid)

                    name = (row.get(col_name) or "").strip()
                    ptype = (row.get(col_type) or "").strip()
                    if not name or not ptype:
                        raise MD4ArtifactCorruptedError("Artículo sin nombre o tipo de producto")
                    raw_color = (row.get(col_color) or "").strip() if col_color else ""
                    color = raw_color or None
                    description = (row.get(col_desc) or "").strip() if col_desc else ""
                    name_lower = name.lower()
                    type_lower = ptype.lower()
                    blob = f"{aid} {name_lower} {type_lower} {description.lower()}"
                    records.append(
                        ArticleRecord(
                            article_id=aid,
                            name=name,
                            product_type_name=ptype,
                            color=color,
                            description=description,
                            name_lower=name_lower,
                            type_lower=type_lower,
                            search_blob=blob,
                        )
                    )
        except (OSError, UnicodeDecodeError, gzip.BadGzipFile, csv.Error) as exc:
            raise MD4ArtifactCorruptedError("No se pudo leer el catálogo MD4") from exc

        if not records:
            raise MD4ArtifactCorruptedError("El catálogo MD4 está vacío")
        return cls(records)

    def get_index(self, article_id: str) -> int | None:
        return self.by_id.get(article_id)

    def get_record(self, article_id: str) -> ArticleRecord | None:
        idx = self.by_id.get(article_id)
        return self.records[idx] if idx is not None else None

    def search(
        self,
        *,
        q: str = "",
        product_type_name: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> c.ArticlePage:
        query_norm = q.strip().lower()
        type_norm = product_type_name.strip().lower() if product_type_name else ""

        if not query_norm:
            if not type_norm:
                total = len(self.records)
                page_items = [
                    rec.to_contract() for rec in self.records[offset : offset + limit]
                ]
                return c.ArticlePage(items=page_items, total=total, offset=offset, limit=limit)

            filtered = [rec for rec in self.records if rec.type_lower == type_norm]
            total = len(filtered)
            page_items = [rec.to_contract() for rec in filtered[offset : offset + limit]]
            return c.ArticlePage(items=page_items, total=total, offset=offset, limit=limit)

        tiered: list[tuple[int, ArticleRecord]] = []
        for rec in self.records:
            if type_norm and rec.type_lower != type_norm:
                continue
            if query_norm not in rec.search_blob:
                continue
            if rec.article_id == query_norm:
                tier = 0
            elif rec.article_id.startswith(query_norm):
                tier = 1
            elif query_norm in rec.name_lower:
                tier = 2
            else:
                tier = 3
            tiered.append((tier, rec))

        tiered.sort(key=lambda pair: (pair[0], pair[1].article_id))
        total = len(tiered)
        page_items = [pair[1].to_contract() for pair in tiered[offset : offset + limit]]
        return c.ArticlePage(items=page_items, total=total, offset=offset, limit=limit)

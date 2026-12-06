"use client";

import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { cosineBarPercent, formatCosine, type Article } from "../md4-helpers";
import { ArticlePhoto } from "./article-photo";

type ArticleCardProps = {
  article: Article;
  roleLabel: string;
  rank?: number;
  cosine?: number;
  reasons?: string[];
  selected?: boolean;
  onSelect?: (article: Article) => void;
  selectLabel?: string;
  photoSize?: "md" | "lg";
};

export function ArticleCard({
  article,
  roleLabel,
  rank,
  cosine,
  reasons,
  selected = false,
  onSelect,
  selectLabel = "Seleccionar",
  photoSize = "md",
}: ArticleCardProps) {
  const monogram = article.product_type_name.slice(0, 2).toUpperCase() || "HM";

  return (
    <article
      className={`rounded-md border p-4 transition-colors ${
        selected
          ? "border-accent bg-elevated"
          : "border-border bg-surface"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0">
          <ArticlePhoto
            articleId={article.article_id}
            name={article.name}
            productTypeName={article.product_type_name}
            size={photoSize}
          />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
              <span className="uppercase tracking-wider text-accent">{roleLabel}</span>
              {rank !== undefined && <span aria-label={`Posición ${rank}`}>#{rank}</span>}
              <span className="font-mono tabular-nums" title="Identificador de artículo de 10 dígitos">
                ID {article.article_id}
              </span>
            </div>
            <h3 className="mt-1 text-lg font-normal text-foreground break-words">
              {article.name}
            </h3>
            <p className="mt-0.5 text-sm text-muted">
              {article.product_type_name} · {article.color ?? "Color no registrado"}
            </p>
          </div>
        </div>

        {cosine !== undefined && (
          <Tooltip label="Similitud coseno entre vectores SBERT (384D) en escala [-1, 1]. No es probabilidad ni preferencia humana.">
            <button
              type="button"
              className="rounded border border-border bg-elevated px-3 py-1.5 text-left text-sm text-foreground hover:border-accent"
              aria-label={`Similitud coseno ${formatCosine(cosine)}`}
            >
              <span className="block text-[11px] uppercase tracking-wider text-muted">
                Coseno SBERT
              </span>
              <span className="font-mono text-base tabular-nums text-accent">
                {formatCosine(cosine)}
              </span>
            </button>
          </Tooltip>
        )}
      </div>

      {cosine !== undefined && (
        <div className="mt-3" aria-hidden="true">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-elevated">
            <div
              className="h-full rounded-full bg-accent"
              style={{ width: cosineBarPercent(cosine) }}
            />
          </div>
        </div>
      )}

      <p className="mt-2.5 text-sm text-muted line-clamp-2 break-words">
        {article.description || "Sin descripción textual registrada en el catálogo."}
      </p>

      {reasons && reasons.length > 0 && (
        <details className="mt-2.5 text-xs text-muted">
          <summary className="cursor-pointer select-none hover:text-foreground">
            Criterios de similitud ({reasons.length})
          </summary>
          <ul className="mt-2 flex flex-wrap gap-2 list-none p-0 m-0" aria-label="Criterios de similitud textual">
            {reasons.map(reason => (
              <li
                key={reason}
                className="rounded border border-border bg-elevated px-2.5 py-1 text-xs text-foreground"
              >
                {reason}
              </li>
            ))}
          </ul>
        </details>
      )}

      {onSelect && (
        <div className="mt-4 flex justify-end">
          <Button
            type="button"
            variant={selected ? "default" : "outline"}
            onClick={() => onSelect(article)}
          >
            {selectLabel}
          </Button>
        </div>
      )}
    </article>
  );
}

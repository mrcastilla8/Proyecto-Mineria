"use client";

import { useState } from "react";

type ArticlePhotoProps = {
  articleId: string;
  name: string;
  productTypeName: string;
  size?: "sm" | "md" | "lg";
};

export function ArticlePhoto({
  articleId,
  name,
  productTypeName,
  size = "md",
}: ArticlePhotoProps) {
  const [failedId, setFailedId] = useState<string | null>(null);
  const hasError = failedId === articleId;
  const monogram = productTypeName.slice(0, 2).toUpperCase() || "HM";
  const dims =
    size === "sm"
      ? { w: 40, h: 40, cls: "h-10 w-10" }
      : size === "lg"
        ? { w: 96, h: 112, cls: "h-28 w-24" }
        : { w: 80, h: 96, cls: "h-24 w-20" };

  if (hasError) {
    return (
      <div
        className={`flex ${dims.cls} shrink-0 flex-col items-center justify-center rounded border border-border bg-elevated text-center`}
        aria-label={`Sin fotografía disponible para ${name}`}
      >
        <span className="font-serif text-sm text-accent leading-none">{monogram}</span>
        <span className="mt-1 text-[10px] uppercase tracking-wider text-muted">Sin foto</span>
      </div>
    );
  }

  return (
    <div
      className={`flex ${dims.cls} shrink-0 items-center justify-center overflow-hidden rounded border border-border bg-elevated`}
    >
      <img
        key={articleId}
        src={`/api/md4/images/${encodeURIComponent(articleId)}`}
        alt={`Fotografía de ${name} (${productTypeName})`}
        width={dims.w}
        height={dims.h}
        loading="lazy"
        decoding="async"
        className="h-full w-full object-contain"
        onError={() => setFailedId(articleId)}
      />
    </div>
  );
}

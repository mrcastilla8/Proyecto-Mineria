"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { EvaluationTabs } from "@/components/shared/evaluation";
import { Field, Panel } from "@/components/shared/primitives";
import { Provenance } from "@/components/shared/science";
import { State } from "@/components/shared/state";
import { Button } from "@/components/ui/button";
import { ApiError, api, type ScientificMetadata } from "@/lib/api";
import { number } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import { ArticleCard } from "./components/article-card";
import { EvaluationPanel } from "./components/evaluation-panel";
import {
  SimilarityRequestTracker,
  explainSimilarity,
  extractProductTypes,
  validateSearchTerm,
  type Article,
  type Similarity,
} from "./md4-helpers";

const PAGE_LIMIT = 12;

type SearchFilter = {
  q: string;
  productTypeName: string;
  offset: number;
  nonce: number;
};

type SimilarityState =
  | { status: "idle" }
  | { status: "loading"; articleId: string }
  | { status: "ready"; data: Similarity; metadata: ScientificMetadata }
  | { status: "unavailable"; error: ApiError }
  | { status: "error"; error: ApiError };

export default function Md4SimilarityView() {
  const [queryInput, setQueryInput] = useState("");
  const [typeInput, setTypeInput] = useState("");
  const [inputError, setInputError] = useState<string | undefined>(undefined);
  const [submitted, setSubmitted] = useState<SearchFilter>({
    q: "",
    productTypeName: "",
    offset: 0,
    nonce: 0,
  });

  const [knownTypes, setKnownTypes] = useState<string[]>([]);
  const [preparedCases, setPreparedCases] = useState<Article[]>([]);
  const [hasManifestCases, setHasManifestCases] = useState(false);
  const [showAllCases, setShowAllCases] = useState(false);

  useEffect(() => {
    let active = true;
    fetch("/api/md4/prepared-cases")
      .then(res => (res.ok ? res.json() : { cases: [] }))
      .then((payload: { cases?: Array<{ article_id: string; name: string; product_type_name: string }> }) => {
        if (!active || !Array.isArray(payload.cases) || payload.cases.length === 0) return;
        const mapped: Article[] = payload.cases.map(c => ({
          article_id: c.article_id,
          name: c.name,
          product_type_name: c.product_type_name,
          description: "",
          color: null,
          has_verified_photos: false,
        }));
        setHasManifestCases(true);
        setPreparedCases(mapped);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);
  const [selectedArticle, setSelectedArticle] = useState<Article | null>(null);
  const [similarityState, setSimilarityState] = useState<SimilarityState>({ status: "idle" });
  const [tracker] = useState(() => new SimilarityRequestTracker());
  const handledNonceRef = useRef<number>(-1);
  const selectedArticleIdRef = useRef<string | null>(null);

  const loadArticles = useCallback(
    async (signal: AbortSignal) => {
      const requestNonce = submitted.nonce;
      const params: { q?: string; product_type_name?: string; offset?: number; limit?: number } = {
        offset: submitted.offset,
        limit: PAGE_LIMIT,
      };
      if (submitted.q.trim()) params.q = submitted.q.trim();
      if (submitted.productTypeName.trim()) params.product_type_name = submitted.productTypeName.trim();
      const response = await api.md4.articles(params, { signal });
      return { nonce: requestNonce, response };
    },
    [submitted]
  );

  const articlesQuery = useQuery(loadArticles);

  useEffect(() => {
    if (articlesQuery.status !== "ready") return;
    const { nonce, response } = articlesQuery.data;
    if (nonce !== submitted.nonce) return;
    if (handledNonceRef.current === nonce) return;
    handledNonceRef.current = nonce;

    const items = response.data.items;
    const batchTypes = extractProductTypes(items);
    const currentSelectedId = selectedArticleIdRef.current;
    const nextOrigin =
      items.length === 0
        ? null
        : currentSelectedId
          ? items.find(item => item.article_id === currentSelectedId) ?? items[0]
          : items[0];
    const nextOriginId = nextOrigin?.article_id ?? null;
    const originChanged = nextOriginId !== currentSelectedId;
    selectedArticleIdRef.current = nextOriginId;

    if (originChanged || nextOrigin === null || tracker.originId !== nextOriginId) {
      tracker.selectOrigin(nextOriginId);
    }

    Promise.resolve().then(() => {
      if (batchTypes.length > 0) {
        setKnownTypes(previous =>
          Array.from(new Set([...previous, ...batchTypes])).sort((a, b) => a.localeCompare(b, "es"))
        );
      }
      if (items.length > 0 && !hasManifestCases) {
        setPreparedCases(previous => (previous.length > 0 ? previous : items.slice(0, 4)));
      }
      setSelectedArticle(nextOrigin);
      if (originChanged || nextOrigin === null) {
        setSimilarityState({ status: "idle" });
      }
    });
  }, [articlesQuery, submitted.nonce, tracker]);

  useEffect(() => {
    return () => {
      tracker.dispose();
    };
  }, [tracker]);

  const selectOriginArticle = useCallback((article: Article) => {
    selectedArticleIdRef.current = article.article_id;
    tracker.selectOrigin(article.article_id);
    setSelectedArticle(article);
    setSimilarityState({ status: "idle" });
  }, [tracker]);

  const runSimilarity = useCallback(async (article: Article) => {
    const { requestId, signal } = tracker.begin(article.article_id);
    selectedArticleIdRef.current = article.article_id;
    setSelectedArticle(article);
    setSimilarityState({ status: "loading", articleId: article.article_id });

    try {
      const catalogPromise = article.description
        ? Promise.resolve(null)
        : api.md4.articles({ q: article.article_id, limit: 1 }, { signal }).catch(() => null);
      const [response, catalogMatch] = await Promise.all([
        api.md4.similar(
          { article_id: article.article_id, top_k: 5 },
          { signal }
        ),
        catalogPromise,
      ]);
      if (!tracker.isCurrent(requestId, response.data.origin)) {
        return;
      }
      const fullArticle = catalogMatch?.data.items.find(
        item => item.article_id === article.article_id
      );
      if (fullArticle) {
        setSelectedArticle(fullArticle);
      }
      setSimilarityState({
        status: "ready",
        data: response.data,
        metadata: response.metadata,
      });
    } catch (cause) {
      if (signal.aborted || !tracker.isCurrent(requestId, article.article_id)) {
        return;
      }
      const err =
        cause instanceof ApiError
          ? cause
          : new ApiError(0, "unknown", "No se pudo consultar la similitud");
      setSimilarityState({
        status: err.status === 503 ? "unavailable" : "error",
        error: err,
      });
    }
  }, [tracker]);

  function handleSearchSubmit(event: React.FormEvent) {
    event.preventDefault();
    const err = validateSearchTerm(queryInput) ?? validateSearchTerm(typeInput);
    if (err) {
      setInputError(err);
      return;
    }
    setInputError(undefined);
    tracker.selectOrigin(null);
    setSimilarityState({ status: "idle" });
    setSubmitted(prev => ({
      q: queryInput.trim(),
      productTypeName: typeInput.trim(),
      offset: 0,
      nonce: prev.nonce + 1,
    }));
  }

  function handleResetFilters() {
    setQueryInput("");
    setTypeInput("");
    setInputError(undefined);
    tracker.selectOrigin(null);
    setSimilarityState({ status: "idle" });
    setSubmitted(prev => ({ q: "", productTypeName: "", offset: 0, nonce: prev.nonce + 1 }));
  }

  function navigatePage(nextOffset: number) {
    tracker.selectOrigin(null);
    setSimilarityState({ status: "idle" });
    setSubmitted(prev => ({
      ...prev,
      offset: Math.max(0, nextOffset),
      nonce: prev.nonce + 1,
    }));
  }

  const currentCatalog =
    articlesQuery.status === "ready" && articlesQuery.data.nonce === submitted.nonce
      ? articlesQuery.data.response
      : null;
  const isCatalogLoading =
    articlesQuery.status === "loading" ||
    (articlesQuery.status === "ready" && articlesQuery.data.nonce !== submitted.nonce);
  const page = currentCatalog ? currentCatalog.data : null;
  const catalogMeta = currentCatalog ? currentCatalog.metadata : null;
  const hasPrev = (page?.offset ?? 0) > 0;
  const hasNext = page ? page.offset + page.items.length < page.total : false;
  const readyMatchesSelected =
    similarityState.status === "ready" &&
    selectedArticle !== null &&
    similarityState.data.origin === selectedArticle.article_id;
  const loadingMatchesSelected =
    similarityState.status === "loading" &&
    selectedArticle !== null &&
    similarityState.articleId === selectedArticle.article_id;

  const demonstration = (
    <div>
      {articlesQuery.status === "unavailable" ? (
        <State
          kind="unavailable"
          title="Artefactos MD4 no disponibles"
          description={`${articlesQuery.error.message}. Configure HM_ARTIFACT_ROOT con la subcarpeta md4 validada para habilitar la consulta real del catálogo y embeddings SBERT.`}
        />
      ) : articlesQuery.status === "error" ? (
        <State
          kind="error"
          title="No se pudo consultar el catálogo MD4"
          description={articlesQuery.error.message}
          action={
            <Button
              type="button"
              onClick={() => setSubmitted(prev => ({ ...prev, nonce: prev.nonce + 1 }))}
            >
              Reintentar
            </Button>
          }
        />
      ) : (
        <div className="grid gap-6">
          <Panel title="Buscador del catálogo y filtros">
            <form onSubmit={handleSearchSubmit} className="grid gap-4 md:grid-cols-12 md:items-end">
              <div className="md:col-span-5">
                <Field
                  label="Nombre o article_id (10 dígitos)"
                  placeholder="Ej. 0108775015 o nombre de prenda"
                  value={queryInput}
                  maxLength={100}
                  error={inputError}
                  hint="Conserva ceros iniciales en IDs de 10 dígitos."
                  onChange={event => {
                    setQueryInput(event.target.value);
                    if (inputError) setInputError(validateSearchTerm(event.target.value));
                  }}
                />
              </div>

              <div className="md:col-span-4">
                <Field
                  id="md4-product-type"
                  label="Tipo de producto"
                  list="md4-product-types"
                  placeholder="Ej. Vest top, Trousers, Bra"
                  value={typeInput}
                  maxLength={100}
                  hint="Filtra todo el catálogo por product_type_name."
                  onChange={event => setTypeInput(event.target.value)}
                />
                <datalist id="md4-product-types">
                  {knownTypes.map(ptype => (
                    <option key={ptype} value={ptype} />
                  ))}
                </datalist>
              </div>

              <div className="md:col-span-3 flex flex-wrap gap-2">
                <Button type="submit">Buscar</Button>
                <Button type="button" variant="outline" onClick={handleResetFilters}>
                  Limpiar
                </Button>
              </div>
            </form>

            {preparedCases.length > 0 && (
              <div className="mt-4 pt-4 border-t border-border">
                <p className="text-xs uppercase tracking-wider text-muted mb-2">
                  Casos reales del catálogo cargado
                </p>
                <div className="flex flex-wrap gap-2">
                  {(showAllCases ? preparedCases : preparedCases.slice(0, 3)).map(item => (
                    <Button
                      key={item.article_id}
                      type="button"
                      variant={
                        selectedArticle?.article_id === item.article_id ? "default" : "outline"
                      }
                      onClick={() => void runSimilarity(item)}
                    >
                      {item.name} ({item.article_id})
                    </Button>
                  ))}
                  {preparedCases.length > 3 && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => setShowAllCases(v => !v)}
                    >
                      {showAllCases ? "Ver menos ejemplos" : `Ver más ejemplos (${preparedCases.length - 3})`}
                    </Button>
                  )}
                </div>
              </div>
            )}
          </Panel>

          <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
            <div className="lg:col-span-5 grid gap-4">
              <Panel title="Resultados del catálogo">
                {isCatalogLoading && (
                  <div className="grid gap-3" aria-busy="true" aria-label="Buscando artículos">
                    <div className="h-24 rounded border border-border bg-elevated animate-pulse" />
                    <div className="h-24 rounded border border-border bg-elevated animate-pulse" />
                    <div className="h-24 rounded border border-border bg-elevated animate-pulse" />
                  </div>
                )}

                {page && page.items.length === 0 && (
                  <State
                    kind="empty"
                    title="Sin artículos coincidentes"
                    description="No se encontraron prendas en el catálogo auditado para los criterios ingresados."
                    action={
                      <Button type="button" variant="outline" onClick={handleResetFilters}>
                        Restablecer filtros
                      </Button>
                    }
                  />
                )}

                {page && page.items.length > 0 && (
                  <div className="grid gap-3">
                    <p className="text-sm text-muted">
                      Mostrando {number(page.offset + 1, 0)}–
                      {number(page.offset + page.items.length, 0)} de {number(page.total, 0)}{" "}
                      artículos
                    </p>
                    <ul className="grid gap-2 list-none p-0 m-0">
                      {page.items.map(item => {
                        const isSelected = selectedArticle?.article_id === item.article_id;
                        return (
                          <li key={item.article_id}>
                            <button
                              type="button"
                              onClick={() => selectOriginArticle(item)}
                              aria-pressed={isSelected}
                              className={`w-full text-left rounded border p-3 transition-colors ${
                                isSelected
                                  ? "border-accent bg-elevated"
                                  : "border-border bg-background hover:bg-elevated"
                              }`}
                            >
                              <div className="flex items-center justify-between gap-2 text-xs text-muted">
                                <span className="font-mono tabular-nums">{item.article_id}</span>
                                <span>{item.product_type_name}</span>
                              </div>
                              <span className="mt-1 block text-base text-foreground">
                                {item.name}
                              </span>
                              <span className="mt-0.5 block text-xs text-muted">
                                {item.color ?? "Color no registrado"}
                              </span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>

                    <div className="flex items-center justify-between gap-2 pt-2 border-t border-border">
                      <Button
                        type="button"
                        variant="outline"
                        disabled={!hasPrev}
                        onClick={() => navigatePage(page.offset - PAGE_LIMIT)}
                      >
                        Anterior
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        disabled={!hasNext}
                        onClick={() => navigatePage(page.offset + PAGE_LIMIT)}
                      >
                        Siguiente
                      </Button>
                    </div>
                  </div>
                )}
              </Panel>

              {catalogMeta && (
                <Panel title="Procedencia del catálogo">
                  <Provenance metadata={catalogMeta} />
                </Panel>
              )}
            </div>

            <div className="lg:col-span-7 grid gap-4">
              <Panel title="Artículo origen seleccionado">
                {selectedArticle ? (
                  <div className="grid gap-4">
                    <ArticleCard
                      article={selectedArticle}
                      roleLabel="Artículo origen"
                      selected
                      photoSize="lg"
                    />
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <p className="text-sm text-muted">
                        Recupera hasta 5 artículos distintos con mayor similitud coseno en SBERT (excluye origen y textos duplicados).
                      </p>
                      <Button
                        type="button"
                        disabled={loadingMatchesSelected}
                        onClick={() => void runSimilarity(selectedArticle)}
                      >
                        {loadingMatchesSelected
                          ? "Consultando vecinos…"
                          : "Consultar 5 similares"}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <State
                    kind="empty"
                    title="Ningún artículo seleccionado"
                    description="Elija un artículo del catálogo para inspeccionar sus metadatos y consultar similares."
                  />
                )}
              </Panel>

              <Panel title="Artículos textualmente similares (Top-5 SBERT)">
                {(similarityState.status === "idle" ||
                  (similarityState.status === "ready" && !readyMatchesSelected) ||
                  (similarityState.status === "loading" && !loadingMatchesSelected)) && (
                  <p className="text-sm text-muted">
                    Presione «Consultar 5 similares» o seleccione un caso real para obtener los vecinos por similitud coseno.
                  </p>
                )}

                {loadingMatchesSelected && (
                  <div className="grid gap-3" aria-busy="true" aria-label="Consultando vecinos SBERT">
                    <div className="h-32 rounded border border-border bg-elevated animate-pulse" />
                    <div className="h-32 rounded border border-border bg-elevated animate-pulse" />
                  </div>
                )}

                {similarityState.status === "unavailable" && (
                  <State
                    kind="unavailable"
                    title="Motor de similitud no disponible"
                    description={similarityState.error.message}
                  />
                )}

                {similarityState.status === "error" && (
                  <State
                    kind="error"
                    title="Error al consultar similares"
                    description={similarityState.error.message}
                    action={
                      selectedArticle && (
                        <Button
                          type="button"
                          onClick={() => void runSimilarity(selectedArticle)}
                        >
                          Reintentar
                        </Button>
                      )
                    }
                  />
                )}

                {readyMatchesSelected && similarityState.status === "ready" && (
                  <div className="grid gap-4">
                    {similarityState.data.neighbors.length === 0 ? (
                      <State
                        kind="empty"
                        title="Sin vecinos con texto distinto"
                        description="No existen artículos con representación textual diferente disponibles como vecinos para este origen."
                      />
                    ) : (
                      <ol className="grid gap-3 list-none p-0 m-0">
                        {similarityState.data.neighbors.map((neighbor, idx) => (
                          <li key={neighbor.article.article_id}>
                            <ArticleCard
                              article={neighbor.article}
                              roleLabel="Vecino similar"
                              rank={idx + 1}
                              cosine={neighbor.cosine}
                              reasons={
                                selectedArticle
                                  ? explainSimilarity(selectedArticle, neighbor.article)
                                  : undefined
                              }
                              onSelect={item => void runSimilarity(item)}
                              selectLabel="Usar como origen"
                            />
                          </li>
                        ))}
                      </ol>
                    )}

                    <Provenance metadata={similarityState.metadata} />
                  </div>
                )}
              </Panel>
            </div>
          </div>
        </div>
      )}
    </div>
  );

  return (
    <section>
      <p className="eyebrow">Fashion intelligence / 04</p>
      <h1>Similitud textual de productos</h1>
      <p className="intro">
        ¿Qué artículos existentes del catálogo H&amp;M son textualmente similares a una prenda seleccionada mediante embeddings SBERT precomputados?
      </p>
      <div className="section-rule">
        <span>MD4 · Similitud textual</span>
        <span>SBERT all-MiniLM-L6-v2 · Coseno top-5 · Sin personalización</span>
      </div>

      <EvaluationTabs demonstration={demonstration} evaluation={<EvaluationPanel />} />
    </section>
  );
}

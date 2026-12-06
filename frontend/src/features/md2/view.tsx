"use client";

import { useCallback, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { number, percentage } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import { EvaluationTabs } from "@/components/shared/evaluation";
import { Field, Panel } from "@/components/shared/primitives";
import { Metric, TechnicalDetails } from "@/components/shared/science";
import { State } from "@/components/shared/state";
import { Button } from "@/components/ui/button";

const ScientificChart = dynamic(
  () => import("@/components/shared/scientific-chart").then((mod) => mod.ScientificChart),
  { ssr: false }
);

type Rule = components["schemas"]["Rule"];
type SortBy = "lift" | "confidence" | "support";

const DEFAULT_CATEGORIES = ["Swimsuit", "Swimwear bottom"];

function formatSupportPercent(value: number): string {
  return new Intl.NumberFormat("es-PE", {
    style: "percent",
    minimumFractionDigits: 3,
    maximumFractionDigits: 3,
  }).format(value);
}

const CHART_METRIC_CONFIG: Record<
  SortBy,
  { label: string; unit: string; extract: (r: Rule) => number }
> = {
  lift: { label: "Lift (fuerza relativa)", unit: "lift", extract: (r) => r.lift },
  confidence: {
    label: "Confianza (%)",
    unit: "% confianza",
    extract: (r) => Number((r.confidence * 100).toFixed(2)),
  },
  support: {
    label: "Soporte (%)",
    unit: "% soporte",
    extract: (r) => Number((r.support * 100).toFixed(3)),
  },
};

export default function MD2View() {
  const loadCategories = useCallback((signal: AbortSignal) => api.md2.categories("", { signal }), []);
  const loadEvaluation = useCallback((signal: AbortSignal) => api.md2.evaluation({ signal }), []);

  const categoriesState = useQuery(loadCategories);
  const evaluationState = useQuery(loadEvaluation);

  const [filterText, setFilterText] = useState("");
  const [selected, setSelected] = useState<string[]>(DEFAULT_CATEGORIES);
  const [sortBy, setSortBy] = useState<SortBy>("lift");
  const [activeQuery, setActiveQuery] = useState<{ categories: string[]; sortBy: SortBy }>({
    categories: DEFAULT_CATEGORIES,
    sortBy: "lift",
  });
  const [chartMetric, setChartMetric] = useState<SortBy>("lift");
  const [activeRuleIndex, setActiveRuleIndex] = useState(0);

  const loadRules = useCallback(
    (signal: AbortSignal) =>
      api.md2.rules(
        { categories: activeQuery.categories, sort_by: activeQuery.sortBy, limit: 5 },
        { signal }
      ),
    [activeQuery]
  );
  const rulesState = useQuery(loadRules);

  const runSearch = (categoriesToQuery: string[], order: SortBy) => {
    if (categoriesToQuery.length < 1 || categoriesToQuery.length > 2) return;
    setActiveRuleIndex(0);
    setActiveQuery({ categories: [...categoriesToQuery], sortBy: order });
  };

  const filteredVocabulary = useMemo(() => {
    if (categoriesState.status !== "ready") return [];
    const needle = filterText.trim().toLowerCase();
    return categoriesState.data.data.product_type_names.filter(
      (name) => !needle || name.toLowerCase().includes(needle)
    );
  }, [categoriesState, filterText]);

  const toggleCategory = (name: string) => {
    setSelected((prev) => {
      if (prev.includes(name)) return prev.filter((item) => item !== name);
      if (prev.length >= 2) return [prev[1], name];
      return [...prev, name];
    });
  };

  const rules: Rule[] = rulesState.status === "ready" ? rulesState.data.data : [];
  const activeRule = rules[activeRuleIndex] ?? rules[0] ?? null;

  const demonstration = (
    <div className="space-y-6">
      {categoriesState.status === "loading" && (
        <State
          kind="loading"
          title="Cargando vocabulario MD2"
          description="Leyendo el contrato de 76 categorías product_type_name."
        />
      )}

      {categoriesState.status === "unavailable" && (
        <State
          kind="unavailable"
          title="Módulo MD2 no disponible"
          description={categoriesState.error.message}
        />
      )}

      {categoriesState.status === "error" && (
        <State
          kind="error"
          title="Error al cargar categorías MD2"
          description={categoriesState.error.message}
        />
      )}

      {categoriesState.status === "ready" && (
        <div className="grid gap-6 lg:grid-cols-[minmax(280px,360px)_minmax(0,1fr)] items-start">
          <Panel title="Selección de cesta (1–2 categorías)">
            <div className="space-y-4">
              <Field
                label="Filtrar categoría de prenda"
                value={filterText}
                onChange={(event) => setFilterText(event.target.value)}
                placeholder="Ej. Swimsuit, Trousers, Socks..."
                hint={`Categorías disponibles: ${categoriesState.data.data.product_type_names.length} tipos`}
              />

              <div className="field">
                <label htmlFor="md2-sort">Criterio de orden (top 5)</label>
                <select
                  id="md2-sort"
                  value={sortBy}
                  onChange={(event) => setSortBy(event.target.value as SortBy)}
                >
                  <option value="lift">Lift (fuerza de asociación)</option>
                  <option value="confidence">Confianza (%)</option>
                  <option value="support">Soporte en cestas</option>
                </select>
              </div>

              <div>
                <p className="text-sm text-muted mb-2">
                  Seleccionadas ({selected.length}/2):{" "}
                  <strong className="text-foreground">
                    {selected.length ? selected.join(" + ") : "Ninguna"}
                  </strong>
                </p>
                <div
                  className="max-h-56 overflow-y-auto border border-border rounded p-2 grid gap-1 bg-elevated"
                  role="group"
                  aria-label="Categorías product_type_name"
                >
                  {filteredVocabulary.map((cat) => {
                    const isSelected = selected.includes(cat);
                    return (
                      <button
                        key={cat}
                        type="button"
                        aria-pressed={isSelected}
                        onClick={() => toggleCategory(cat)}
                        className={`text-left px-2.5 py-1.5 rounded text-sm border transition-colors ${
                          isSelected
                            ? "border-accent bg-accent/15 text-foreground"
                            : "border-transparent text-muted hover:text-foreground hover:bg-surface"
                        }`}
                      >
                        {cat}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  disabled={selected.length < 1 || selected.length > 2 || rulesState.status === "loading"}
                  onClick={() => runSearch(selected, sortBy)}
                >
                  Buscar reglas
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setSelected(DEFAULT_CATEGORIES);
                    setSortBy("lift");
                    runSearch(DEFAULT_CATEGORIES, "lift");
                  }}
                >
                  Caso auditado
                </Button>
              </div>

              <p className="text-xs text-muted">
                Coocurrencia en cestas binarias cliente-día. No implica causalidad ni recomendación por SKU individual.
              </p>
            </div>
          </Panel>

          <div className="space-y-6 min-w-0">
            {rulesState.status === "loading" && (
              <State
                kind="loading"
                title="Consultando ruleset congelado"
                description="Buscando reglas compatibles en la partición de desarrollo."
              />
            )}

            {(rulesState.status === "error" || rulesState.status === "unavailable") && (
              <State
                kind={rulesState.status === "unavailable" ? "unavailable" : "error"}
                title="No se pudieron consultar las reglas"
                description={rulesState.error.message}
              />
            )}

            {rulesState.status === "ready" && rules.length === 0 && (
              <State
                kind="empty"
                title="Sin reglas compatibles en el ruleset"
                description="La combinación elegida no supera los umbrales congelados (soporte ≥ 0.0005, confianza ≥ 0.20, lift > 1)."
              />
            )}

            {rulesState.status === "ready" && activeRule && (
              <>
                <Panel title="Regla seleccionada">
                  <div className="flex flex-wrap items-center gap-3 py-3 px-4 rounded bg-elevated border border-border mb-4">
                    <span className="font-medium text-foreground">
                      {activeRule.antecedent.join(" + ")}
                    </span>
                    <ArrowRight size={18} className="text-accent shrink-0" aria-hidden />
                    <span className="font-medium text-accent">
                      {activeRule.consequent.join(" + ")}
                    </span>
                  </div>

                  <p className="text-base text-foreground mb-4">
                    Entre las cestas que contienen{" "}
                    <strong>{activeRule.antecedent.join(" + ")}</strong>, el{" "}
                    <strong className="text-accent">{percentage(activeRule.confidence)}</strong>{" "}
                    también contiene <strong>{activeRule.consequent.join(" + ")}</strong>.
                  </p>

                  <div className="grid gap-4 sm:grid-cols-3 mb-4">
                    <div>
                      <p className="text-xs text-muted uppercase tracking-wider">Confianza</p>
                      <p className="metric-value">{percentage(activeRule.confidence)}</p>
                    </div>
                    <div>
                      <p className="text-xs text-muted uppercase tracking-wider">Lift</p>
                      <p className="metric-value">{number(activeRule.lift, 2)}</p>
                      <p className="text-xs text-muted mt-1">
                        Frecuencia frente a lo esperado por azar (no es probabilidad).
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-muted uppercase tracking-wider">Soporte</p>
                      <p className="metric-value">{formatSupportPercent(activeRule.support)}</p>
                      <p className="text-xs text-muted mt-1">
                        Proporción del total de cestas diarias donde coinciden.
                      </p>
                    </div>
                  </div>

                  <p className="text-xs text-muted">
                    Nota: la coocurrencia en una cesta diaria no demuestra causalidad ni predice compra futura individual.
                  </p>
                </Panel>

                <Panel title={`Top ${rules.length} reglas compatibles`}>
                  <div className="chart-table">
                    <table>
                      <caption>Resultados sobre cestas históricas de desarrollo</caption>
                      <thead>
                        <tr>
                          <th scope="col">Antecedente → Consecuente</th>
                          <th scope="col">Confianza</th>
                          <th scope="col">Lift</th>
                          <th scope="col">Soporte</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rules.map((rule, index) => {
                          const label = `${rule.antecedent.join(" + ")} → ${rule.consequent.join(" + ")}`;
                          const isCurrent = index === activeRuleIndex;
                          return (
                            <tr
                              key={label}
                              className={isCurrent ? "bg-accent/10" : undefined}
                            >
                              <td>
                                <button
                                  type="button"
                                  onClick={() => setActiveRuleIndex(index)}
                                  className="text-left underline-offset-4 hover:underline text-foreground"
                                  aria-pressed={isCurrent}
                                >
                                  {label}
                                </button>
                              </td>
                              <td>{percentage(rule.confidence)}</td>
                              <td>{number(rule.lift, 2)}</td>
                              <td>{formatSupportPercent(rule.support)}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </Panel>

                <TechnicalDetails summary="Ver gráfico comparativo de las 5 reglas">
                  <Panel title="Magnitud visualizada en gráfico (eje único)">
                    <div className="flex flex-wrap gap-2 mb-4" role="group" aria-label="Seleccionar métrica del gráfico">
                      {(["lift", "confidence", "support"] as const).map((metricKey) => (
                        <Button
                          key={metricKey}
                          type="button"
                          variant={chartMetric === metricKey ? "default" : "outline"}
                          aria-pressed={chartMetric === metricKey}
                          onClick={() => setChartMetric(metricKey)}
                        >
                          {CHART_METRIC_CONFIG[metricKey].label}
                        </Button>
                      ))}
                    </div>
                    <ScientificChart
                      title={`Comparación de ${CHART_METRIC_CONFIG[chartMetric].label.toLowerCase()} en top reglas`}
                      kind="bar"
                      labels={rules.map((r) => `${r.antecedent.join(" + ")} → ${r.consequent.join(" + ")}`)}
                      series={[
                        {
                          name: CHART_METRIC_CONFIG[chartMetric].label,
                          values: rules.map(CHART_METRIC_CONFIG[chartMetric].extract),
                        },
                      ]}
                      metadata={{
                        ...rulesState.data.metadata,
                        unit: CHART_METRIC_CONFIG[chartMetric].unit,
                      }}
                    />
                  </Panel>
                </TechnicalDetails>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );

  const evaluation = (
    <div className="space-y-6">
      {evaluationState.status === "loading" && (
        <State
          kind="loading"
          title="Cargando evaluación MD2"
          description="Consultando persistencia en test, estabilidad Jaccard y comparación de algoritmos."
        />
      )}

      {evaluationState.status === "unavailable" && (
        <State
          kind="unavailable"
          title="Evaluación MD2 no disponible"
          description={evaluationState.error.message}
        />
      )}

      {evaluationState.status === "error" && (
        <State
          kind="error"
          title="Error al cargar evaluación MD2"
          description={evaluationState.error.message}
        />
      )}

      {evaluationState.status === "ready" && (() => {
        const PRIMARY_MD2_LABELS: Record<string, string> = {
          "Reglas congeladas persistentes en test": "Reglas evaluadas en test que se mantuvieron",
          "Tasa de persistencia top-20 en test": "Tasa de persistencia en test (Top-20)",
          "Confianza test (Swimsuit + Swimwear bottom → Bikini top)": "Confianza de la regla líder en test",
          "Lift test (Swimsuit + Swimwear bottom → Bikini top)": "Lift de la regla líder en test",
          "Reglas en ruleset de desarrollo": "Total de reglas en desarrollo",
          "Vocabulario de categorías (product_type_name)": "Categorías de prendas analizadas",
        };
        const primaryMetrics = evaluationState.data.data.metrics.filter((m) =>
          Object.hasOwn(PRIMARY_MD2_LABELS, m.name),
        );
        const technicalMetrics = evaluationState.data.data.metrics.filter(
          (m) => !Object.hasOwn(PRIMARY_MD2_LABELS, m.name),
        );
        return (
          <>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {primaryMetrics.map((metric) => (
                <Metric
                  key={`${metric.name}-${metric.metadata.partition}`}
                  label={PRIMARY_MD2_LABELS[metric.name] ?? metric.name}
                  value={metric.value}
                  metadata={metric.metadata}
                />
              ))}
            </div>

            <TechnicalDetails summary="Ver estabilidad Jaccard, sensibilidad, umbrales y comparación metodológica">
              <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3 mb-4">
                {technicalMetrics.map((metric) => (
                  <Metric
                    key={`${metric.name}-${metric.metadata.partition}`}
                    label={metric.name}
                    value={metric.value}
                    metadata={metric.metadata}
                  />
                ))}
              </div>
              <Panel title="Alcance y límites de la evaluación MD2">
                <ul className="list-disc pl-5 space-y-2 text-sm text-muted">
                  {evaluationState.data.data.notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              </Panel>
            </TechnicalDetails>
          </>
        );
      })()}
    </div>
  );

  return (
      <section className="space-y-6">
        <header>
          <p className="eyebrow">Fashion intelligence / 02</p>
          <h1>Relaciones entre categorías</h1>
          <p className="intro">
            ¿Qué categorías de ropa aparecen juntas en la misma cesta diaria? Consulta sobre las
            reglas verificadas del catálogo histórico.
          </p>
          <div className="section-rule">
            <span>MD2 · Asociación categórica</span>
            <span>FP-Growth / Apriori · 1,717 reglas · 76 categorías</span>
          </div>
        </header>

        <EvaluationTabs demonstration={demonstration} evaluation={evaluation} />
      </section>
  );
}

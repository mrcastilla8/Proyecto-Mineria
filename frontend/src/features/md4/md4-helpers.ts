import type { ScientificMetadata } from "../../lib/api";
import type { components } from "../../lib/api-schema";
import { number } from "../../lib/format";

export type Article = components["schemas"]["Article"];
export type ArticlePage = components["schemas"]["ArticlePage"];
export type Neighbor = components["schemas"]["Neighbor"];
export type Similarity = components["schemas"]["Similarity"];
export type Evaluation = components["schemas"]["Evaluation"];
export type MetricItem = components["schemas"]["Metric"];

const STOPWORDS = new Set([
  "the", "and", "with", "for", "from", "that", "this", "into", "your",
  "con", "para", "por", "una", "uno", "unos", "unas", "los", "las", "del", "que", "sin",
]);

export function formatCosine(value: number): string {
  return number(value, 4);
}

export function cosineBarPercent(value: number): string {
  const clamped = Math.max(0, Math.min(1, Number.isFinite(value) ? value : 0));
  return `${(clamped * 100).toFixed(1)}%`;
}

export function validateSearchTerm(value: string): string | undefined {
  if (value.length > 100) {
    return "La búsqueda no puede superar los 100 caracteres.";
  }
  return undefined;
}

export function extractProductTypes(items: Article[]): string[] {
  return Array.from(new Set(items.map(item => item.product_type_name).filter(Boolean)))
    .sort((a, b) => a.localeCompare(b, "es"));
}

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .split(/[^a-z0-9]+/)
    .filter(token => token.length >= 3 && !STOPWORDS.has(token));
}

export function explainSimilarity(origin: Article, neighbor: Article): string[] {
  const reasons: string[] = [];
  if (origin.product_type_name.toLowerCase() === neighbor.product_type_name.toLowerCase()) {
    reasons.push(`Mismo tipo de producto: ${origin.product_type_name}`);
  } else {
    reasons.push(`Tipo relacionado: ${neighbor.product_type_name}`);
  }
  if (origin.color && neighbor.color && origin.color.toLowerCase() === neighbor.color.toLowerCase()) {
    reasons.push(`Color coincidente: ${origin.color}`);
  }
  const originTokens = new Set(tokenize(`${origin.name} ${origin.description}`));
  const shared = Array.from(
    new Set(tokenize(`${neighbor.name} ${neighbor.description}`).filter(token => originTokens.has(token)))
  ).slice(0, 5);
  if (shared.length > 0) {
    reasons.push(`Términos compartidos: ${shared.join(", ")}`);
  } else {
    reasons.push("Proximidad semántica en espacio SBERT sin coincidencia léxica literal destacada");
  }
  return reasons;
}

export type EvaluationChartGroup = {
  key: string;
  title: string;
  labels: string[];
  series: { name: string; values: (number | null)[] }[];
  metadata: ScientificMetadata;
};

export function parseMetricLabel(metric: MetricItem): { model: string; metricName: string } {
  const parts = metric.name.split(" · ");
  if (parts.length >= 2) {
    return { model: parts[0].trim(), metricName: parts.slice(1).join(" · ").trim() };
  }
  return { model: metric.metadata.model, metricName: metric.name };
}

export function groupEvaluationMetrics(
  evaluation: Evaluation,
  fallbackMetadata: ScientificMetadata
): EvaluationChartGroup[] {
  const groups = new Map<
    string,
    {
      unit: string;
      partition: string;
      metadata: ScientificMetadata;
      models: string[];
      metricNames: string[];
      values: Map<string, number>;
    }
  >();

  for (const item of evaluation.metrics) {
    const unit = item.metadata.unit || fallbackMetadata.unit;
    const partition = item.metadata.partition || fallbackMetadata.partition;
    const key = `${unit}::${partition}`;
    let group = groups.get(key);
    if (!group) {
      group = {
        unit,
        partition,
        metadata: item.metadata,
        models: [],
        metricNames: [],
        values: new Map(),
      };
      groups.set(key, group);
    }
    const { model, metricName } = parseMetricLabel(item);
    if (!group.models.includes(model)) group.models.push(model);
    if (!group.metricNames.includes(metricName)) group.metricNames.push(metricName);
    group.values.set(`${model}::${metricName}`, item.value);
  }

  return Array.from(groups.entries()).map(([key, group]) => ({
    key,
    title: `Comparación automática (${group.unit})`,
    labels: group.models,
    series: group.metricNames.map(metricName => ({
      name: metricName,
      values: group.models.map(model => group.values.get(`${model}::${metricName}`) ?? null),
    })),
    metadata: group.metadata,
  }));
}

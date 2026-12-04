import type { ChartSeries } from "@/components/shared/scientific-chart";
import type { components } from "@/lib/api-schema";

export type PointDto = components["schemas"]["Point"];
export type EvaluationDto = components["schemas"]["Evaluation"];
export type EvaluationSeriesDto = components["schemas"]["EvaluationSeries"];
export type MetricDto = components["schemas"]["Metric"];

export type HistoryRangeKey = "90d" | "180d" | "all";

export const CUTOFF_ISO = "2020-06-03";

export const VAL_EVALUATION_SERIES_NAMES = [
  "validacion_sarima_observado",
  "validacion_sarima_pronosticado",
] as const;

export const TEST_EVALUATION_SERIES_NAMES = [
  "test_retrospectivo_sarima_observado",
  "test_retrospectivo_sarima_pronosticado",
  "test_retrospectivo_naive_pronosticado",
] as const;

export const RANGE_OPTIONS: { key: HistoryRangeKey; label: string; start?: string }[] = [
  { key: "90d", label: "Últimos 90 días", start: "2020-03-06" },
  { key: "180d", label: "Últimos 180 días", start: "2019-12-07" },
  { key: "all", label: "Histórico completo (623 días)" },
];

export function buildDemoChartData(
  history: PointDto[],
  forecast: PointDto[],
): { labels: string[]; series: ChartSeries[] } {
  const labelSet = new Set<string>();
  const historyMap = new Map<string, number>();
  const forecastMap = new Map<string, number>();

  for (const pt of history) {
    labelSet.add(pt.date);
    historyMap.set(pt.date, pt.value);
  }
  for (const pt of forecast) {
    labelSet.add(pt.date);
    forecastMap.set(pt.date, pt.value);
  }

  const labels = Array.from(labelSet).sort();
  // Conectar visualmente el último punto observado (2020-06-03) al primer pronóstico solo en la tabla/serie separada:
  // aquí se mantienen nulos fuera de su ventana para no mezclar observaciones con pronóstico.
  const observedValues = labels.map((d) => historyMap.get(d) ?? null);
  const forecastValues = labels.map((d) => forecastMap.get(d) ?? null);

  return {
    labels,
    series: [
      { name: "Histórico observado (hasta 03/06/2020)", values: observedValues },
      { name: "Pronóstico SARIMA (7 días)", values: forecastValues },
    ],
  };
}

export function buildEvaluationChartData(
  seriesList: EvaluationSeriesDto[],
  names: string[],
  displayNames: Record<string, string>,
): { labels: string[]; series: ChartSeries[]; metadata: EvaluationSeriesDto["metadata"] | null } {
  const selected = names
    .map((name) => seriesList.find((item) => item.name === name))
    .filter((item): item is EvaluationSeriesDto => item !== undefined);

  if (selected.length === 0) {
    return { labels: [], series: [], metadata: null };
  }

  const labelSet = new Set<string>();
  const maps = selected.map((item) => {
    const map = new Map<string, number>();
    for (const pt of item.points) {
      labelSet.add(pt.date);
      map.set(pt.date, pt.value);
    }
    return map;
  });

  const labels = Array.from(labelSet).sort();
  const series: ChartSeries[] = selected.map((item, idx) => ({
    name: displayNames[item.name] ?? item.name,
    values: labels.map((d) => maps[idx].get(d) ?? null),
  }));

  return { labels, series, metadata: selected[0].metadata };
}

export function metricValue(metrics: MetricDto[], name: string): MetricDto | undefined {
  return metrics.find((m) => m.name === name);
}

export interface ComparisonRow {
  model: string;
  mae: number;
  rmse: number | null;
  sesgo: number | null;
  partition: MetricDto["metadata"]["partition"];
  selected?: boolean;
}

export function extractComparisonRows(
  metrics: MetricDto[],
  partition: "validacion" | "test_retrospectivo",
): ComparisonRow[] {
  const prefix = `${partition}_`;
  const defs: { key: string; label: string; selected?: boolean }[] =
    partition === "validacion"
      ? [
          { key: "sarima", label: "SARIMA(1,0,1)(0,1,1,7)", selected: true },
          { key: "sarima_101_111_7", label: "SARIMA(1,0,1)(1,1,1,7)" },
          { key: "naive", label: "Baseline Naive" },
          { key: "ets", label: "ETS(N,N)" },
          { key: "media28", label: "Baseline Media 28d" },
          { key: "media7", label: "Baseline Media 7d" },
          { key: "snaive7", label: "Baseline SNaive 7d" },
        ]
      : [
          { key: "sarima", label: "SARIMA(1,0,1)(0,1,1,7)", selected: true },
          { key: "ets", label: "ETS(N,N)" },
          { key: "naive", label: "Baseline Naive" },
        ];

  const rows: ComparisonRow[] = [];
  for (const def of defs) {
    const maeMetric = metricValue(metrics, `${prefix}${def.key}_mae`);
    if (!maeMetric) continue;
    rows.push({
      model: def.label,
      mae: maeMetric.value,
      rmse: metricValue(metrics, `${prefix}${def.key}_rmse`)?.value ?? null,
      sesgo: metricValue(metrics, `${prefix}${def.key}_sesgo`)?.value ?? null,
      partition: maeMetric.metadata.partition,
      selected: def.selected,
    });
  }
  return rows;
}

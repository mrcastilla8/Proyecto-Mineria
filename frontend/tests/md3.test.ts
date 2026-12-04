import { describe, expect, it } from "vitest";
import {
  buildDemoChartData,
  buildEvaluationChartData,
  extractComparisonRows,
  type EvaluationSeriesDto,
  type MetricDto,
} from "../src/features/md3/md3-utils";

const baseMeta: MetricDto["metadata"] = {
  model: "SARIMA_101_011_7",
  artifact_version: "test",
  source: "synthetic-test",
  sha256: "0".repeat(64),
  unit: "registros diarios",
  period_start: "2020-06-03",
  period_end: "2020-06-10",
  partition: "validacion",
  sample_size: 105,
  limitations: ["Solo prueba unitaria"],
  provisional: false,
};

describe("Utilidades de MD3", () => {
  it("alinea histórico y pronóstico sin mezclar fechas", () => {
    const { labels, series } = buildDemoChartData(
      [
        { date: "2020-06-02", value: 44666 },
        { date: "2020-06-03", value: 53187 },
      ],
      [
        { date: "2020-06-04", value: 48296.88 },
        { date: "2020-06-05", value: 47337.25 },
      ],
    );
    expect(labels).toEqual(["2020-06-02", "2020-06-03", "2020-06-04", "2020-06-05"]);
    expect(series[0].values).toEqual([44666, 53187, null, null]);
    expect(series[1].values).toEqual([null, null, 48296.88, 47337.25]);
  });

  it("construye series de evaluación preservando residuos negativos", () => {
    const input: EvaluationSeriesDto[] = [
      {
        name: "test_retrospectivo_sarima_residuo",
        kind: "residuo",
        origin: "2020-06-03",
        points: [{ date: "2020-06-05", value: -2867.25 }],
        metadata: { ...baseMeta, partition: "test_retrospectivo" },
      },
    ];
    const result = buildEvaluationChartData(
      input,
      ["test_retrospectivo_sarima_residuo"],
      { test_retrospectivo_sarima_residuo: "Residuo SARIMA" },
    );
    expect(result.labels).toEqual(["2020-06-05"]);
    expect(result.series[0].values).toEqual([-2867.25]);
    expect(result.metadata?.partition).toBe("test_retrospectivo");
  });

  it("separa filas de comparación por partición", () => {
    const metrics: MetricDto[] = [
      { name: "validacion_sarima_mae", value: 7768.4, metadata: baseMeta },
      { name: "validacion_naive_mae", value: 7969.7, metadata: { ...baseMeta, model: "naive" } },
      {
        name: "test_retrospectivo_sarima_mae",
        value: 7493.8,
        metadata: { ...baseMeta, partition: "test_retrospectivo" },
      },
    ];
    const valRows = extractComparisonRows(metrics, "validacion");
    const testRows = extractComparisonRows(metrics, "test_retrospectivo");
    expect(valRows).toHaveLength(2);
    expect(valRows.every((r) => r.partition === "validacion")).toBe(true);
    expect(testRows).toHaveLength(1);
    expect(testRows[0].partition).toBe("test_retrospectivo");
  });
});

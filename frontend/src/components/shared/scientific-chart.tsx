"use client";
import { useEffect, useRef, useState } from "react";
import { init, use as registerCharts } from "echarts/core";
import { BarChart, LineChart } from "echarts/charts";
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  AriaComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { ScientificMetadata } from "@/lib/api";
import { number } from "@/lib/format";
import { State } from "./state";
import { Provenance, TechnicalDetails } from "./science";

registerCharts([
  BarChart,
  LineChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  AriaComponent,
  CanvasRenderer,
]);

export type ChartSeries = { name: string; values: (number | null)[] };

export function ScientificChart({
  title,
  subtitle,
  kind,
  labels,
  series,
  metadata,
  height = 360,
}: {
  title: string;
  subtitle?: string;
  kind: "line" | "bar" | "time";
  labels: string[];
  series: ChartSeries[];
  metadata: ScientificMetadata;
  height?: number;
}) {
  const container = useRef<HTMLDivElement>(null);
  const instance = useRef<ReturnType<typeof init> | null>(null);
  const [selected, setSelected] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (
      !container.current ||
      !labels.length ||
      !series.length ||
      series.some(s => s.values.length !== labels.length)
    )
      return;
    const chart = init(container.current);
    instance.current = chart;
    chart.on("legendselectchanged", (event: unknown) => {
      const selection = (event as { selected?: Record<string, boolean> }).selected;
      if (selection) setSelected(selection);
    });
    chart.setOption({
      animation: false,
      color: ["#c9aa7d", "#69c5ad", "#a8b0bd"],
      textStyle: { color: "#f4f1ea", fontSize: 14 },
      aria: { enabled: true, decal: { show: true } },
      grid: { left: 72, right: 24, bottom: kind === "time" ? 84 : 50, top: 60 },
      legend: { top: 4, textStyle: { color: "#f4f1ea" } },
      tooltip: {
        trigger: "axis",
        renderMode: "richText",
        valueFormatter: (v: number) => `${number(v)} ${metadata.unit}`,
      },
      xAxis: { type: "category", data: labels, axisLabel: { color: "#a8b0bd" } },
      yAxis: {
        type: "value",
        name: metadata.unit,
        axisLabel: { color: "#a8b0bd" },
        splitLine: { lineStyle: { color: "#303946" } },
      },
      dataZoom:
        kind === "time"
          ? [{ type: "slider", bottom: 12, textStyle: { color: "#a8b0bd" } }]
          : [],
      series: series.map(s => ({
        name: s.name,
        type: kind === "bar" ? "bar" : "line",
        data: s.values,
        connectNulls: false,
        showSymbol: true,
        lineStyle: {
          type: s.name.toLowerCase().includes("pronóstico") ? "dashed" : "solid",
        },
      })),
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(container.current);
    return () => {
      observer.disconnect();
      chart.dispose();
      instance.current = null;
    };
  }, [kind, labels, series, metadata]);

  useEffect(() => {
    instance.current?.setOption({ legend: { selected } });
  }, [selected, series]);

  if (!labels.length || !series.length)
    return (
      <State
        kind="empty"
        title="Sin datos para representar"
        description="La fuente no contiene observaciones para esta selección."
      />
    );
  if (series.some(s => s.values.length !== labels.length))
    return (
      <State
        kind="error"
        title="Serie incompatible"
        description="Las fechas o categorías no coinciden con los valores."
      />
    );

  return (
    <section className="panel space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="m-0">{title}</h2>
        <span className="text-xs uppercase tracking-wider text-muted">
          Unidad: {metadata.unit}
          {metadata.provisional ? " · Provisional" : ""}
        </span>
      </div>
      {subtitle && <p className="text-sm text-muted m-0">{subtitle}</p>}

      <div
        ref={container}
        style={{ width: "100%", height }}
        role="img"
        aria-label={`${title}. Los valores están disponibles en la tabla alternativa.`}
      />

      <TechnicalDetails summary="Tabla de valores, filtro de series y procedencia">
        {series.length > 1 && (
          <fieldset className="flex flex-wrap gap-4 pb-2">
            <legend className="text-xs uppercase tracking-wider text-muted mb-1">
              Comparar series visibles
            </legend>
            {series.map(s => (
              <label key={s.name} className="inline-flex gap-2 items-center text-sm">
                <input
                  type="checkbox"
                  checked={selected[s.name] !== false}
                  onChange={event =>
                    setSelected(previous => ({ ...previous, [s.name]: event.target.checked }))
                  }
                />
                {s.name}
              </label>
            ))}
          </fieldset>
        )}
        <div className="chart-table">
          <table>
            <caption>
              {title} · {metadata.unit}
            </caption>
            <thead>
              <tr>
                <th scope="col">{kind === "time" ? "Fecha" : "Categoría"}</th>
                {series.map(s => (
                  <th key={s.name} scope="col">
                    {s.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {labels.map((label, i) => (
                <tr key={`${label}-${i}`}>
                  <th scope="row">{label}</th>
                  {series.map(s => (
                    <td key={s.name}>
                      {s.values[i] === null ? "Sin observación" : number(s.values[i]!)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Provenance metadata={metadata} defaultOpen />
      </TechnicalDetails>
    </section>
  );
}

"use client";
import { useEffect, useRef, useState } from "react";
import { init, use as registerCharts } from "echarts/core";
import { BarChart, LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent, LegendComponent, DataZoomComponent, AriaComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { ScientificMetadata } from "@/lib/api";
import { number } from "@/lib/format";
import { State } from "./state";
import { Provenance } from "./science";
registerCharts([BarChart, LineChart, GridComponent, TooltipComponent, LegendComponent, DataZoomComponent, AriaComponent, CanvasRenderer]);
export type ChartSeries = { name: string; values: (number | null)[] };
export function ScientificChart({ title, kind, labels, series, metadata }: { title: string; kind: "line" | "bar" | "time"; labels: string[]; series: ChartSeries[]; metadata: ScientificMetadata }) {
  const container = useRef<HTMLDivElement>(null);
  const instance = useRef<ReturnType<typeof init> | null>(null);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  useEffect(() => {
    if (!container.current || !labels.length || !series.length || series.some(s => s.values.length !== labels.length)) return;
    const chart = init(container.current);
    instance.current = chart;
    chart.on("legendselectchanged", (event: unknown) => {
      const selection = (event as { selected?: Record<string, boolean> }).selected;
      if (selection) setSelected(selection);
    });
    chart.setOption({ animation: false, color: ["#c9aa7d", "#69c5ad", "#a8b0bd"], textStyle: { color: "#f4f1ea", fontSize: 14 }, aria: { enabled: true, decal: { show: true } }, grid: { left: 70, right: 24, bottom: kind === "time" ? 90 : 55, top: 70 }, legend: { top: 0, textStyle: { color: "#f4f1ea" } }, tooltip: { trigger: "axis", renderMode: "richText", valueFormatter: (v: number) => `${number(v)} ${metadata.unit}` }, xAxis: { type: "category", data: labels, axisLabel: { color: "#a8b0bd" } }, yAxis: { type: "value", name: metadata.unit, axisLabel: { color: "#a8b0bd" }, splitLine: { lineStyle: { color: "#303946" } } }, dataZoom: kind === "time" ? [{ type: "slider", bottom: 15, textStyle: { color: "#a8b0bd" } }] : [], series: series.map(s => ({ name: s.name, type: kind === "bar" ? "bar" : "line", data: s.values, connectNulls: false, showSymbol: true, lineStyle: { type: s.name.toLowerCase().includes("pronóstico") ? "dashed" : "solid" } })) });
    const observer = new ResizeObserver(() => chart.resize()); observer.observe(container.current);
    return () => { observer.disconnect(); chart.dispose(); instance.current = null; };
  }, [kind, labels, series, metadata]);
  useEffect(() => { instance.current?.setOption({ legend: { selected } }); }, [selected, series]);
  if (!labels.length || !series.length) return <State kind="empty" title="Sin datos para representar" description="La fuente no contiene observaciones para esta selección." />;
  if (series.some(s => s.values.length !== labels.length)) return <State kind="error" title="Serie incompatible" description="Las fechas o categorías no coinciden con los valores." />;
  return <section className="panel"><h2>{title}</h2><p className="metadata">{metadata.unit} · {metadata.partition.replaceAll("_", " ")} · {metadata.source}</p><fieldset className="flex flex-wrap gap-4 mb-3"><legend className="text-sm text-muted">Comparar series visibles</legend>{series.map(s => <label key={s.name} className="inline-flex gap-2 items-center"><input type="checkbox" checked={selected[s.name] !== false} onChange={event => setSelected(previous => ({ ...previous, [s.name]: event.target.checked }))} />{s.name}</label>)}</fieldset><div ref={container} style={{ width: "100%", height: 360 }} role="img" aria-label={`${title}. Los valores están disponibles en la tabla alternativa.`} /><details><summary>Consultar valores y seleccionar series mediante la leyenda del gráfico</summary><div className="chart-table"><table><caption>{title} · {metadata.unit}</caption><thead><tr><th scope="col">{kind === "time" ? "Fecha" : "Categoría"}</th>{series.map(s => <th key={s.name} scope="col">{s.name}</th>)}</tr></thead><tbody>{labels.map((label,i) => <tr key={`${label}-${i}`}><th scope="row">{label}</th>{series.map(s => <td key={s.name}>{s.values[i] === null ? "Sin observación" : number(s.values[i]!)}</td>)}</tr>)}</tbody></table></div></details><Provenance metadata={metadata} /></section>;
}

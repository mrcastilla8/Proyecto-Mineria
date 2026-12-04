"use client";

import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { api } from "@/lib/api";
import { number } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import { Panel } from "@/components/shared/primitives";
import { Provenance } from "@/components/shared/science";
import { State } from "@/components/shared/state";

const ScientificChart = dynamic(
  () => import("@/components/shared/scientific-chart").then(module => module.ScientificChart),
  { ssr: false },
);
const models = ["K-Means", "PAM"];
const measures = ["Silueta", "ARI entre inicializaciones", "ARI entre remuestreos"];
const variants = ["Sin transformación", "Tope p99", "Solo R y F"];
const loadEvaluation = (signal: AbortSignal) => api.md1.evaluation({ signal });

export function Evaluation() {
  const response = useQuery(loadEvaluation);
  const [measure, setMeasure] = useState("Silueta");
  const [showChart, setShowChart] = useState(false);
  const section = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!section.current) return;
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        setShowChart(true);
        observer.disconnect();
      }
    });
    observer.observe(section.current);
    return () => observer.disconnect();
  }, [response.status]);

  if (response.status !== "ready") {
    return <State kind={response.status}
      title={response.status === "loading" ? "Cargando evaluación" : "Evaluación no disponible"}
      description={response.status === "loading" ? "Consultando las métricas congeladas de MD1." : response.error.message}
    />;
  }

  const { data, metadata } = response.data;
  const value = (model: string, name: string, partition: "test" | "validacion") =>
    data.metrics.find(metric => metric.metadata.model === model && metric.name === name && metric.metadata.partition === partition);
  const metric = value("K-Means", measure, "test");
  const sensitivity = value("K-Means", "ARI frente a RFM principal · " + variants[0], "validacion");

  return <div ref={section} className="space-y-4">
    <Panel title="K-Means y PAM · test retenido">
      <p className="mb-3 text-muted">{data.notes[0]}</p>
      <div className="chart-table"><table aria-label="Métricas de test retenido">
        <thead><tr><th scope="col">Métrica</th>{models.map(model => <th scope="col" key={model}>{model}</th>)}</tr></thead>
        <tbody>{measures.map(name => <tr key={name}>
          <th scope="row">{name}</th>
          {models.map(model => <td key={model}>{formatValue(value(model, name, "test")?.value)}</td>)}
        </tr>)}</tbody>
      </table></div>
      <label className="mt-4 block text-sm text-muted">
        Métrica del gráfico
        <select className="ml-2 max-w-full rounded border border-border bg-elevated p-2 text-foreground"
          value={measure} onChange={event => setMeasure(event.target.value)}>
          {measures.map(name => <option key={name}>{name}</option>)}
        </select>
      </label>
    </Panel>
    {showChart && metric && <ScientificChart key={measure} title={measure + " por modelo"} kind="bar" labels={models}
      series={[{ name: measure, values: models.map(model => value(model, measure, "test")?.value ?? null) }]}
      metadata={{ ...metric.metadata, model: "K-Means y PAM" }} />}
    <Panel title="Sensibilidad de la preparación">
      <p className="mb-3 text-muted">{data.notes[1]}</p>
      <div className="chart-table"><table aria-label="ARI frente a RFM principal">
        <thead><tr><th scope="col">Preparación</th>{models.map(model => <th scope="col" key={model}>{model}</th>)}</tr></thead>
        <tbody>{variants.map(variant => <tr key={variant}>
          <th scope="row">{variant}</th>
          {models.map(model => <td key={model}>{formatValue(value(model, "ARI frente a RFM principal · " + variant, "validacion")?.value)}</td>)}
        </tr>)}</tbody>
      </table></div>
      {sensitivity && <p className="metadata mt-3">ARI · Validación · {sensitivity.metadata.source}</p>}
    </Panel>
    <details className="text-sm text-muted">
      <summary>Decisión y fuente</summary>
      <p className="mt-2">{data.notes[2]}</p>
      <Provenance metadata={metadata} />
    </details>
  </div>;
}

function formatValue(value?: number) {
  return value === undefined ? "Sin observación" : number(value, 6);
}

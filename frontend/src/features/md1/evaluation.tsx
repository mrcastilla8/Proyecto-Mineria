"use client";

import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import type { api } from "@/lib/api";
import { Panel } from "@/components/shared/primitives";
import { Provenance, TechnicalDetails } from "@/components/shared/science";
import { ExactValue } from "./exact-value";

const ScientificChart = dynamic(
  () => import("@/components/shared/scientific-chart").then(module => module.ScientificChart),
  { ssr: false },
);
const models = ["K-Means", "PAM"];
const measures = ["Silueta", "ARI entre inicializaciones", "ARI entre remuestreos"];
const variants = ["F y M sin logaritmo", "Tope p99 en F y M", "Solo R y F"];
const sensitivityMeasures = [
  "ARI frente a RFM principal", "ARI mediano entre inicios", "Rango intercuartílico del ARI",
  "Silueta en el espacio de la variante", "Silueta en el espacio RFM principal",
];

export function Evaluation({ response }: { response: Awaited<ReturnType<typeof api.md1.evaluation>> }) {
  const [measure, setMeasure] = useState("Silueta");
  const [sensitivityMeasure, setSensitivityMeasure] = useState(sensitivityMeasures[0]);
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
  }, []);

  const { data, metadata } = response;
  const value = (model: string, name: string, partition: "test" | "validacion") =>
    data.metrics.find(metric => metric.metadata.model === model && metric.name === name && metric.metadata.partition === partition);
  const metric = value("K-Means", measure, "test");
  const sensitivity = value("K-Means", sensitivityMeasure + " · " + variants[0], "validacion");

  return <div ref={section} className="space-y-4">
    <Panel title="K-Means y PAM · test retenido">
      <p className="mb-3 text-muted">{data.notes[0]}</p>
      <p className="mb-3 text-sm">{data.notes[2]}</p>
      <div className="chart-table"><table aria-label="Métricas de test retenido">
        <thead><tr><th scope="col">Métrica</th>{models.map(model => <th scope="col" key={model}>{model}</th>)}</tr></thead>
        <tbody>{measures.map(name => <tr key={name}>
          <th scope="row">{name}</th>
          {models.map(model => <td key={model}>{formatValue(value(model, name, "test")?.value)}</td>)}
        </tr>)}</tbody>
      </table></div>
      <p className="metadata mt-2">Pulsa una cifra subrayada para ver su valor completo. Fuente · {metric?.metadata.source}</p>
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
    <TechnicalDetails summary="Ver pruebas de sensibilidad de la preparación y fuente">
      <div className="space-y-4">
        <Panel title="Sensibilidad de la preparación">
          <p className="mb-3 text-muted">{data.notes[1]}</p>
          <label className="mb-3 block text-sm text-muted">Métrica de sensibilidad
            <select className="ml-2 max-w-full rounded border border-border bg-elevated p-2 text-foreground"
              value={sensitivityMeasure} onChange={event => setSensitivityMeasure(event.target.value)}>
              {sensitivityMeasures.map(name => <option key={name}>{name}</option>)}
            </select>
          </label>
          <div className="chart-table"><table aria-label={sensitivityMeasure}>
            <thead><tr><th scope="col">Preparación</th>{models.map(model => <th scope="col" key={model}>{model}</th>)}</tr></thead>
            <tbody>{variants.map(variant => <tr key={variant}>
              <th scope="row">{variant}</th>
              {models.map(model => <td key={model}>{formatValue(value(model, sensitivityMeasure + " · " + variant, "validacion")?.value)}</td>)}
            </tr>)}</tbody>
          </table></div>
          {sensitivity && <div className="metadata mt-3">
            <p>{sensitivity.metadata.unit} · {sensitivity.metadata.source}</p>
            {sensitivity.metadata.limitations.map(note => <p key={note}>{note}</p>)}
          </div>}
        </Panel>
        <Provenance metadata={metadata} defaultOpen />
      </div>
    </TechnicalDetails>
  </div>;
}

function formatValue(value?: number) {
  return value === undefined ? "Sin observación" : <ExactValue value={value} />;
}

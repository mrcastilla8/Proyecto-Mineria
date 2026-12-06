"use client";

import dynamic from "next/dynamic";
import { useCallback, useState } from "react";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/shared/primitives";
import { Provenance, TechnicalDetails } from "@/components/shared/science";
import { State } from "@/components/shared/state";
import { api } from "@/lib/api";
import { number } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import { groupEvaluationMetrics, parseMetricLabel } from "../md4-helpers";

const ScientificChart = dynamic(
  () => import("@/components/shared/scientific-chart").then(mod => mod.ScientificChart),
  {
    ssr: false,
    loading: () => (
      <div className="panel" aria-busy="true">
        <p className="text-sm text-muted">Cargando gráfico comparativo…</p>
      </div>
    ),
  }
);

export function EvaluationPanel() {
  const [reloadKey, setReloadKey] = useState(0);
  const loadEvaluation = useCallback(
    (signal: AbortSignal) => {
      void reloadKey;
      return api.md4.evaluation({ signal });
    },
    [reloadKey]
  );
  const query = useQuery(loadEvaluation);

  if (query.status !== "ready") {
    if (query.status === "loading") {
      return (
        <div className="grid gap-4" aria-busy="true" aria-label="Cargando evaluación MD4">
          <div className="panel h-32 animate-pulse" />
          <div className="panel h-64 animate-pulse" />
        </div>
      );
    }

    if (query.status === "unavailable") {
      return (
        <State
          kind="unavailable"
          title="Evaluación MD4 no disponible"
          description={query.error.message}
        />
      );
    }

    return (
      <State
        kind="error"
        title="No se pudo cargar la evaluación MD4"
        description={query.error.message}
        action={
          <Button type="button" onClick={() => setReloadKey(k => k + 1)}>
            Reintentar
          </Button>
        }
      />
    );
  }

  const { data: evaluation, metadata } = query.data;
  if (evaluation.metrics.length === 0) {
    return (
      <State
        kind="empty"
        title="Sin métricas de evaluación registradas"
        description="El archivo de evidencias MD4 no contiene métricas comparativas para mostrar."
      />
    );
  }

  const chartGroups = groupEvaluationMetrics(evaluation, metadata);

  // Extraer coincidencia de tipo en Top-5 (TCTipo@5) desde la respuesta real del API
  const modelOrder = ["SBERT", "LSA", "TF-IDF"] as const;
  const typeMatchValues = modelOrder.map(m => {
    const found = evaluation.metrics.find(item => {
      const parsed = parseMetricLabel(item);
      return parsed.model === m && parsed.metricName.includes("TCTipo@5");
    });
    return found ? Number((found.value * 100).toFixed(1)) : null;
  });
  const hasTypeMatch = typeMatchValues.every((v): v is number => v !== null);

  return (
    <div className="grid gap-6">
      <Panel title="Comparación de coincidencia de tipo en Top-5 (muestra de 150 artículos)">
        {hasTypeMatch ? (
          <p className="text-sm text-foreground mb-2">
            <strong>SBERT</strong> obtuvo la mayor coincidencia de tipo de prenda en la muestra evaluada
            (<strong>{typeMatchValues[0]} %</strong> frente a <strong>{typeMatchValues[1]} %</strong> con LSA y{" "}
            <strong>{typeMatchValues[2]} %</strong> con TF-IDF).
          </p>
        ) : (
          <p className="text-sm text-muted mb-2">
            Comparación de coincidencia de tipo de prenda en Top-5 sobre la muestra evaluada.
          </p>
        )}
        <p className="text-xs text-muted m-0">
          Proporciones medidas sobre una muestra de 150 artículos; no representan porcentajes de precisión general ni preferencia humana. Determinados indicadores de esta evaluación son provisionales.
        </p>
      </Panel>

      {hasTypeMatch && (
        <ScientificChart
          title="Coincidencia de tipo en Top-5 por modelo"
          subtitle="Proporción de vecinos que comparten el mismo tipo de prenda (n=150 artículos)"
          kind="bar"
          labels={["SBERT (usado en la demo)", "LSA", "TF-IDF"]}
          series={[
            {
              name: "Coincidencia de tipo (%)",
              values: typeMatchValues,
            },
          ]}
          metadata={{
            ...metadata,
            unit: "% en muestra (n=150)",
            provisional: true,
          }}
        />
      )}

      <TechnicalDetails summary="Ver métricas completas y fuentes">
        <div className="grid gap-6">
          <Panel title="Tabla completa de evaluación automática">
            <div className="chart-table">
              <table>
                <caption>Métricas verificadas de recuperación top-5 por modelo</caption>
                <thead>
                  <tr>
                    <th scope="col">Modelo</th>
                    <th scope="col">Métrica</th>
                    <th scope="col">Valor</th>
                    <th scope="col">Unidad</th>
                    <th scope="col">Muestra (n)</th>
                    <th scope="col">Partición</th>
                    <th scope="col">Fuente</th>
                  </tr>
                </thead>
                <tbody>
                  {evaluation.metrics.map(item => {
                    const { model, metricName } = parseMetricLabel(item);
                    return (
                      <tr key={`${item.name}-${item.metadata.partition}-${item.metadata.unit}`}>
                        <th scope="row">{model}</th>
                        <td>
                          {metricName}
                          {item.metadata.provisional && (
                            <span className="ml-2 text-xs text-warning">(provisional)</span>
                          )}
                        </td>
                        <td>{number(item.value, 4)}</td>
                        <td>{item.metadata.unit}</td>
                        <td>
                          {item.metadata.sample_size !== null
                            ? number(item.metadata.sample_size, 0)
                            : "No reportado"}
                        </td>
                        <td>{item.metadata.partition.replaceAll("_", " ")}</td>
                        <td>{item.metadata.source}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Panel>

          <div className="grid gap-6 lg:grid-cols-2">
            {chartGroups.map(group => (
              <ScientificChart
                key={group.key}
                title={group.title}
                kind="bar"
                labels={group.labels}
                series={group.series}
                metadata={group.metadata}
              />
            ))}
          </div>

          <Panel title="Definiciones, alcance y limitaciones metodológicas">
            {evaluation.notes.length > 0 && (
              <ul className="grid gap-2 pl-5 mb-4 text-sm text-foreground">
                {evaluation.notes.map(note => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            )}
            <Provenance metadata={metadata} defaultOpen />
          </Panel>
        </div>
      </TechnicalDetails>
    </div>
  );
}

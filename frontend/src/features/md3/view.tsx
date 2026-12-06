"use client";

import { useCallback, useMemo, useState } from "react";
import { EvaluationTabs } from "@/components/shared/evaluation";
import { Panel } from "@/components/shared/primitives";
import { Metric, Provenance, TechnicalDetails } from "@/components/shared/science";
import { ScientificChart } from "@/components/shared/scientific-chart";
import { State } from "@/components/shared/state";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { isoDate, number } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import {
  CUTOFF_ISO,
  RANGE_OPTIONS,
  TEST_EVALUATION_SERIES_NAMES,
  VAL_EVALUATION_SERIES_NAMES,
  buildDemoChartData,
  buildEvaluationChartData,
  extractComparisonRows,
  metricValue,
  type ComparisonRow,
  type HistoryRangeKey,
} from "./md3-utils";

function ComparisonTable({
  caption,
  rows,
}: {
  caption: string;
  rows: ComparisonRow[];
}) {
  return (
    <div className="chart-table">
      <table>
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Modelo</th>
            <th scope="col">Partición</th>
            <th scope="col">MAE</th>
            <th scope="col">RMSE</th>
            <th scope="col">Sesgo</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.partition}-${row.model}`}>
              <th scope="row">
                {row.model}
                {row.selected ? " (seleccionado)" : ""}
              </th>
              <td>{row.partition.replaceAll("_", " ")}</td>
              <td>{number(row.mae, 3)}</td>
              <td>{row.rmse !== null ? number(row.rmse, 3) : "—"}</td>
              <td>{row.sesgo !== null ? number(row.sesgo, 3) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Md3View() {
  const [rangeKey, setRangeKey] = useState<HistoryRangeKey>("180d");
  const [retryToken, setRetryToken] = useState(0);
  const [cachedSeries, setCachedSeries] = useState<Awaited<
    ReturnType<typeof api.md3.series>
  > | null>(null);

  const selectedRange = useMemo(
    () => RANGE_OPTIONS.find((item) => item.key === rangeKey) ?? RANGE_OPTIONS[1],
    [rangeKey],
  );

  const loadSeries = useCallback(
    async (signal: AbortSignal) => {
      void retryToken;
      const result = await api.md3.series(
        selectedRange.start
          ? { start: selectedRange.start, end: CUTOFF_ISO }
          : { end: CUTOFF_ISO },
        { signal },
      );
      if (!signal.aborted) setCachedSeries(result);
      return result;
    },
    [selectedRange, retryToken],
  );

  const loadForecast = useCallback(
    (signal: AbortSignal) => {
      void retryToken;
      return api.md3.forecast({ horizon: 7 }, { signal });
    },
    [retryToken],
  );

  const loadEvaluation = useCallback(
    (signal: AbortSignal) => {
      void retryToken;
      return api.md3.evaluation({ signal });
    },
    [retryToken],
  );

  const seriesQuery = useQuery(loadSeries);
  const forecastQuery = useQuery(loadForecast);
  const evaluationQuery = useQuery(loadEvaluation);

  const activeSeries =
    seriesQuery.status === "ready" ? seriesQuery.data : cachedSeries;
  const isUpdatingSeries =
    seriesQuery.status === "loading" && cachedSeries !== null;

  const demoChart = useMemo(() => {
    if (!activeSeries || forecastQuery.status !== "ready") {
      return null;
    }
    return buildDemoChartData(activeSeries.data, forecastQuery.data.data);
  }, [activeSeries, forecastQuery]);

  const demoMetadata = useMemo(() => {
    if (!activeSeries || forecastQuery.status !== "ready") {
      return null;
    }
    return {
      model: `${activeSeries.metadata.model} + ${forecastQuery.data.metadata.model}`,
      artifact_version: forecastQuery.data.metadata.artifact_version,
      source: "hm-md3-serie-diaria-y-sarima-refit",
      sha256: forecastQuery.data.metadata.sha256,
      unit: forecastQuery.data.metadata.unit,
      period_start: activeSeries.metadata.period_start,
      period_end: forecastQuery.data.metadata.period_end,
      partition: "no_aplica" as const,
      sample_size: null,
      limitations: [
        `Histórico observado (partición desarrollo, hasta ${CUTOFF_ISO}, n=${activeSeries.data.length}).`,
        `Pronóstico puntual a 7 días (partición test retrospectivo, 2020-06-04 a 2020-06-10, n=${forecastQuery.data.data.length}).`,
        "Las particiones y procedencias completas de ambas series se detallan por separado debajo del gráfico.",
      ],
      provisional: false,
    };
  }, [activeSeries, forecastQuery]);

  const valChart = useMemo(() => {
    if (evaluationQuery.status !== "ready") return null;
    return buildEvaluationChartData(
      evaluationQuery.data.data.series ?? [],
      [...VAL_EVALUATION_SERIES_NAMES],
      {
        validacion_sarima_observado: "Observado (validación)",
        validacion_sarima_pronosticado: "Pronóstico SARIMA (15 orígenes)",
      },
    );
  }, [evaluationQuery]);

  const testChart = useMemo(() => {
    if (evaluationQuery.status !== "ready") return null;
    return buildEvaluationChartData(
      evaluationQuery.data.data.series ?? [],
      [...TEST_EVALUATION_SERIES_NAMES],
      {
        test_retrospectivo_sarima_observado: "Observado (test retrospectivo)",
        test_retrospectivo_sarima_pronosticado: "Pronóstico SARIMA",
        test_retrospectivo_naive_pronosticado: "Pronóstico Naive",
      },
    );
  }, [evaluationQuery]);

  const residualChart = useMemo(() => {
    if (evaluationQuery.status !== "ready") return null;
    return buildEvaluationChartData(
      evaluationQuery.data.data.series ?? [],
      ["test_retrospectivo_sarima_residuo"],
      {
        test_retrospectivo_sarima_residuo:
          "Residuo SARIMA (observado − pronosticado)",
      },
    );
  }, [evaluationQuery]);

  const header = (
    <>
      <p className="eyebrow">Fashion intelligence / 03</p>
      <h1>Pronóstico histórico de volumen diario (MD3)</h1>
      <p className="intro">
        ¿Qué pronóstico histórico realiza SARIMA(1,0,1)(0,1,1,7) sobre el
        recuento diario de registros y cómo se evaluó frente a Naive y ETS?
      </p>
      <div className="section-rule">
        <span>Corte de entrenamiento fijo: {isoDate(CUTOFF_ISO)}</span>
        <span>Horizonte congelado: 7 días históricos (2020)</span>
      </div>
    </>
  );

  if (
    seriesQuery.status === "unavailable" ||
    forecastQuery.status === "unavailable" ||
    evaluationQuery.status === "unavailable"
  ) {
    return (
      <section>
        {header}
        <State
          kind="unavailable"
          title="Módulo MD3 no disponible"
          description="Los artefactos verificados de MD3 no están habilitados en este entorno. No se generan pronósticos ficticios."
        />
      </section>
    );
  }

  if (
    seriesQuery.status === "error" ||
    forecastQuery.status === "error" ||
    evaluationQuery.status === "error"
  ) {
    const firstError =
      seriesQuery.status === "error"
        ? seriesQuery.error
        : forecastQuery.status === "error"
          ? forecastQuery.error
          : evaluationQuery.status === "error"
            ? evaluationQuery.error
            : null;
    return (
      <section>
        {header}
        <State
          kind="error"
          title="No se pudo cargar MD3"
          description={firstError?.message ?? "Error al consultar la API local."}
          action={
            <Button
              type="button"
              onClick={() => setRetryToken((prev) => prev + 1)}
            >
              Reintentar consulta
            </Button>
          }
        />
      </section>
    );
  }

  if (
    !activeSeries ||
    forecastQuery.status !== "ready" ||
    evaluationQuery.status !== "ready" ||
    !demoChart ||
    !demoMetadata
  ) {
    return (
      <section>
        {header}
        <State
          kind="loading"
          title="Cargando serie histórica y pronóstico SARIMA"
          description="Consultando el histórico admisible hasta el 03/06/2020, el refit persistido y las evidencias de evaluación."
        />
      </section>
    );
  }

  const evalData = evaluationQuery.data.data;
  const valSarimaMae = metricValue(evalData.metrics, "validacion_sarima_mae");
  const valNaiveMae = metricValue(evalData.metrics, "validacion_naive_mae");
  const valEtsMae = metricValue(evalData.metrics, "validacion_ets_mae");

  const testSarimaMae = metricValue(
    evalData.metrics,
    "test_retrospectivo_sarima_mae",
  );
  const testSarimaRmse = metricValue(
    evalData.metrics,
    "test_retrospectivo_sarima_rmse",
  );
  const testSarimaSesgo = metricValue(
    evalData.metrics,
    "test_retrospectivo_sarima_sesgo",
  );

  const valRows = extractComparisonRows(evalData.metrics, "validacion");
  const testRows = extractComparisonRows(evalData.metrics, "test_retrospectivo");
  const ljungBoxLags = [7, 14, 21];

  const demonstration = (
    <div className="grid gap-6">
        <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
          <div className="grid gap-4">
            <Panel title="Ventana visible del histórico admisible">
              <div
                className="flex flex-wrap gap-2"
                role="group"
                aria-label="Seleccionar ventana del histórico admisible"
              >
                {RANGE_OPTIONS.map((option) => (
                  <Button
                    key={option.key}
                    type="button"
                    variant={rangeKey === option.key ? "default" : "outline"}
                    aria-pressed={rangeKey === option.key}
                    onClick={() => setRangeKey(option.key)}
                  >
                    {option.label}
                  </Button>
                ))}
              </div>
              <p className="metadata mt-3 mb-0">
                Solo ajusta el rango visual del histórico previo al corte; el
                origen de entrenamiento ({isoDate(CUTOFF_ISO)}) permanece fijo.
              </p>
              {isUpdatingSeries && (
                <p className="metadata mt-2 mb-0" role="status" aria-live="polite">
                  Actualizando ventana histórica...
                </p>
              )}
            </Panel>

            <ScientificChart
              title="Recuento diario histórico y pronóstico SARIMA a 7 días"
              kind="time"
              labels={demoChart.labels}
              series={demoChart.series}
              metadata={demoMetadata}
              height={420}
            />
          </div>

          <div className="grid gap-4 content-start">
            <Panel title="Pronóstico puntual (7 días)">
              <p className="rounded border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-foreground mb-4">
                Pronóstico histórico de 2020. No representa una predicción para la actualidad.
              </p>
              <div className="chart-table">
                <table>
                  <caption>
                    Salida de SARIMA desde {isoDate(CUTOFF_ISO)}
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Fecha</th>
                      <th scope="col">Registros pronosticados</th>
                    </tr>
                  </thead>
                  <tbody>
                    {forecastQuery.data.data.map((pt) => (
                      <tr key={pt.date}>
                        <th scope="row">{isoDate(pt.date)}</th>
                        <td>{number(pt.value, 2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <TechnicalDetails summary="Ver especificación SARIMA y procedencia">
                <dl className="metadata m-0">
                  <dt>Modelo seleccionado</dt>
                  <dd>SARIMA(1,0,1)(0,1,1,7)</dd>
                  <dt>Origen congelado</dt>
                  <dd>{isoDate(CUTOFF_ISO)} (623 días: desarrollo + validación)</dd>
                  <dt>Horizonte</dt>
                  <dd>7 días históricos (04/06/2020 – 10/06/2020)</dd>
                  <dt>Unidad objetivo</dt>
                  <dd>Registros diarios de transacción (no ventas monetarias)</dd>
                  <dt>Baseline de referencia</dt>
                  <dd>Naive (última observación del corte)</dd>
                </dl>
                <Provenance metadata={activeSeries.metadata} defaultOpen />
                <Provenance metadata={forecastQuery.data.metadata} defaultOpen />
              </TechnicalDetails>
            </Panel>
          </div>
        </div>

        <section aria-label="Resumen de selección en validación">
          <h2>Resumen de selección por validación cronológica</h2>
          <div className="grid gap-4 md:grid-cols-3">
            {valSarimaMae && (
              <Metric
                label="MAE validación · SARIMA"
                value={valSarimaMae.value}
                metadata={valSarimaMae.metadata}
              />
            )}
            {valNaiveMae && (
              <Metric
                label="MAE validación · Naive"
                value={valNaiveMae.value}
                metadata={valNaiveMae.metadata}
              />
            )}
            {valEtsMae && (
              <Metric
                label="MAE validación · ETS"
                value={valEtsMae.value}
                metadata={valEtsMae.metadata}
              />
            )}
          </div>
        </section>
      </div>
  );

  const evaluation = (
    <div className="grid gap-6">
        <Panel title="Comparación de errores en validación (SARIMA, Naive y ETS)">
          <p className="text-sm text-muted mt-0 mb-4">
            Error absoluto medio (MAE) en validación cronológica sobre 15 orígenes rodantes (105 predicciones a 7 días). SARIMA obtuvo el menor error.
          </p>
          <div className="grid gap-4 md:grid-cols-3 mb-4">
            {valSarimaMae && (
              <Metric
                label="SARIMA (seleccionado)"
                value={valSarimaMae.value}
                metadata={valSarimaMae.metadata}
              />
            )}
            {valNaiveMae && (
              <Metric
                label="Naive (referencia)"
                value={valNaiveMae.value}
                metadata={valNaiveMae.metadata}
              />
            )}
            {valEtsMae && (
              <Metric
                label="ETS"
                value={valEtsMae.value}
                metadata={valEtsMae.metadata}
              />
            )}
          </div>
          <ComparisonTable
            caption="Ranking de validación (15 orígenes rodantes · n=105)"
            rows={valRows}
          />
        </Panel>

        {valChart && valChart.metadata && (
          <ScientificChart
            title="Validación rodante: observado vs pronosticado (SARIMA)"
            kind="time"
            labels={valChart.labels}
            series={valChart.series}
            metadata={valChart.metadata}
          />
        )}

        <TechnicalDetails summary="Ver test retrospectivo, diagnóstico de residuos (Ljung-Box) y protocolo">
          <div className="grid gap-6">
            <Panel title="Reevaluación en test retrospectivo (descriptivo)">
              <p className="metadata mt-0 mb-4">
                <strong>Test retrospectivo:</strong> esta partición (04/06/2020 –
                16/09/2020, 15 ventanas, n=105) ya había sido inspeccionada antes de
                la revisión v3 del protocolo. No constituye un test independiente
                nuevo ni modifica la selección del modelo.
              </p>
              <div className="grid gap-4 md:grid-cols-3 mb-6">
                {testSarimaMae && (
                  <Metric
                    label="MAE test retrospectivo · SARIMA"
                    value={testSarimaMae.value}
                    metadata={testSarimaMae.metadata}
                  />
                )}
                {testSarimaRmse && (
                  <Metric
                    label="RMSE test retrospectivo · SARIMA"
                    value={testSarimaRmse.value}
                    metadata={testSarimaRmse.metadata}
                  />
                )}
                {testSarimaSesgo && (
                  <Metric
                    label="Sesgo test retrospectivo · SARIMA"
                    value={testSarimaSesgo.value}
                    metadata={testSarimaSesgo.metadata}
                  />
                )}
              </div>
              <ComparisonTable
                caption="Desempeño en test retrospectivo (15 ventanas · n=105)"
                rows={testRows}
              />
            </Panel>

            {testChart && testChart.metadata && (
              <ScientificChart
                title="Test retrospectivo: observado vs SARIMA y Naive"
                kind="time"
                labels={testChart.labels}
                series={testChart.series}
                metadata={testChart.metadata}
              />
            )}

            {residualChart && residualChart.metadata && (
              <ScientificChart
                title="Residuos en test retrospectivo (observado − pronosticado)"
                kind="bar"
                labels={residualChart.labels}
                series={residualChart.series}
                metadata={residualChart.metadata}
              />
            )}

            <Panel title="Diagnóstico de autocorrelación residual (Ljung-Box)">
              <div className="chart-table">
                <table>
                  <caption>
                    Valores-p de Ljung-Box sobre residuos del ajuste (n=623)
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Rezago (días)</th>
                      <th scope="col">SARIMA(1,0,1)(0,1,1,7) p-valor</th>
                      <th scope="col">ETS(N,N) p-valor</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ljungBoxLags.map((lag) => {
                      const sMetric = metricValue(
                        evalData.metrics,
                        `residuos_sarima_ljung_box_pvalue_lag${lag}`,
                      );
                      const eMetric = metricValue(
                        evalData.metrics,
                        `residuos_ets_ljung_box_pvalue_lag${lag}`,
                      );
                      return (
                        <tr key={lag}>
                          <th scope="row">Lag {lag}</th>
                          <td>{sMetric ? number(sMetric.value, 4) : "—"}</td>
                          <td>{eMetric ? number(eMetric.value, 4) : "—"}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Panel>

            <Panel title="Notas metodológicas y procedencia">
              <ul className="metadata list-disc pl-5 grid gap-2">
                {evalData.notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
              <div className="mt-4">
                <Provenance metadata={evaluationQuery.data.metadata} defaultOpen />
              </div>
            </Panel>
          </div>
        </TechnicalDetails>
      </div>
  );

  return (
    <section>
      {header}
      <EvaluationTabs demonstration={demonstration} evaluation={evaluation} />
    </section>
  );
}

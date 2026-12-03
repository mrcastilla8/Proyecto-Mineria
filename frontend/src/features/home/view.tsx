"use client";

import { useCallback } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { useQuery } from "@/lib/use-query";
import { isoDate, number } from "@/lib/format";
import { Panel, Reveal } from "@/components/shared/primitives";
import { Provenance } from "@/components/shared/science";
import { State } from "@/components/shared/state";
import { Button } from "@/components/ui/button";

const OBJECTIVES = [
  {
    id: "md1",
    number: "01",
    href: "/segmentacion",
    title: "MD1 · Segmentación RFM",
    question: "¿A qué segmento corresponde un perfil por recencia, frecuencia y agregado de price?",
    algorithm: "K-Means k=2 (comparador PAM)",
    evidence: "Silhouette 0.502 · ARI remuestreo 0.980 (test n=2,000 perfiles)",
  },
  {
    id: "md2",
    number: "02",
    href: "/asociaciones",
    title: "MD2 · Reglas categóricas",
    question: "¿Qué categorías aparecen juntas en las cestas cliente-día?",
    algorithm: "FP-Growth / Apriori (ruleset congelado de 1,717 reglas)",
    evidence: "20/20 reglas congeladas persistieron en test (1,040,904 cestas)",
  },
  {
    id: "md3",
    number: "03",
    href: "/pronostico",
    title: "MD3 · Pronóstico diario",
    question: "¿Qué pronóstico histórico hace SARIMA sobre el recuento de registros diarios?",
    algorithm: "SARIMA(1,0,1)(0,1,1,7) · refit al 2020-06-03",
    evidence: "MAE validación 7,768.402 registros/día vs Naive 7,969.705 (15 orígenes)",
  },
  {
    id: "md4",
    number: "04",
    href: "/similitud",
    title: "MD4 · Similitud textual",
    question: "¿Qué artículos existentes son textualmente similares a una prenda seleccionada?",
    algorithm: "Sentence-BERT all-MiniLM-L6-v2 (coseno 384 D)",
    evidence: "Cobertura top-5 150/150 · tasa mismo tipo @5 0.660",
  },
] as const;

export default function HomeView() {
  const loadSummary = useCallback((signal: AbortSignal) => api.summary({ signal }), []);
  const loadHealth = useCallback((signal: AbortSignal) => api.health({ signal }), []);
  const summaryState = useQuery(loadSummary);
  const healthState = useQuery(loadHealth);

  const modules = healthState.status === "ready" ? healthState.data.modules : undefined;

  return (
    <Reveal>
      <section className="space-y-8">
        <header>
          <p className="eyebrow">Fashion intelligence / 00</p>
          <h1>H&amp;M Fashion Intelligence</h1>
          <p className="intro">
            Consola local de demostración académica sobre datos históricos preparados de H&amp;M (2018–2020).
            Cada objetivo expone su modelo, evidencia por partición y limitaciones explícitas.
          </p>
        </header>

        <div className="section-rule">
          <span>Contexto del dataset preparado</span>
          <span>Periodo histórico 2018-09-20 — 2020-09-22</span>
        </div>

        {summaryState.status === "loading" && (
          <State
            kind="loading"
            title="Cargando inventario agregado"
            description="Consultando el resumen verificado del dataset preparado."
          />
        )}

        {summaryState.status === "unavailable" && (
          <State
            kind="unavailable"
            title="Resumen inicial no disponible"
            description={summaryState.error.message}
          />
        )}

        {summaryState.status === "error" && (
          <State
            kind="error"
            title="No se pudo cargar el resumen"
            description={summaryState.error.message}
          />
        )}

        {summaryState.status === "ready" && (
          <div className="space-y-4">
            <div className="grid gap-4 md:grid-cols-3">
              <Panel title="Transacciones preparadas">
                <p className="metric-value">{number(summaryState.data.data.records, 0)}</p>
                <p className="text-sm text-muted mt-1">
                  registros cliente-artículo-día · no equivale a ventas monetarias ni ingresos
                </p>
                {summaryState.data.metadata.period_start && summaryState.data.metadata.period_end && (
                  <p className="text-xs text-muted mt-2">
                    {isoDate(summaryState.data.metadata.period_start)} — {isoDate(summaryState.data.metadata.period_end)}
                  </p>
                )}
              </Panel>
              <Panel title="Clientes preparados">
                <p className="metric-value">{number(summaryState.data.data.customers, 0)}</p>
                <p className="text-sm text-muted mt-1">
                  perfiles agregados en cohorte · sin exposición de identificadores individuales
                </p>
              </Panel>
              <Panel title="Artículos en catálogo">
                <p className="metric-value">{number(summaryState.data.data.articles, 0)}</p>
                <p className="text-sm text-muted mt-1">
                  SKUs únicos en 76 categorías <code className="text-foreground">product_type_name</code>
                </p>
              </Panel>
            </div>
            <Provenance metadata={summaryState.data.metadata} />
          </div>
        )}

        <div className="section-rule">
          <span>Objetivos de minería de datos</span>
          <span>Cuatro módulos independientes · sin puntuación global</span>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          {OBJECTIVES.map((item) => {
            const status = modules?.[item.id];
            return (
              <Panel key={item.id}>
                <div className="flex items-start justify-between gap-3 mb-2">
                  <span className="eyebrow m-0">{item.number}</span>
                  {status && (
                    <span
                      className={`text-xs px-2 py-0.5 rounded border ${
                        status.available
                          ? "border-success/50 text-success"
                          : "border-border text-muted"
                      }`}
                    >
                      {status.available ? "Disponible" : "Pendiente"}
                    </span>
                  )}
                </div>
                <h2>{item.title}</h2>
                <p className="text-sm text-muted mb-3">{item.question}</p>
                <dl className="metadata text-sm space-y-1 mb-4">
                  <div>
                    <dt className="inline font-medium">Modelo: </dt>
                    <dd className="inline">{item.algorithm}</dd>
                  </div>
                  <div>
                    <dt className="inline font-medium">Evidencia: </dt>
                    <dd className="inline">{item.evidence}</dd>
                  </div>
                </dl>
                <Button asChild variant="outline">
                  <Link href={item.href}>
                    Abrir {item.id.toUpperCase()}
                    <ArrowRight size={16} aria-hidden />
                  </Link>
                </Button>
              </Panel>
            );
          })}
        </div>
      </section>
    </Reveal>
  );
}

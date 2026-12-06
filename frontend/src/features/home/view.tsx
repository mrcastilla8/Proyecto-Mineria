"use client";

import { useCallback } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { useQuery } from "@/lib/use-query";
import { isoDate, number } from "@/lib/format";
import { Panel } from "@/components/shared/primitives";
import { Provenance } from "@/components/shared/science";
import { State } from "@/components/shared/state";
import { Button } from "@/components/ui/button";

const OBJECTIVES = [
  {
    id: "md1",
    number: "01",
    href: "/segmentacion",
    title: "Segmentación de clientes",
    question: "¿Qué tipos de clientes identificamos?",
    summary: "Agrupa perfiles históricos según recencia, frecuencia y valor acumulado.",
  },
  {
    id: "md2",
    number: "02",
    href: "/asociaciones",
    title: "Reglas de asociación",
    question: "¿Qué categorías de ropa aparecen juntas?",
    summary: "Descubre qué prendas suelen comprarse en la misma cesta diaria.",
  },
  {
    id: "md3",
    number: "03",
    href: "/pronostico",
    title: "Pronóstico de actividad histórica",
    question: "¿Cómo evolucionó el volumen de registros?",
    summary: "Explora la serie diaria histórica y la proyección de siete días de 2020.",
  },
  {
    id: "md4",
    number: "04",
    href: "/similitud",
    title: "Similitud entre prendas",
    question: "¿Qué prendas se parecen según sus descripciones?",
    summary: "Compara descripciones textuales con SBERT para hallar los cinco artículos más cercanos.",
  },
] as const;

export default function HomeView() {
  const loadSummary = useCallback((signal: AbortSignal) => api.summary({ signal }), []);
  const loadHealth = useCallback((signal: AbortSignal) => api.health({ signal }), []);
  const summaryState = useQuery(loadSummary);
  const healthState = useQuery(loadHealth);

  const modules = healthState.status === "ready" ? healthState.data.modules : undefined;

  return (
      <section className="space-y-8">
        <header>
          <p className="eyebrow">Fashion intelligence / 00</p>
          <h1>H&amp;M Fashion Intelligence</h1>
          <p className="intro">
            Explora patrones reales del catálogo y las transacciones históricas de H&amp;M (2018–2020):
            tipos de clientes, categorías que aparecen juntas, evolución histórica de registros y prendas con descripciones similares.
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
                  artículos únicos (<code className="text-foreground">article_id</code>) en el catálogo preparado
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
                <p className="text-base text-foreground font-medium mb-1">{item.question}</p>
                <p className="text-sm text-muted mb-4">{item.summary}</p>
                <Button asChild variant="outline">
                  <Link href={item.href}>
                    Explorar módulo
                    <ArrowRight size={16} aria-hidden />
                  </Link>
                </Button>
              </Panel>
            );
          })}
        </div>
      </section>
  );
}

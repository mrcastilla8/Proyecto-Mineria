"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { number, percentage } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import { EvaluationTabs } from "@/components/shared/evaluation";
import { Field, Panel } from "@/components/shared/primitives";
import { Provenance } from "@/components/shared/science";
import { State } from "@/components/shared/state";
import { Button } from "@/components/ui/button";
import { Evaluation } from "./evaluation";

type RFM = components["schemas"]["RFM"];
type Profile = components["schemas"]["Profile"];
type Draft = Record<keyof RFM, string>;
type Classification = Awaited<ReturnType<typeof api.md1.segment>>;
type Result =
  | { status: "idle" | "loading" }
  | { status: "ready"; classification: Classification }
  | { status: "error" | "unavailable"; message: string };

const fields = [
  { key: "recencia_dias", label: "Recencia (días)", title: "Recencia", unit: "días", step: "any" },
  { key: "frecuencia_registros", label: "Frecuencia (registros)", title: "Frecuencia", unit: "registros", step: "1" },
  { key: "valor_agregado_price", label: "Valor agregado de price", title: "Valor agregado", unit: "price", step: "any" },
] as const;
const loadProfiles = (signal: AbortSignal) => api.md1.profiles({ signal });

function toDraft(rfm?: RFM): Draft {
  return {
    recencia_dias: rfm?.recencia_dias.toString() ?? "",
    frecuencia_registros: rfm?.frecuencia_registros.toString() ?? "",
    valor_agregado_price: rfm?.valor_agregado_price.toString() ?? "",
  };
}

function validate(draft: Draft) {
  const rfm = {
    recencia_dias: Number(draft.recencia_dias),
    frecuencia_registros: Number(draft.frecuencia_registros),
    valor_agregado_price: Number(draft.valor_agregado_price),
  };
  const errors = {
    recencia_dias: draft.recencia_dias && Number.isFinite(rfm.recencia_dias) && rfm.recencia_dias >= 0
      ? undefined : "Ingresa una recencia de cero días o más.",
    frecuencia_registros: Number.isSafeInteger(rfm.frecuencia_registros) && rfm.frecuencia_registros >= 1
      ? undefined : "Ingresa un número entero de registros, como mínimo uno.",
    valor_agregado_price: draft.valor_agregado_price && Number.isFinite(rfm.valor_agregado_price) && rfm.valor_agregado_price >= 0
      ? undefined : "Ingresa un valor agregado de cero o más.",
  };
  return { rfm, errors };
}

function Comparison({ profiles, segment }: { profiles: Profile[]; segment?: number }) {
  const total = profiles.reduce((sum, profile) => sum + profile.count, 0);
  return <section aria-labelledby="md1-comparison" className="mt-4 rounded-md border border-border bg-surface p-5">
    <h2 id="md1-comparison" className="mb-1">Medianas de los segmentos</h2>
    <p className="text-sm text-muted">Test retenido · {number(total, 0)} perfiles · una escala por variable</p>
    <div className="mt-4 grid gap-4 sm:grid-cols-3">
      {fields.map(({ key, title, unit }) => {
        const maximum = Math.max(...profiles.map(profile => profile.medians[key]));
        return <div className="min-w-0 space-y-2" key={key}>
          <h3 className="text-sm text-muted">{title} · {unit}</h3>
          {profiles.map(profile => <div key={profile.segment}>
            <div className="flex flex-wrap justify-between gap-x-2 text-sm">
              <span className={profile.segment === segment ? "font-semibold text-accent" : "text-muted"}>
                Segmento {profile.segment}
                {profile.segment === segment && <span className="sr-only"> asignado</span>}
              </span>
              <span className="tabular-nums" title={String(profile.medians[key])}>{number(profile.medians[key], 6)}</span>
            </div>
            <div aria-hidden="true" className="mt-1 h-1.5 overflow-hidden rounded-full bg-border">
              <div className={profile.segment === 0 ? "h-full bg-accent" : "h-full bg-success"}
                style={{ width: maximum ? 100 * profile.medians[key] / maximum + "%" : "0%" }} />
            </div>
          </div>)}
        </div>;
      })}
    </div>
    <p className="mt-4 text-sm text-muted">
      {profiles.map(profile => "Segmento " + profile.segment + " · " + percentage(profile.count / total)).join(" / ")}
    </p>
  </section>;
}

function Demonstration({ onRetry }: { onRetry: () => void }) {
  const [draft, setDraft] = useState<Draft | null>(null);
  const [result, setResult] = useState<Result>({ status: "idle" });
  const [attempted, setAttempted] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const profiles = useQuery(loadProfiles);
  const form = draft ?? toDraft(profiles.status === "ready" ? profiles.data.data[0]?.medians : undefined);
  const { rfm, errors } = validate(form);

  useEffect(() => () => pending.current?.abort(), []);

  function updateForm(next: Draft) {
    pending.current?.abort();
    setDraft(next);
    setResult({ status: "idle" });
  }

  async function classify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAttempted(true);
    if (Object.values(errors).some(Boolean)) return;
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setResult({ status: "loading" });
    try {
      const classification = await api.md1.segment(rfm, { signal: controller.signal });
      if (!controller.signal.aborted) setResult({ status: "ready", classification });
    } catch (cause) {
      if (controller.signal.aborted) return;
      const error = cause instanceof ApiError ? cause : null;
      setResult({
        status: error?.status === 503 ? "unavailable" : "error",
        message: error?.message ?? "No se pudo consultar el modelo.",
      });
    }
  }

  if (profiles.status !== "ready") {
    const pendingProfiles = profiles.status === "loading";
    return <State
      kind={profiles.status}
      title={pendingProfiles ? "Cargando perfiles" : "Perfiles de segmentación no disponibles"}
      description={pendingProfiles ? "Consultando los perfiles verificados de MD1." : profiles.error.message}
      action={pendingProfiles ? undefined : <Button type="button" className="mt-4" onClick={onRetry}>
        Reintentar
      </Button>}
    />;
  }

  const { data: testedProfiles, metadata } = profiles.data;
  if (!testedProfiles.length) {
    return <State kind="empty" title="Sin perfiles de referencia" description="La fuente devolvió una lista vacía de segmentos." />;
  }

  return <>
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel title="Perfil a clasificar">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Perfiles medianos del test">
          {testedProfiles.map(profile => {
            const sample = toDraft(profile.medians);
            return <Button key={profile.segment} variant="outline" type="button" className="px-3 py-1 text-sm aria-pressed:border-accent"
              aria-pressed={fields.every(({ key }) => form[key] === sample[key])}
              onClick={() => { updateForm(sample); setAttempted(false); }}>
              {profile.segment === 0 ? "Caso A" : "Caso B"}
            </Button>;
          })}
        </div>
        <form noValidate onSubmit={classify}
          className="mt-3 grid gap-2 [&_.field]:gap-1! [&_.field_input]:py-1.5! [&_.field_small:empty]:hidden!">
          {fields.map(({ key, label, step }) => <Field key={key} label={label} type="number" step={step}
            min={key === "frecuencia_registros" ? 1 : 0} required value={form[key]}
            error={attempted ? errors[key] : undefined}
            onChange={event => updateForm({ ...form, [key]: event.target.value })}
          />)}
          <Button className="mt-2 justify-self-start" type="submit" disabled={result.status === "loading"}>
            Clasificar perfil <ArrowRight size={17} aria-hidden />
          </Button>
        </form>
      </Panel>
      <Panel title="Segmento asignado">
        <div aria-live="polite">
          {result.status === "idle" && <p className="text-muted">Elige un caso del test o ingresa los tres valores RFM.</p>}
          {result.status === "loading" && <p className="text-muted">Clasificando el perfil…</p>}
          {(result.status === "error" || result.status === "unavailable") && <p className="text-error">{result.message}</p>}
          {result.status === "ready" && <>
            <p className="font-serif text-4xl text-accent">Segmento {result.classification.data.segment}</p>
            <p className="mt-1 text-sm text-muted">{result.classification.metadata.model} · k=2</p>
            <dl className="mt-5 grid grid-cols-2 gap-3">
              {result.classification.data.distances.map(distance => <div key={distance.segment} className="rounded border border-border p-3">
                <dt className="text-sm text-muted">Al centro {distance.segment}</dt>
                <dd className="text-xl tabular-nums">{number(distance.scaled_distance, 6)}</dd>
              </div>)}
            </dl>
            <p className="mt-2 text-sm text-muted">Distancias euclidianas en espacio escalado</p>
          </>}
        </div>
        <p className="mt-4 text-sm text-muted">El valor agregado es la suma de price en su escala preparada.</p>
      </Panel>
    </div>
    <Comparison profiles={testedProfiles} segment={result.status === "ready" ? result.classification.data.segment : undefined} />
    <details className="mt-3 text-sm text-muted">
      <summary>Fuente de perfiles</summary>
      <div className="mt-2"><Provenance metadata={metadata} /></div>
    </details>
  </>;
}

export default function MD1View() {
  const [attempt, setAttempt] = useState(0);
  return <section aria-labelledby="md1-title">
    <h1 id="md1-title">Segmentación de clientes</h1>
    <p className="mb-5 max-w-2xl text-muted">Clasifica un perfil histórico por recencia, frecuencia de registros y valor agregado.</p>
    <EvaluationTabs
      demonstration={<Demonstration key={attempt} onRetry={() => setAttempt(value => value + 1)} />}
      evaluation={<Evaluation key={attempt} />}
    />
  </section>;
}

"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { number, percentage } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import { EvaluationTabs } from "@/components/shared/evaluation";
import { Field, Panel } from "@/components/shared/primitives";
import { Provenance, TechnicalDetails } from "@/components/shared/science";
import { State } from "@/components/shared/state";
import { Button } from "@/components/ui/button";
import { Evaluation } from "./evaluation";
import { ExactValue } from "./exact-value";

type RFM = components["schemas"]["RFM"];
type Profile = components["schemas"]["Profile"];
type Draft = Record<keyof RFM, string>;
type Classification = Awaited<ReturnType<typeof api.md1.segment>>;
type Result =
  | { status: "idle" | "loading" }
  | { status: "ready"; classification: Classification }
  | { status: "error" | "unavailable"; message: string };

const fields = [
  { key: "recencia_dias", label: "Días desde el último registro (recencia)", title: "Recencia", unit: "días", step: "any" },
  { key: "frecuencia_registros", label: "Registros de artículos (frecuencia)", title: "Frecuencia", unit: "registros", step: "1" },
  { key: "valor_agregado_price", label: "Valor acumulado de price (sin moneda validada)", title: "Valor agregado", unit: "price", step: "any" },
] as const;
async function loadModule(signal: AbortSignal) {
  const [profiles, evaluation] = await Promise.all([api.md1.profiles({ signal }), api.md1.evaluation({ signal })]);
  const examples = ["A", "B"].map(letter => {
    const values = (key: keyof RFM) => {
      const matches = evaluation.data.metrics.filter(metric =>
        metric.name === `Caso ${letter} · ${key}` && metric.metadata.source === "md1/md1_representantes_anonimos.csv");
      if (matches.length !== 1) throw new ApiError(503, "missing_example", "Faltan representantes verificados de MD1.");
      return matches[0].value;
    };
    return {
      label: "Caso " + letter,
      draft: toDraft({
        recencia_dias: values("recencia_dias"),
        frecuencia_registros: values("frecuencia_registros"),
        valor_agregado_price: values("valor_agregado_price"),
      }),
    };
  });
  return { profiles, evaluation, examples };
}

function toDraft(rfm: RFM): Draft {
  return {
    recencia_dias: String(rfm.recencia_dias),
    frecuencia_registros: String(rfm.frecuencia_registros),
    valor_agregado_price: String(rfm.valor_agregado_price),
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

function interpretation(profiles: Profile[], segment: number) {
  const group = profiles.find(profile => profile.segment === segment)!;
  const other = profiles.find(profile => profile.segment !== segment)!;
  const current = group.medians;
  const baseline = other.medians;
  const activity = current.recencia_dias < baseline.recencia_dias ? "más reciente" : "menos reciente";
  const frequency = current.frecuencia_registros > baseline.frecuencia_registros ? "más" : "menos";
  const amount = current.valor_agregado_price > baseline.valor_agregado_price ? "mayor" : "menor";
  return `Frente al segmento ${other.segment}, las medianas del test indican actividad ${activity}, ${frequency} registros y una suma de price ${amount}.`;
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
          {profiles.map(profile => <div key={profile.segment} title={title + " · " + profile.medians[key] + " " + unit}>
            <div className="flex flex-wrap justify-between gap-x-2 text-sm">
              <span className={profile.segment === segment ? "font-semibold text-accent" : "text-muted"}>
                Segmento {profile.segment}
                {profile.segment === segment && <span className="sr-only"> asignado</span>}
              </span>
              <ExactValue value={profile.medians[key]} />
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
      {profiles.map(profile => "Segmento " + profile.segment + " · " + number(profile.count, 0)
        + " perfiles (" + percentage(profile.count / total) + ")").join(" / ")}
    </p>
    <p className="text-sm text-muted">Menos días de recencia indican actividad más reciente. Pulsa una cifra subrayada para ver su valor completo.</p>
  </section>;
}

function Demonstration({ profiles, examples }: Awaited<ReturnType<typeof loadModule>>) {
  const [form, setDraft] = useState<Draft>(examples[0].draft);
  const [result, setResult] = useState<Result>({ status: "idle" });
  const [attempted, setAttempted] = useState(false);
  const pending = useRef<AbortController | null>(null);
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

  const { data: testedProfiles, metadata } = profiles;
  if (testedProfiles.length !== 2) {
    return <State kind="empty" title="Perfiles incompletos" description="Se requieren los dos segmentos de referencia." />;
  }

  return <>
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel title="Perfil a clasificar">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Representantes anónimos de K-Means">
          {examples.map(({ label, draft: sample }) => {
            return <Button key={label} variant="outline" type="button" className="px-3 py-1 text-sm aria-pressed:border-accent"
              aria-pressed={fields.every(({ key }) => form[key] === sample[key])}
              onClick={() => { updateForm(sample); setAttempted(false); }}>
              {label}
            </Button>;
          })}
          <span className="text-sm text-muted">Representantes reales anónimos</span>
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
          {result.status === "idle" && <p className="text-muted">Elige un representante o edita sus valores. K-Means asigna el perfil al centro más cercano.</p>}
          {result.status === "loading" && <p className="text-muted">Clasificando el perfil…</p>}
          {(result.status === "error" || result.status === "unavailable") && <p className="text-error">{result.message}</p>}
          {result.status === "ready" && <>
            <div className="rounded-md border border-accent/60 bg-accent/10 p-4">
              <p className="text-xs uppercase tracking-wider text-accent">Resultado K-Means (k=2)</p>
              <p className="font-serif text-4xl text-foreground mt-1">Segmento {result.classification.data.segment}</p>
              <p className="mt-2 text-sm text-foreground/90">{interpretation(testedProfiles, result.classification.data.segment)}</p>
            </div>
            <TechnicalDetails summary="Ver distancias euclidianas y procedencia técnica">
              <dl className="grid gap-3 [grid-template-columns:repeat(auto-fit,minmax(min(100%,205px),1fr))]">
                {result.classification.data.distances.map(distance => <div key={distance.segment} className="rounded border border-border p-3 bg-surface">
                  <dt className="text-sm text-muted">Al centro {distance.segment}</dt>
                  <dd className="text-xl tabular-nums"><ExactValue value={distance.scaled_distance} /></dd>
                </div>)}
              </dl>
              <p className="text-xs text-muted">Distancias euclidianas en espacio escalado. El centro más cercano determina el segmento.</p>
              <Provenance metadata={result.classification.metadata} defaultOpen />
            </TechnicalDetails>
          </>}
        </div>
        <p className="mt-4 text-sm text-muted">La recencia se mide al 23/09/2020. La suma de price usa la escala preparada, sin moneda validada.</p>
      </Panel>
    </div>
    <Comparison profiles={testedProfiles} segment={result.status === "ready" ? result.classification.data.segment : undefined} />
    <details className="mt-3 text-sm text-muted">
      <summary>Fuente de perfiles</summary>
      <p className="mt-2">Los casos A y B proceden de md1_representantes_anonimos.csv. Las barras comparan las medianas de grupo del test.</p>
      <div className="mt-2"><Provenance metadata={metadata} /></div>
    </details>
  </>;
}

function Content({ onRetry }: { onRetry: () => void }) {
  const response = useQuery(loadModule);
  if (response.status !== "ready") {
    const pending = response.status === "loading";
    return <State kind={response.status}
      title={pending ? "Cargando perfiles" : "Perfiles de segmentación no disponibles"}
      description={pending ? "Consultando las fuentes verificadas de MD1." : response.error.message}
      action={pending ? undefined : <Button type="button" className="mt-4" onClick={onRetry}>Reintentar</Button>}
    />;
  }
  return <EvaluationTabs demonstration={<Demonstration {...response.data} />}
    evaluation={<Evaluation response={response.data.evaluation} />} />;
}

export default function MD1View() {
  const [attempt, setAttempt] = useState(0);
  return <section aria-labelledby="md1-title">
    <h1 id="md1-title">Segmentación de clientes</h1>
    <p className="mb-5 max-w-2xl text-muted">Clasifica un perfil histórico por recencia, frecuencia de registros y valor agregado.</p>
    <Content key={attempt} onRetry={() => setAttempt(value => value + 1)} />
  </section>;
}

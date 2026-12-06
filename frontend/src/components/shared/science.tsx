import type { ScientificMetadata } from "@/lib/api";
import { number } from "@/lib/format";

export function TechnicalDetails({
  summary = "Ver detalles técnicos y fuente",
  children,
}: {
  summary?: string;
  children: React.ReactNode;
}) {
  return (
    <details className="tech-details mt-3 rounded border border-border/80 bg-elevated/40 px-3 py-2 text-sm">
      <summary className="cursor-pointer select-none font-medium text-muted hover:text-foreground">
        {summary}
      </summary>
      <div className="mt-3 space-y-2 border-t border-border/60 pt-3">{children}</div>
    </details>
  );
}

export function Provenance({
  metadata: m,
  defaultOpen = false,
}: {
  metadata: ScientificMetadata;
  defaultOpen?: boolean;
}) {
  const summaryLine = [
    m.model,
    m.partition.replaceAll("_", " "),
    m.sample_size !== null ? `n=${number(m.sample_size, 0)}` : null,
    m.provisional ? "Provisional" : null,
  ]
    .filter(Boolean)
    .join(" · ");

  const content = (
    <div className="metadata space-y-2">
      <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-2">
        <div>
          <dt>Modelo y versión</dt>
          <dd>
            {m.model} · {m.artifact_version}
          </dd>
        </div>
        <div>
          <dt>Fuente</dt>
          <dd>{m.source}</dd>
        </div>
        <div>
          <dt>Unidad</dt>
          <dd>{m.unit}</dd>
        </div>
        <div>
          <dt>Partición</dt>
          <dd>
            {m.partition.replaceAll("_", " ")}
            {m.sample_size !== null && ` · n=${number(m.sample_size, 0)}`}
          </dd>
        </div>
        {(m.period_start || m.period_end) && (
          <div>
            <dt>Periodo</dt>
            <dd>
              {m.period_start ?? "No aplica"} — {m.period_end ?? "No aplica"}
            </dd>
          </div>
        )}
      </dl>
      {m.provisional && (
        <p className="text-warning text-xs uppercase tracking-wider">Resultado provisional</p>
      )}
      {m.limitations.length > 0 && (
        <ul className="list-disc pl-4 space-y-1 text-xs text-muted">
          {m.limitations.map(text => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      )}
    </div>
  );

  if (defaultOpen) {
    return content;
  }

  return (
    <TechnicalDetails summary={`Procedencia técnica (${summaryLine})`}>
      {content}
    </TechnicalDetails>
  );
}

export function Metric({
  label,
  value,
  metadata,
  interpretation,
}: {
  label: string;
  value: number;
  metadata: ScientificMetadata;
  interpretation?: string;
}) {
  return (
    <section className="panel flex flex-col justify-between gap-2">
      <div>
        <h2 className="text-base font-medium text-muted">{label}</h2>
        <p className="metric-value mt-1 text-foreground">
          {number(value)} <small className="text-sm font-normal text-muted">{metadata.unit}</small>
        </p>
        {interpretation && <p className="mt-1.5 text-sm text-muted">{interpretation}</p>}
      </div>
      <Provenance metadata={metadata} />
    </section>
  );
}

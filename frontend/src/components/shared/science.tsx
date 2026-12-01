import type { ScientificMetadata } from "@/lib/api";
import { number } from "@/lib/format";
export function Provenance({ metadata: m }: { metadata: ScientificMetadata }) {
  return <div className="metadata"><dl><dt>Modelo</dt><dd>{m.model} · {m.artifact_version}</dd><dt>Fuente</dt><dd>{m.source}</dd><dt>Unidad</dt><dd>{m.unit}</dd><dt>Partición</dt><dd>{m.partition.replaceAll("_", " ")}{m.sample_size !== null && ` · n=${number(m.sample_size, 0)}`}</dd><dt>Periodo</dt><dd>{m.period_start ?? "No aplica"} — {m.period_end ?? "No aplica"}</dd></dl>{m.provisional && <p>Resultado provisional</p>}{m.limitations.map(text => <p key={text}>{text}</p>)}</div>;
}
export function Metric({ label, value, metadata }: { label: string; value: number; metadata: ScientificMetadata }) {
  return <section className="panel"><h2>{label}</h2><p className="metric-value">{number(value)} <small>{metadata.unit}</small></p><Provenance metadata={metadata} /></section>;
}

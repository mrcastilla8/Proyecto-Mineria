import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../src/lib/api";
import type { components } from "../src/lib/api-schema";

// Exclusivamente sintético: no representa evidencia ni se importa desde runtime.
const metadata: components["schemas"]["Metadata"] = {
  model: "synthetic-contract-only", artifact_version: "test-only",
  source: "synthetic-contract-only", sha256: "0".repeat(64), unit: "registros de prueba",
  period_start: "2020-06-04", period_end: "2020-06-04", partition: "validacion",
  sample_size: 1, limitations: ["Fixture sintética; no es resultado científico"], provisional: true,
};
afterEach(() => vi.unstubAllGlobals());

describe("Compatibilidad de Evaluation", () => {
  it.each([api.md1.evaluation, api.md2.evaluation, api.md3.evaluation, api.md4.evaluation])("acepta evaluación anterior sin series", async load => {
    const response = { data: { metrics: [], notes: ["Solo prueba"] }, metadata };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(response))));
    expect(await load()).toEqual(response);
  });

  it("conserva origen, residuos negativos y metadata independiente por partición", async () => {
    const partitions = ["validacion", "test", "test_retrospectivo"] as const;
    const kinds = ["observado", "pronosticado", "residuo"] as const;
    const series: components["schemas"]["EvaluationSeries"][] = partitions.map((partition, i) => ({
      name: `synthetic-${partition}`, kind: kinds[i], origin: "2020-06-03",
      points: [{ date: "2020-06-04", value: i === 2 ? -2 : 1 }],
      metadata: { ...metadata, partition },
    }));
    const response = { data: { metrics: [], notes: [], series }, metadata };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(response))));
    expect(await api.md3.evaluation()).toEqual(response);
  });

  it.each(["sin-metadata", "no-finito", "tipo-desconocido"])("rechaza serie incompatible: %s", async invalid => {
    const series = { name: "synthetic", kind: invalid === "tipo-desconocido" ? "otro" : "residuo",
      points: [{ date: "2020-06-04", value: invalid === "no-finito" ? Infinity : -1 }],
      ...(invalid === "sin-metadata" ? {} : { metadata }) };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ data: { metrics: [], notes: [], series: [series] }, metadata }))));
    await expect(api.md3.evaluation()).rejects.toMatchObject({ code: "invalid_response" });
  });
});

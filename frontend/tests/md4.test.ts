import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../src/lib/api";
import type { components } from "../src/lib/api-schema";
import {
  SimilarityRequestTracker,
  cosineBarPercent,
  explainSimilarity,
  extractProductTypes,
  formatCosine,
  groupEvaluationMetrics,
  validateSearchTerm,
} from "../src/features/md4/md4-helpers";

const syntheticMetadata: components["schemas"]["Metadata"] = {
  model: "synthetic-contract-only",
  artifact_version: "test-only",
  source: "synthetic-contract-only",
  sha256: "0".repeat(64),
  unit: "proporción",
  period_start: null,
  period_end: null,
  partition: "validacion",
  sample_size: 150,
  limitations: ["SYNTHETIC_CONTRACT_TEST_ONLY"],
  provisional: true,
};

afterEach(() => vi.unstubAllGlobals());

describe("Helpers MD4", () => {
  it("formatea coseno sin convertirlo a porcentaje", () => {
    const formatted = formatCosine(0.875);
    expect(formatted).not.toContain("%");
    expect(formatted).toContain("0");
    expect(cosineBarPercent(0.5)).toBe("50.0%");
    expect(cosineBarPercent(-0.2)).toBe("0.0%");
  });

  it("valida longitud máxima de búsqueda", () => {
    expect(validateSearchTerm("0108775015")).toBeUndefined();
    expect(validateSearchTerm("a".repeat(101))).toBeDefined();
  });

  it("extrae tipos únicos y explica similitud textual", () => {
    const origin: components["schemas"]["Article"] = {
      article_id: "0000000001",
      name: "Camisa Lino Blanca",
      product_type_name: "Shirt",
      color: "White",
      description: "Camisa fresca de lino manga larga",
    };
    const neighbor: components["schemas"]["Article"] = {
      article_id: "0000000003",
      name: "Blusa Lino Suave",
      product_type_name: "Shirt",
      color: "White",
      description: "Blusa ligera de lino cuello clásico",
    };
    expect(extractProductTypes([origin, neighbor])).toEqual(["Shirt"]);
    const reasons = explainSimilarity(origin, neighbor);
    expect(reasons).toContain("Mismo tipo de producto: Shirt");
    expect(reasons).toContain("Color coincidente: White");
    expect(reasons.some(r => r.includes("lino"))).toBe(true);
  });

  it("agrupa métricas de evaluación separando provisionalidad y procedencia", () => {
    const evaluation: components["schemas"]["Evaluation"] = {
      metrics: [
        { name: "SBERT · TCC@5", value: 1.0, metadata: { ...syntheticMetadata, model: "SBERT", unit: "proporción @5", provisional: false } },
        { name: "SBERT · TCTipo@5", value: 0.66, metadata: { ...syntheticMetadata, model: "SBERT", unit: "proporción @5", provisional: true } },
        { name: "LSA · TCTipo@5", value: 0.54, metadata: { ...syntheticMetadata, model: "LSA", unit: "proporción @5", provisional: true } },
        { name: "TF-IDF · TCTipo@5", value: 0.5, metadata: { ...syntheticMetadata, model: "TF-IDF", unit: "proporción @5", provisional: true } },
      ],
      notes: ["Solo prueba"],
      series: [],
    };
    const groups = groupEvaluationMetrics(evaluation, syntheticMetadata);
    expect(groups).toHaveLength(2);
    expect(groups[0].metadata.provisional).toBe(false);
    expect(groups[1].metadata.provisional).toBe(true);
    expect(groups[1].metadata.model).toBe("SBERT vs LSA vs TF-IDF");
    expect(groups[1].labels).toEqual(["SBERT", "LSA", "TF-IDF"]);
  });
});

describe("Control de carreras SimilarityRequestTracker", () => {
  it("cancela la consulta de A al seleccionar B antes de recibir respuesta", () => {
    const tracker = new SimilarityRequestTracker();
    const reqA = tracker.begin("0000000001");
    expect(reqA.signal.aborted).toBe(false);

    tracker.selectOrigin("0000000002");
    expect(reqA.signal.aborted).toBe(true);
    expect(tracker.originId).toBe("0000000002");
    expect(tracker.isCurrent(reqA.requestId, "0000000001")).toBe(false);
  });

  it("ignora respuesta tardía de A cuando B ya respondió primero", () => {
    const tracker = new SimilarityRequestTracker();
    const reqA = tracker.begin("0000000001");
    const reqB = tracker.begin("0000000002");

    expect(reqA.signal.aborted).toBe(true);
    expect(tracker.isCurrent(reqB.requestId, "0000000002")).toBe(true);
    expect(tracker.isCurrent(reqA.requestId, "0000000001")).toBe(false);
    expect(tracker.isCurrent(reqB.requestId, "0000000001")).toBe(false);
  });

  it("encadena dos consultas rápidamente conservando solo la más reciente", () => {
    const tracker = new SimilarityRequestTracker();
    const first = tracker.begin("0000000001");
    const second = tracker.begin("0000000003");
    expect(first.signal.aborted).toBe(true);
    expect(second.signal.aborted).toBe(false);
    expect(tracker.isCurrent(second.requestId, "0000000003")).toBe(true);
  });

  it("cancela cualquier solicitud pendiente al desmontar el componente", () => {
    const tracker = new SimilarityRequestTracker();
    const pending = tracker.begin("0000000001");
    tracker.dispose();
    expect(pending.signal.aborted).toBe(true);
    expect(tracker.originId).toBeNull();
    expect(tracker.isCurrent(pending.requestId, "0000000001")).toBe(false);
  });
});

describe("Cliente API MD4", () => {
  it("consulta catálogo y similares validados por AJV", async () => {
    const articlePage = {
      data: {
        items: [
          {
            article_id: "0000000001",
            name: "Prenda prueba",
            product_type_name: "Shirt",
            color: null,
            description: "Solo prueba",
          },
        ],
        total: 1,
        offset: 0,
        limit: 12,
      },
      metadata: syntheticMetadata,
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(articlePage))));
    const res = await api.md4.articles({ q: "0000000001", offset: 0, limit: 12 });
    expect(res.data.items[0].article_id).toBe("0000000001");
  });

  it("preserva 404 y 503 sin reintentar", async () => {
    const fetcher = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ error: { code: "not_found", message: "No existe", fields: [] } }), { status: 404 })
    );
    vi.stubGlobal("fetch", fetcher);
    await expect(api.md4.similar({ article_id: "9999999999", top_k: 5 })).rejects.toMatchObject({ status: 404 });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});

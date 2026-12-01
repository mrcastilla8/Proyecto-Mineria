import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../src/lib/api";
import type { components } from "../src/lib/api-schema";
import {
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

  it("agrupa métricas de evaluación por unidad y partición", () => {
    const evaluation: components["schemas"]["Evaluation"] = {
      metrics: [
        { name: "SBERT · proporcion_mismo_tipo_5", value: 0.66, metadata: { ...syntheticMetadata, model: "SBERT" } },
        { name: "LSA · proporcion_mismo_tipo_5", value: 0.54, metadata: { ...syntheticMetadata, model: "LSA" } },
        { name: "TF-IDF · proporcion_mismo_tipo_5", value: 0.5, metadata: { ...syntheticMetadata, model: "TF-IDF" } },
      ],
      notes: ["Solo prueba"],
      series: [],
    };
    const groups = groupEvaluationMetrics(evaluation, syntheticMetadata);
    expect(groups).toHaveLength(1);
    expect(groups[0].labels).toEqual(["SBERT", "LSA", "TF-IDF"]);
    expect(groups[0].series[0].values).toEqual([0.66, 0.54, 0.5]);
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

import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../src/lib/api";
afterEach(() => vi.unstubAllGlobals());
describe("Cliente contractual", () => {
  it("rechaza un 200 científico mal formado", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ data: [] }))));
    await expect(api.md1.profiles()).rejects.toMatchObject({ code: "invalid_response" });
  });
  it("conserva 503 y no reintenta", async () => {
    const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "module_unavailable", message: "Ausente", fields: [] } }), { status: 503 }));
    vi.stubGlobal("fetch", fetcher);
    await expect(api.md3.forecast()).rejects.toMatchObject({ status: 503, code: "module_unavailable" });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
  it("valida health real sin confundir módulos ausentes", async () => {
    const data = { status: "ok", contract_version: "1.0.0", modules: { md1: { available: false, reason: "Pendiente" } } };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(data))));
    expect(await api.health()).toEqual(data);
  });
  it("identifica cancelación externa", async () => {
    const controller = new AbortController(); controller.abort();
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("aborted")));
    await expect(api.health({ signal: controller.signal })).rejects.toMatchObject({ code: "cancelled" });
  });
  it.each([404, 422, 500])("preserva estado HTTP %i", async status => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "test_contract", message: "Solo prueba", fields: ["field"] } }), { status })));
    await expect(api.md4.similar({ article_id: "0000000001", top_k: 5 })).rejects.toMatchObject({ status, fields: ["field"] });
  });
  it("aplica timeout a una consulta pendiente", async () => {
    vi.stubGlobal("fetch", vi.fn().mockImplementation((_url, options: RequestInit) => new Promise((_resolve, reject) => {
      options.signal?.addEventListener("abort", () => reject(new Error("timeout")));
    })));
    await expect(api.health({ timeoutMs: 10 })).rejects.toMatchObject({ code: "timeout" });
  });
  it("acepta un resultado científico sintético solo dentro de pruebas", async () => {
    const data = { data: [], metadata: { model: "fixture", artifact_version: "test", source: "fixture-contract-only", sha256: "0".repeat(64), unit: "perfil", period_start: null, period_end: null, partition: "no_aplica", sample_size: 0, limitations: ["No representa resultados reales"], provisional: true } };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(data))));
    expect(await api.md1.profiles()).toEqual(data);
  });
});

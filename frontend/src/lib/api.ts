import Ajv from "ajv/dist/2020";
import addFormats from "ajv-formats";
import schema from "../../../contracts/openapi.json";
import type { components, paths } from "./api-schema";

type Schemas = components["schemas"];
type Method<P extends keyof paths> = { [K in Extract<keyof paths[P], "get" | "post">]: NonNullable<paths[P][K]> extends never ? never : K }[Extract<keyof paths[P], "get" | "post">];
type ResponseFor<P extends keyof paths, M extends Method<P>> = paths[P][M] extends { responses: { 200: { content: { "application/json": infer R } } } } ? R : never;
type Options = { signal?: AbortSignal; timeoutMs?: number };
export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public fields: string[] = []) { super(message); this.name = "ApiError"; }
}
const ajv = new Ajv({ strict: false, allErrors: true });
addFormats(ajv);
const validators = new Map<string, ReturnType<typeof ajv.compile>>();

export async function request<P extends keyof paths, M extends Method<P>>(path: P, method: M, body?: unknown, options: Options = {}, query?: URLSearchParams): Promise<ResponseFor<P, M>> {
  const operations = schema.paths as Record<string, Record<string, { responses: { "200": { content: { "application/json": { schema: object } } } } }>>;
  const operation = operations[path][method];
  const key = `${method}:${path}`;
  let validate = validators.get(key);
  if (!validate) {
    validate = ajv.compile({ ...operation.responses["200"].content["application/json"].schema, components: schema.components });
    validators.set(key, validate);
  }
  const signal = options.signal ? AbortSignal.any([options.signal, AbortSignal.timeout(options.timeoutMs ?? 10000)]) : AbortSignal.timeout(options.timeoutMs ?? 10000);
  let response: Response;
  try {
    response = await fetch(`${path}${query?.size ? `?${query}` : ""}`, { method: method.toUpperCase(), signal, headers: body === undefined ? undefined : { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body), cache: "no-store" });
  } catch {
    if (options.signal?.aborted) throw new ApiError(0, "cancelled", "Consulta cancelada");
    if (signal.aborted) throw new ApiError(0, "timeout", "El servicio excedió el tiempo de espera");
    throw new ApiError(0, "network", "No se pudo conectar con el servicio local");
  }
  let data: unknown;
  try { data = await response.json(); } catch { throw new ApiError(response.status, "invalid_response", "El servicio no devolvió JSON válido"); }
  if (!response.ok) {
    const error = (data as { error?: { code?: unknown; message?: unknown; fields?: unknown } })?.error;
    throw new ApiError(response.status, typeof error?.code === "string" ? error.code : "http_error", typeof error?.message === "string" ? error.message : "Error del servicio", Array.isArray(error?.fields) ? error.fields.filter((f): f is string => typeof f === "string") : []);
  }
  if (!validate(data)) throw new ApiError(response.status, "invalid_response", "Respuesta incompatible con el contrato científico");
  return data as ResponseFor<P, M>;
}
export const api = {
  health: (options?: Options) => request("/api/v1/health", "get", undefined, options),
  manifest: (options?: Options) => request("/api/v1/manifest", "get", undefined, options),
  summary: (options?: Options) => request("/api/v1/dashboard/resumen", "get", undefined, options),
  md1: {
    segment: (body: Schemas["RFM"], options?: Options) => request("/api/v1/md1/segmentar", "post", body, options),
    profiles: (options?: Options) => request("/api/v1/md1/perfiles", "get", undefined, options),
    evaluation: (options?: Options) => request("/api/v1/md1/evaluacion", "get", undefined, options),
  },
  md2: {
    categories: (q = "", options?: Options) => request("/api/v1/md2/categorias", "get", undefined, options, new URLSearchParams({ q })),
    rules: (body: Schemas["RuleQuery"], options?: Options) => request("/api/v1/md2/reglas/buscar", "post", body, options),
    evaluation: (options?: Options) => request("/api/v1/md2/evaluacion", "get", undefined, options),
  },
  md3: {
    series: (range: { start?: string; end?: string } = {}, options?: Options) => request("/api/v1/md3/serie", "get", undefined, options, new URLSearchParams(Object.entries(range).filter((e): e is [string,string] => e[1] !== undefined))),
    forecast: (body: Schemas["ForecastQuery"] = { horizon: 7 }, options?: Options) => request("/api/v1/md3/pronosticar", "post", body, options),
    evaluation: (options?: Options) => request("/api/v1/md3/evaluacion", "get", undefined, options),
  },
  md4: {
    articles: (query: { q?: string; product_type_name?: string; offset?: number; limit?: number } = {}, options?: Options) => request("/api/v1/md4/articulos", "get", undefined, options, new URLSearchParams(Object.entries(query).map(([k,v]) => [k,String(v)]))),
    similar: (body: Schemas["SimilarQuery"], options?: Options) => request("/api/v1/md4/similares", "post", body, options),
    evaluation: (options?: Options) => request("/api/v1/md4/evaluacion", "get", undefined, options),
  },
};
export type ScientificMetadata = Schemas["Metadata"];

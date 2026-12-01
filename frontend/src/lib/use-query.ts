"use client";
import { useEffect, useState } from "react";
import { ApiError } from "./api";
export type QueryState<T> = { status: "loading" } | { status: "ready"; data: T } | { status: "error" | "unavailable"; error: ApiError };
// Memorizar load con useCallback. La cancelación evita respuestas obsoletas.
export function useQuery<T>(load: (signal: AbortSignal) => Promise<T>): QueryState<T> {
  const [state, setState] = useState<QueryState<T>>({ status: "loading" });
  useEffect(() => {
    const controller = new AbortController();
    Promise.resolve().then(() => { if (!controller.signal.aborted) setState({ status: "loading" }); });
    load(controller.signal).then(data => { if (!controller.signal.aborted) setState({ status: "ready", data }); }).catch((cause: unknown) => {
      if (controller.signal.aborted) return;
      const error = cause instanceof ApiError ? cause : new ApiError(0, "unknown", "No se pudo completar la consulta");
      setState({ status: error.status === 503 ? "unavailable" : "error", error });
    });
    return () => controller.abort();
  }, [load]);
  return state;
}

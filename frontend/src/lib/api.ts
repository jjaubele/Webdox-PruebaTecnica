// Cliente de la API de FastAPI. Solo se usa en el servidor (Server Components y
// Server Actions): el navegador nunca habla directo con el backend.

import type {
  AgendaItem,
  AskResponse,
  AskTurn,
  Categories,
  ClassifyResponse,
  DataQualityReport,
  ErrorBody,
  MeetingDetail,
  MeetingList,
  Metrics,
  ValidationReport,
} from "./types";

// Holgado a propósito: en el plan gratis de Render el backend se duerme y el primer
// request puede tardar ~50 s. Mientras, la página muestra su estado de carga.
const DEFAULT_TIMEOUT_MS = 60_000;

function baseUrl(): string {
  return (process.env.API_URL ?? "http://localhost:8000").replace(/\/+$/, "");
}

/** Error de la API con el cuerpo unificado del backend ({error, mensaje, reintentable}). */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly retryable: boolean,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** El backend no respondió (caído, sin red o demasiado lento). */
export class BackendUnavailableError extends ApiError {
  constructor(reason: string) {
    super(reason, 0, "backend_no_disponible", true);
    this.name = "BackendUnavailableError";
  }
}

async function request<T>(path: string, init?: RequestInit & { timeoutMs?: number }): Promise<T> {
  const { timeoutMs = DEFAULT_TIMEOUT_MS, ...rest } = init ?? {};
  let res: Response;
  try {
    res = await fetch(`${baseUrl()}${path}`, {
      ...rest,
      headers: { Accept: "application/json", ...rest.headers },
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (error) {
    const timedOut = error instanceof DOMException && error.name === "TimeoutError";
    throw new BackendUnavailableError(
      timedOut
        ? "La API tardó demasiado en responder."
        : "No se pudo conectar con la API de análisis.",
    );
  }

  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as Partial<ErrorBody> | null;
    throw new ApiError(
      body?.mensaje ?? `La API respondió ${res.status}.`,
      res.status,
      body?.error ?? "error_http",
      body?.reintentable ?? res.status >= 500,
    );
  }
  return (await res.json()) as T;
}

function withQuery(path: string, query?: URLSearchParams): string {
  const qs = query?.toString();
  return qs ? `${path}?${qs}` : path;
}

export const api = {
  metrics: (query?: URLSearchParams) => request<Metrics>(withQuery("/api/metrics", query)),
  agenda: (query?: URLSearchParams) => request<AgendaItem[]>(withQuery("/api/agenda", query)),
  meetings: (query?: URLSearchParams) =>
    request<MeetingList>(withQuery("/api/meetings", query)),
  meeting: (id: string) => request<MeetingDetail>(`/api/meetings/${encodeURIComponent(id)}`),
  categories: () => request<Categories>("/api/categories"),
  dataQuality: () => request<DataQualityReport>("/api/data-quality"),
  validation: () => request<ValidationReport>("/api/validation"),
  classify: (transcripcion: string, clientIp: string | null) =>
    request<ClassifyResponse>("/api/classify", {
      method: "POST",
      headers: liveCallHeaders(clientIp),
      body: JSON.stringify({ transcripcion }),
      // El backend reintenta errores transitorios del LLM: se le da margen.
      timeoutMs: 120_000,
    }),
  ask: (pregunta: string, historial: AskTurn[], clientIp: string | null) =>
    request<AskResponse>("/api/ask", {
      method: "POST",
      headers: liveCallHeaders(clientIp),
      body: JSON.stringify({ pregunta, historial }),
      // Varias llamadas al modelo en secuencia (una por ronda de herramientas).
      timeoutMs: 120_000,
    }),
};

/** Cabeceras de los endpoints que llaman al LLM. */
function liveCallHeaders(clientIp: string | null): Record<string, string> {
  return {
    "Content-Type": "application/json",
    ...(clientIp ? { "X-Forwarded-For": clientIp } : {}),
    // Secreto compartido con el backend: solo este servidor puede usar las funciones en vivo.
    ...(process.env.INTERNAL_API_TOKEN ? { "X-Internal-Token": process.env.INTERNAL_API_TOKEN } : {}),
  };
}

export type Loaded<T> = { ok: true; data: T } | { ok: false; error: ApiError };

/** Envuelve una llamada para que la página muestre un aviso en vez de romperse. */
export async function load<T>(call: Promise<T>): Promise<Loaded<T>> {
  try {
    return { ok: true, data: await call };
  } catch (error) {
    if (error instanceof ApiError) return { ok: false, error };
    throw error;
  }
}

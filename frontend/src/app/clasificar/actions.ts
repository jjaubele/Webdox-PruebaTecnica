"use server";

import { headers } from "next/headers";
import { api, ApiError } from "@/lib/api";
import type { ClassifyResponse } from "@/lib/types";

import { MAX_CHARS } from "./limits";

export type ClassifyState =
  | { status: "idle" }
  | { status: "ok"; result: ClassifyResponse }
  | { status: "error"; code: string; message: string; retryable: boolean };

/**
 * Proxy hacia POST /api/classify. Corre en el servidor: la URL del backend no se expone
 * y se reenvía la IP del usuario para que el límite por minuto sea por persona.
 */
export async function classifyAction(_prev: ClassifyState, formData: FormData): Promise<ClassifyState> {
  const text = String(formData.get("transcripcion") ?? "");
  if (!text.trim()) {
    return {
      status: "error",
      code: "vacio",
      message: "Pega una transcripción antes de clasificar.",
      retryable: false,
    };
  }
  if (text.length > MAX_CHARS) {
    return {
      status: "error",
      code: "texto_muy_largo",
      message: `La transcripción tiene ${text.length.toLocaleString("es-CL")} caracteres; el máximo es ${MAX_CHARS.toLocaleString("es-CL")}.`,
      retryable: false,
    };
  }

  const h = await headers();
  const ip = h.get("x-forwarded-for")?.split(",")[0]?.trim() || h.get("x-real-ip") || null;

  try {
    return { status: "ok", result: await api.classify(text, ip) };
  } catch (error) {
    if (error instanceof ApiError) {
      return { status: "error", code: error.code, message: error.message, retryable: error.retryable };
    }
    console.error(error);
    return {
      status: "error",
      code: "inesperado",
      message: "Ocurrió un error inesperado al clasificar.",
      retryable: true,
    };
  }
}

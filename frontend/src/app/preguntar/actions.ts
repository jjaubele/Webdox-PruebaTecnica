"use server";

import { headers } from "next/headers";
import { api, ApiError } from "@/lib/api";
import type { AskResponse, AskTurn } from "@/lib/types";

import { MAX_HISTORY_TURNS, MAX_QUESTION_CHARS } from "./limits";

export type AskResult =
  | { status: "ok"; result: AskResponse }
  | { status: "error"; code: string; message: string; retryable: boolean };

/**
 * Proxy hacia POST /api/ask. Corre en el servidor: la URL del backend y el token interno
 * no llegan al navegador, y se reenvía la IP para que el límite por minuto sea por persona.
 */
export async function askAction(pregunta: string, historial: AskTurn[]): Promise<AskResult> {
  const question = pregunta.trim();
  if (!question) {
    return { status: "error", code: "pregunta_vacia", message: "Escribe una pregunta.", retryable: false };
  }
  if (question.length > MAX_QUESTION_CHARS) {
    return {
      status: "error",
      code: "pregunta_muy_larga",
      message: `La pregunta tiene ${question.length} caracteres; el máximo es ${MAX_QUESTION_CHARS}.`,
      retryable: false,
    };
  }

  const h = await headers();
  const ip = h.get("x-forwarded-for")?.split(",")[0]?.trim() || h.get("x-real-ip") || null;

  try {
    const result = await api.ask(question, historial.slice(-MAX_HISTORY_TURNS), ip);
    return { status: "ok", result };
  } catch (error) {
    if (error instanceof ApiError) {
      return { status: "error", code: error.code, message: error.message, retryable: error.retryable };
    }
    console.error(error);
    return {
      status: "error",
      code: "inesperado",
      message: "Ocurrió un error inesperado al consultar al asistente.",
      retryable: true,
    };
  }
}

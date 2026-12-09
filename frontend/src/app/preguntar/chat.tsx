"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { MiniMarkdown } from "@/components/mini-markdown";
import { Notice } from "@/components/ui";
import type { AskResponse, AskStep, AskTurn } from "@/lib/types";
import { askAction } from "./actions";
import { MAX_HISTORY_TURNS, MAX_QUESTION_CHARS } from "./limits";

const EXAMPLES = [
  "¿Qué objeción se asocia más a perder la venta?",
  "¿A qué 3 reuniones debería llamar el lunes y por qué?",
  "¿Cómo le va a Ana Gómez comparada con el resto?",
  "¿Influye que el decisor esté en la reunión?",
];

const TOOL_LABELS: Record<string, string> = {
  metricas_generales: "Métricas generales",
  conversion_por_campo: "Conversión por categoría",
  buscar_reuniones: "Buscar reuniones",
  ver_reunion: "Ver una reunión",
  agenda: "Agenda priorizada",
  vendedores: "Métricas por vendedor",
};

type Exchange = {
  id: number;
  pregunta: string;
  state:
    | { status: "pending" }
    | { status: "ok"; result: AskResponse }
    | { status: "error"; message: string; retryable: boolean };
};

export function Chat() {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, startTransition] = useTransition();
  const nextId = useRef(0);
  const bottom = useRef<HTMLDivElement>(null);

  const over = question.length > MAX_QUESTION_CHARS;
  const canSend = !pending && !over && question.trim().length > 0;

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [exchanges]);

  function send(text: string) {
    const pregunta = text.trim();
    if (!pregunta || pending || pregunta.length > MAX_QUESTION_CHARS) return;

    // Solo las respuestas exitosas sirven de contexto para la siguiente pregunta.
    const historial: AskTurn[] = exchanges
      .flatMap((e) => (e.state.status === "ok" ? [{ pregunta: e.pregunta, respuesta: e.state.result.respuesta }] : []))
      .slice(-MAX_HISTORY_TURNS);
    const id = nextId.current++;
    setExchanges((prev) => [...prev, { id, pregunta, state: { status: "pending" } }]);
    setQuestion("");

    startTransition(async () => {
      const res = await askAction(pregunta, historial);
      setExchanges((prev) =>
        prev.map((e) =>
          e.id !== id
            ? e
            : {
                ...e,
                state:
                  res.status === "ok"
                    ? { status: "ok", result: res.result }
                    : { status: "error", message: res.message, retryable: res.retryable },
              },
        ),
      );
    });
  }

  return (
    <div className="max-w-3xl">
      {exchanges.length === 0 ? (
        <div className="mb-6 rounded-lg border border-dashed border-axis p-6">
          <p className="text-sm font-medium">Prueba con alguna de estas:</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {EXAMPLES.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => send(q)}
                className="rounded-full bg-surface px-3 py-1.5 text-left text-sm shadow-[0_0_0_1px_var(--color-hairline)] hover:bg-series/10"
              >
                {q}
              </button>
            ))}
          </div>
          <p className="mt-4 text-xs text-ink-2">
            Las respuestas citan n e intervalos de confianza: con 58 reuniones con resultado, muchas
            diferencias no alcanzan a ser concluyentes, y el asistente lo dice.
          </p>
        </div>
      ) : (
        <ol className="mb-6 space-y-6" aria-live="polite">
          {exchanges.map((e) => (
            <li key={e.id} className="space-y-3">
              <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-series px-4 py-2 text-[15px] text-white">
                {e.pregunta}
              </p>
              <Reply exchange={e} />
            </li>
          ))}
        </ol>
      )}
      <div ref={bottom} />

      <form
        onSubmit={(ev) => {
          ev.preventDefault();
          send(question);
        }}
        className="sticky bottom-4 rounded-lg bg-surface p-3 shadow-[0_0_0_1px_var(--color-hairline),0_8px_24px_rgba(0,0,0,0.08)]"
      >
        <label htmlFor="pregunta" className="sr-only">
          Tu pregunta
        </label>
        <textarea
          id="pregunta"
          value={question}
          onChange={(ev) => setQuestion(ev.target.value)}
          onKeyDown={(ev) => {
            if (ev.key === "Enter" && !ev.shiftKey && !ev.nativeEvent.isComposing) {
              ev.preventDefault();
              send(question);
            }
          }}
          rows={2}
          placeholder="¿Qué quieres saber de las reuniones?"
          aria-describedby="contador-pregunta"
          className="w-full resize-none bg-transparent text-[15px] outline-none"
        />
        <div className="mt-2 flex items-center justify-between gap-3">
          <span id="contador-pregunta" className={`tabular text-xs ${over ? "font-medium text-critical" : "text-ink-2"}`}>
            {question.length} / {MAX_QUESTION_CHARS} · Enter envía, Shift+Enter salta de línea
          </span>
          <div className="flex gap-2">
            {exchanges.length > 0 && (
              <button
                type="button"
                onClick={() => setExchanges([])}
                disabled={pending}
                className="rounded-md px-3 py-1.5 text-sm text-series hover:bg-series/10 disabled:opacity-50"
              >
                Nueva conversación
              </button>
            )}
            <button
              type="submit"
              disabled={!canSend}
              className="rounded-md bg-series px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {pending ? "Pensando…" : "Preguntar"}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}

function Reply({ exchange }: { exchange: Exchange }) {
  const { state } = exchange;
  if (state.status === "pending") {
    return (
      <div className="rounded-lg bg-surface p-4 shadow-[0_0_0_1px_var(--color-hairline)]">
        <p className="text-sm text-ink-2">Consultando los datos… suele tardar entre 5 y 20 segundos.</p>
        <div className="mt-3 h-1 overflow-hidden rounded-full bg-grid">
          <div className="h-full w-1/3 animate-pulse rounded-full bg-series" />
        </div>
      </div>
    );
  }
  if (state.status === "error") {
    return (
      <Notice tone="critical" title="No se pudo responder">
        <p>{state.message}</p>
        {state.retryable && <p className="mt-1">Es un problema temporal: vuelve a intentarlo en unos segundos.</p>}
      </Notice>
    );
  }
  const { result } = state;
  return (
    <div className="rounded-lg bg-surface p-4 shadow-[0_0_0_1px_var(--color-hairline)]">
      <MiniMarkdown text={result.respuesta} />
      <Steps steps={result.pasos} />
      <p className="tabular mt-3 text-xs text-ink-2">
        {result.modelo} · {(result.latencia_ms / 1000).toLocaleString("es-CL", { maximumFractionDigits: 1 })} s ·{" "}
        {result.llamadas_al_modelo} {result.llamadas_al_modelo === 1 ? "llamada" : "llamadas"} al modelo
        {result.costo_estimado_usd != null &&
          ` · US$ ${result.costo_estimado_usd.toLocaleString("es-CL", { maximumSignificantDigits: 2 })}`}
      </p>
    </div>
  );
}

function Steps({ steps }: { steps: AskStep[] }) {
  if (steps.length === 0) {
    return (
      <p className="mt-3 text-xs text-ink-2">
        Respondió sin consultar herramientas: no hay cifras del dataset en esta respuesta.
      </p>
    );
  }
  const failed = steps.filter((s) => s.error).length;
  return (
    <details className="group mt-4 rounded-md bg-black/[0.03] px-3 py-2 text-sm">
      <summary className="cursor-pointer text-ink-2 select-none marker:text-axis">
        Consultó {steps.length} {steps.length === 1 ? "herramienta" : "herramientas"}
        {failed > 0 && ` (${failed} con error, que el modelo corrigió)`}
      </summary>
      <ol className="mt-2 space-y-2">
        {steps.map((s, i) => (
          <li key={i} className="flex gap-2">
            <span
              aria-hidden
              className={`mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                s.error ? "bg-critical/15 text-critical" : "bg-series/15 text-series"
              }`}
            >
              {s.error ? "×" : i + 1}
            </span>
            <div className="min-w-0">
              <p>
                <span className="font-medium">{TOOL_LABELS[s.herramienta] ?? s.herramienta}</span>
                {s.error && <span className="text-critical"> · error</span>}
              </p>
              {Object.keys(s.entrada).length > 0 && (
                <code className="block truncate font-mono text-xs text-ink-2" title={JSON.stringify(s.entrada)}>
                  {JSON.stringify(s.entrada)}
                </code>
              )}
              <p className="text-xs text-ink-2">{s.resultado}</p>
            </div>
          </li>
        ))}
      </ol>
    </details>
  );
}

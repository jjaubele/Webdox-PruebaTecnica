"use client";

import { useActionState, useState } from "react";
import { ClassificationView } from "@/components/classification-view";
import { Card, Notice } from "@/components/ui";
import type { Categories } from "@/lib/types";
import { classifyAction, type ClassifyState } from "./actions";
import { MAX_CHARS } from "./limits";

// Reunión inventada para probar sin tener una a mano.
const EXAMPLE = `Martina (Webdox): Hola Rodrigo, gracias por el tiempo. ¿Me cuentas cómo gestionan hoy los contratos?
Rodrigo (Gerente de Operaciones): Hola Martina. Somos una distribuidora de alimentos con unos 400 contratos con transportistas, todos en carpetas compartidas.
Rodrigo (Gerente de Operaciones): El mes pasado se nos venció un contrato de arriendo de bodega y nadie se dio cuenta hasta que llegó la multa.
Martina (Webdox): Entiendo. ¿Hay una fecha en la que necesiten tenerlo resuelto?
Rodrigo (Gerente de Operaciones): El directorio nos pidió tener control de vencimientos antes del cierre del trimestre.
Martina (Webdox): ¿Quién más participa en la decisión?
Rodrigo (Gerente de Operaciones): La decisión es mía, pero la gerenta de Finanzas tiene que aprobar el presupuesto. Puedo invitarla a la próxima reunión.
Martina (Webdox): Perfecto. Con Webdox tendrían alertas automáticas de vencimiento y un repositorio con búsqueda.
Rodrigo (Gerente de Operaciones): Me preocupa la integración con nuestro ERP, usamos SAP.
Martina (Webdox): Tenemos una API e integraciones con SAP; lo podemos revisar con su equipo de TI.
Rodrigo (Gerente de Operaciones): Bien. ¿Qué necesitarían de nosotros para partir?
Martina (Webdox): Te envío la propuesta hoy y agendamos una demo con Finanzas y TI el jueves.
Rodrigo (Gerente de Operaciones): Hecho, el jueves a las 10.`;

export function ClassifyForm({ categories }: { categories: Categories }) {
  const [state, action, pending] = useActionState<ClassifyState, FormData>(classifyAction, { status: "idle" });
  const [text, setText] = useState("");
  const over = text.length > MAX_CHARS;

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <Card title="Transcripción" subtitle="Un hablante por línea, con el formato «Nombre (Cargo): texto». El vendedor va como «Nombre (Webdox)».">
        <form action={action} className="space-y-3">
          <textarea
            name="transcripcion"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={18}
            required
            aria-describedby="contador"
            placeholder={"Ana (Webdox): Hola, ¿cómo gestionan hoy sus contratos?\nPedro (Gerente Legal): …"}
            className="w-full resize-y rounded-md border border-hairline bg-surface p-3 font-mono text-[13px] leading-relaxed outline-none focus-visible:ring-2 focus-visible:ring-series/40"
          />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span id="contador" className={`tabular text-xs ${over ? "font-medium text-critical" : "text-ink-2"}`}>
              {text.length.toLocaleString("es-CL")} / {MAX_CHARS.toLocaleString("es-CL")} caracteres
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setText(EXAMPLE)}
                disabled={pending}
                className="rounded-md px-3 py-1.5 text-sm text-series hover:bg-series/10 disabled:opacity-50"
              >
                Usar un ejemplo
              </button>
              <button
                type="submit"
                disabled={pending || over || !text.trim()}
                className="rounded-md bg-series px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {pending ? "Clasificando…" : "Clasificar"}
              </button>
            </div>
          </div>
          <p className="text-xs text-ink-2">
            El texto se envía al modelo y no se guarda. Hay un límite de clasificaciones por minuto.
          </p>
        </form>
      </Card>

      <div aria-live="polite" className="min-w-0">
        {pending ? (
          <Card>
            <p className="font-medium">Clasificando la reunión…</p>
            <p className="mt-1 text-sm text-ink-2">
              Suele tardar entre 3 y 10 segundos. Si la API del modelo está saturada, el backend
              reintenta automáticamente.
            </p>
            <div className="mt-4 h-1 overflow-hidden rounded-full bg-grid">
              <div className="h-full w-1/3 animate-pulse rounded-full bg-series" />
            </div>
          </Card>
        ) : state.status === "error" ? (
          <Notice tone="critical" title="No se pudo clasificar">
            <p>{state.message}</p>
            {state.retryable && <p className="mt-1">Es un problema temporal: vuelve a intentarlo en unos segundos.</p>}
          </Notice>
        ) : state.status === "ok" ? (
          <Card
            title="Resultado"
            subtitle={
              <span className="tabular">
                {state.result.modelo} · {(state.result.latencia_ms / 1000).toLocaleString("es-CL", { maximumFractionDigits: 1 })} s
                {state.result.costo_estimado_usd != null &&
                  ` · US$ ${state.result.costo_estimado_usd.toLocaleString("es-CL", { maximumSignificantDigits: 2 })}`}
              </span>
            }
          >
            {state.result.avisos.length > 0 && (
              <div className="mb-4">
                <Notice tone="warning">
                  {state.result.avisos.map((a) => (
                    <p key={a}>{a}</p>
                  ))}
                </Notice>
              </div>
            )}
            <ClassificationView
              classification={state.result.clasificacion}
              momentum={state.result.momentum}
              categories={categories}
            />
          </Card>
        ) : (
          <div className="rounded-lg border border-dashed border-axis px-6 py-10 text-center text-sm text-ink-2">
            El resultado aparece aquí: las categorías, la cita que respalda cada una y el momentum
            de la reunión.
          </div>
        )}
      </div>
    </div>
  );
}

"use client";

import { useState, type ReactNode } from "react";

/** Alterna entre el gráfico y su tabla (accesibilidad y lectura exacta). */
export function ViewToggle({ chart, table, label }: { chart: ReactNode; table: ReactNode; label: string }) {
  const [view, setView] = useState<"chart" | "table">("chart");
  return (
    <div>
      <div role="group" aria-label={`Vista de ${label}`} className="mb-3 flex justify-end">
        <div className="inline-flex rounded-md bg-black/[0.04] p-0.5 text-xs">
          {(["chart", "table"] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              onClick={() => setView(v)}
              className={`rounded px-2.5 py-1 ${view === v ? "bg-surface font-medium shadow-sm" : "text-ink-2 hover:text-ink"}`}
            >
              {v === "chart" ? "Gráfico" : "Tabla"}
            </button>
          ))}
        </div>
      </div>
      {view === "chart" ? chart : table}
    </div>
  );
}

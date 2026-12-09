"use client";

import { useState } from "react";
import { DataTable } from "@/components/ui";
import { ci, pct, ratio } from "@/lib/format";
import type { Heatmap as HeatmapData, Rate } from "@/lib/types";
import { ViewToggle } from "./view-toggle";

// Rampa secuencial azul 100 → 700: más oscuro = más conversión.
const RAMP = [
  "#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
  "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e",
];
const MIN_N = 5;

function fill(tasa: number) {
  const i = Math.round(tasa * (RAMP.length - 1));
  return { background: RAMP[i], dark: i >= 7 };
}

interface Props {
  data: HeatmapData;
  rowsTitle: string;
  columnsTitle: string;
}

export function Heatmap({ data, rowsTitle, columnsTitle }: Props) {
  const [active, setActive] = useState<string | null>(null);
  const cell = new Map(data.celdas.map((c) => [`${c.fila}|${c.columna}`, c.conversion]));

  const chart = (
    <div className="overflow-x-auto">
      <div
        className="grid min-w-[520px] gap-[2px] text-sm"
        style={{ gridTemplateColumns: `minmax(7rem, 9rem) repeat(${data.columnas.length}, minmax(5.5rem, 1fr))` }}
        onMouseLeave={() => setActive(null)}
      >
        <span className="self-end pb-1 text-xs text-ink-2">
          {rowsTitle} ↓ · {columnsTitle} →
        </span>
        {data.columnas.map((c) => (
          <span key={c.valor} className="self-end px-1 pb-1 text-xs leading-tight text-ink-2">
            {c.etiqueta}
          </span>
        ))}
        {data.filas.map((row) => (
          <Row
            key={row.valor}
            label={row.etiqueta}
            cells={data.columnas.map((col) => ({
              key: `${row.valor}|${col.valor}`,
              colLabel: col.etiqueta,
              rate: cell.get(`${row.valor}|${col.valor}`),
            }))}
            active={active}
            setActive={setActive}
          />
        ))}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-ink-2">
        <span className="inline-flex items-center gap-2">
          0%
          <span
            aria-hidden
            className="inline-block h-2.5 w-32 rounded-sm"
            style={{ background: `linear-gradient(to right, ${RAMP.join(", ")})` }}
          />
          100% de cierre
        </span>
        <span className="inline-flex items-center gap-2">
          <span aria-hidden className="inline-block size-3.5 rounded-sm bg-blue-200" style={{ outline: FEW_OUTLINE("#191919"), outlineOffset: -3 }} />
          Borde punteado: menos de {MIN_N} reuniones, no leer como tendencia
        </span>
      </div>
    </div>
  );

  const table = (
    <DataTable
      caption={`Conversión por ${rowsTitle} y ${columnsTitle}`}
      columns={[
        { label: rowsTitle },
        { label: columnsTitle },
        { label: "Cerradas", align: "right" },
        { label: "Tasa", align: "right" },
        { label: "IC 95 %", align: "right" },
      ]}
      rows={data.filas.flatMap((r) =>
        data.columnas.map((c) => {
          const rate = cell.get(`${r.valor}|${c.valor}`);
          return [
            r.etiqueta,
            c.etiqueta,
            rate ? ratio(rate) : "0/0",
            rate ? pct(rate.tasa) : "—",
            rate && rate.n > 0 ? ci(rate) : "—",
          ];
        }),
      )}
    />
  );

  return <ViewToggle chart={chart} table={table} label="mapa de calor" />;
}

const FEW_OUTLINE = (color: string) => `1.5px dashed ${color}`;

function Row({
  label,
  cells,
  active,
  setActive,
}: {
  label: string;
  cells: { key: string; colLabel: string; rate: Rate | undefined }[];
  active: string | null;
  setActive: (key: string | null) => void;
}) {
  return (
    <>
      <span className="flex items-center pr-2 text-ink">{label}</span>
      {cells.map(({ key, colLabel, rate }) => {
        if (!rate || rate.n === 0 || rate.tasa === null) {
          return (
            <span
              key={key}
              className="flex h-16 items-center justify-center rounded-sm bg-black/[0.03] text-xs text-ink-2"
              title={`${label} · ${colLabel}: sin reuniones`}
            >
              —
            </span>
          );
        }
        const { background, dark } = fill(rate.tasa);
        const few = rate.n < MIN_N;
        const open = active === key;
        return (
          <span
            key={key}
            tabIndex={0}
            aria-label={`${label}, ${colLabel}: ${pct(rate.tasa)} (${ratio(rate)})`}
            onMouseEnter={() => setActive(key)}
            onFocus={() => setActive(key)}
            onBlur={() => setActive(null)}
            className={`relative flex h-16 flex-col items-center justify-center rounded-sm shadow-[inset_0_0_0_1px_rgba(11,11,11,0.06)] outline-none ${
              open ? "ring-2 ring-ink ring-offset-1" : ""
            }`}
            style={{
              background,
              color: dark ? "#ffffff" : "#191919",
              outline: few ? FEW_OUTLINE(dark ? "rgba(255,255,255,0.8)" : "rgba(25,25,25,0.6)") : undefined,
              outlineOffset: few ? -5 : undefined,
            }}
          >
            <span className="tabular text-base font-semibold">{pct(rate.tasa)}</span>
            <span className="tabular text-[11px] opacity-80">n = {rate.n}{few && " · pocos casos"}</span>
            {open && (
              <span
                role="tooltip"
                className="pointer-events-none absolute top-full left-1/2 z-20 mt-2 w-56 -translate-x-1/2 rounded-md bg-surface p-3 text-left text-xs text-ink shadow-[0_0_0_1px_var(--color-hairline),0_8px_24px_rgba(0,0,0,0.12)]"
              >
                <span className="block font-semibold">
                  {label} · {colLabel}
                </span>
                <span className="tabular mt-1 block">
                  {pct(rate.tasa)} cerraron ({rate.cerradas} de {rate.n})
                </span>
                <span className="tabular block text-ink-2">IC 95 %: {ci(rate)}</span>
                {few && <span className="mt-1 block text-ink-2">Menos de {MIN_N} reuniones: es una anécdota, no una tendencia.</span>}
              </span>
            )}
          </span>
        );
      })}
    </>
  );
}

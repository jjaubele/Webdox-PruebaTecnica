"use client";

import { useState } from "react";
import { EvidenceChip, DataTable } from "@/components/ui";
import { ci, pct, pValue, ratio } from "@/lib/format";
import type { Evidence, Rate } from "@/lib/types";
import { ViewToggle } from "./view-toggle";

export interface BarRow {
  key: string;
  label: string;
  rate: Rate;
  evidence?: Evidence;
  lift?: number | null;
  p?: number | null;
  q?: number | null;
  share?: number;
}

interface Props {
  rows: BarRow[];
  /** Conversión general: línea de referencia. */
  reference: number | null;
  caption: string;
  /** Texto de la línea de referencia. */
  referenceLabel?: string;
}

const TICKS = [0, 0.25, 0.5, 0.75, 1];

function x(value: number) {
  return `${Math.max(0, Math.min(1, value)) * 100}%`;
}

function Tooltip({ row, referenceLabel }: { row: BarRow; referenceLabel: string }) {
  const { rate } = row;
  return (
    <div
      role="tooltip"
      className="pointer-events-none absolute top-full z-20 mt-1 w-64 rounded-md bg-surface p-3 text-xs shadow-[0_0_0_1px_var(--color-hairline),0_8px_24px_rgba(0,0,0,0.12)]"
      style={{ left: `min(${x(rate.tasa ?? 0)}, calc(100% - 16rem))` }}
    >
      <p className="font-semibold text-ink">{row.label}</p>
      <p className="tabular mt-1 text-ink">
        <span className="text-base font-semibold">{pct(rate.tasa)}</span> cerraron ({rate.cerradas} de{" "}
        {rate.n})
      </p>
      <dl className="tabular mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-ink-2">
        <dt>IC 95 %</dt>
        <dd className="text-ink">{ci(rate)}</dd>
        {row.lift != null && (
          <>
            <dt>Frente al resto</dt>
            <dd className="text-ink">×{row.lift.toLocaleString("es-CL", { maximumFractionDigits: 2 })}</dd>
          </>
        )}
        {row.p !== undefined && (
          <>
            <dt>p / q</dt>
            <dd className="text-ink">
              {pValue(row.p ?? null)} / {pValue(row.q ?? null)}
            </dd>
          </>
        )}
        {row.share !== undefined && (
          <>
            <dt>Peso en la base</dt>
            <dd className="text-ink">{pct(row.share)}</dd>
          </>
        )}
      </dl>
      <p className="mt-2 text-ink-2">Línea punteada: {referenceLabel}.</p>
    </div>
  );
}

/**
 * Conversión por grupo: barra = tasa, bigote = intervalo de Wilson al 95 %,
 * línea punteada = conversión general. Una sola serie, un solo eje (0–100 %).
 */
export function ConversionBars({ rows, reference, caption, referenceLabel }: Props) {
  const [active, setActive] = useState<string | null>(null);
  const refLabel = referenceLabel ?? `conversión general (${pct(reference)})`;

  const chart = (
    <div className="text-sm" onMouseLeave={() => setActive(null)}>
      {rows.map((row) => {
        const { rate } = row;
        const thin = row.evidence === "muestra_insuficiente";
        const [lo, hi] = rate.ic95;
        const open = active === row.key;
        return (
          <div
            key={row.key}
            tabIndex={0}
            aria-label={`${row.label}: ${pct(rate.tasa)} (${ratio(rate)}), IC 95 % ${ci(rate)}`}
            onMouseEnter={() => setActive(row.key)}
            onFocus={() => setActive(row.key)}
            onBlur={() => setActive(null)}
            className={`grid grid-cols-[minmax(6rem,9rem)_minmax(8rem,1fr)_4.5rem] items-center gap-3 rounded px-1 outline-none sm:grid-cols-[minmax(7rem,12rem)_minmax(10rem,1fr)_4.5rem_8.5rem] ${
              open ? "bg-black/[0.03]" : ""
            } focus-visible:ring-2 focus-visible:ring-series/40`}
          >
            <span className="truncate py-1.5 text-ink" title={row.label}>
              {row.label}
            </span>
            <div className="relative h-8">
              {TICKS.map((t) => (
                <span
                  key={t}
                  aria-hidden
                  className={`absolute inset-y-0 w-px ${t === 0 ? "bg-axis" : "bg-grid"}`}
                  style={{ left: x(t) }}
                />
              ))}
              {reference !== null && (
                <span
                  aria-hidden
                  className="absolute inset-y-0 z-10 border-l border-dashed border-ink/60"
                  style={{ left: x(reference) }}
                />
              )}
              {rate.tasa !== null && (
                <span
                  aria-hidden
                  className={`absolute top-1/2 left-0 h-[18px] -translate-y-1/2 rounded-r-[4px] ${
                    thin ? "bg-series-soft" : "bg-series"
                  }`}
                  style={{ width: x(rate.tasa) }}
                />
              )}
              {rate.n > 0 && (
                <span aria-hidden className="absolute top-1/2 z-10 h-2.5 -translate-y-1/2" style={{ left: x(lo), width: `calc(${x(hi)} - ${x(lo)})` }}>
                  <span className="absolute top-1/2 h-[1.5px] w-full -translate-y-1/2 bg-ink/70" />
                  <span className="absolute inset-y-0 left-0 w-[1.5px] bg-ink/70" />
                  <span className="absolute inset-y-0 right-0 w-[1.5px] bg-ink/70" />
                </span>
              )}
              {open && <Tooltip row={row} referenceLabel={refLabel} />}
            </div>
            <span className="tabular text-right whitespace-nowrap">
              <span className="font-semibold">{pct(rate.tasa)}</span>{" "}
              <span className="text-xs text-ink-2">{ratio(rate)}</span>
            </span>
            {row.evidence && (
              <span className="hidden sm:block">
                <EvidenceChip evidence={row.evidence} />
              </span>
            )}
          </div>
        );
      })}
      <div
        aria-hidden
        className="grid grid-cols-[minmax(6rem,9rem)_minmax(8rem,1fr)_4.5rem] gap-3 px-1 sm:grid-cols-[minmax(7rem,12rem)_minmax(10rem,1fr)_4.5rem_8.5rem]"
      >
        <span />
        <div className="tabular relative h-5 text-[11px] text-ink-2">
          {TICKS.map((t) => (
            <span
              key={t}
              className="absolute top-1 whitespace-nowrap"
              style={{
                left: x(t),
                transform: t === 0 ? "none" : t === 1 ? "translateX(-100%)" : "translateX(-50%)",
              }}
            >
              {Math.round(t * 100)}%
            </span>
          ))}
        </div>
      </div>
      <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-2">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-4 rounded-r-[2px] bg-series" aria-hidden /> Tasa de cierre
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="relative inline-block h-2.5 w-4" aria-hidden>
            <span className="absolute top-1/2 h-[1.5px] w-full bg-ink/70" />
            <span className="absolute inset-y-0 left-0 w-[1.5px] bg-ink/70" />
            <span className="absolute inset-y-0 right-0 w-[1.5px] bg-ink/70" />
          </span>
          IC 95 %
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-3 border-l border-dashed border-ink/60" aria-hidden /> {refLabel}
        </span>
      </p>
    </div>
  );

  const table = (
    <DataTable
      caption={caption}
      columns={[
        { label: "Grupo" },
        { label: "Cerradas", align: "right" },
        { label: "Tasa", align: "right" },
        { label: "IC 95 %", align: "right" },
        { label: "Lift", align: "right" },
        { label: "p", align: "right" },
        { label: "q", align: "right" },
        { label: "Evidencia" },
      ]}
      rows={rows.map((r) => [
        r.label,
        ratio(r.rate),
        pct(r.rate.tasa),
        ci(r.rate),
        r.lift != null ? `×${r.lift.toLocaleString("es-CL", { maximumFractionDigits: 2 })}` : "—",
        pValue(r.p ?? null),
        pValue(r.q ?? null),
        r.evidence ? <EvidenceChip key="e" evidence={r.evidence} /> : "—",
      ])}
    />
  );

  return <ViewToggle chart={chart} table={table} label={caption} />;
}

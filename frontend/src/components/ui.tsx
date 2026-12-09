import type { ReactNode } from "react";
import type { ApiError } from "@/lib/api";
import type { Evidence } from "@/lib/types";

export function PageHeader({ title, lead }: { title: string; lead?: ReactNode }) {
  return (
    <header className="mb-6 max-w-3xl">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      {lead && <p className="mt-2 text-[15px] leading-relaxed text-ink-2">{lead}</p>}
    </header>
  );
}

export function Card({
  title,
  subtitle,
  actions,
  children,
  className = "",
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`rounded-lg bg-surface p-5 shadow-[0_0_0_1px_var(--color-hairline)] ${className}`}
    >
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div className="max-w-2xl">
            {title && <h2 className="text-base font-semibold">{title}</h2>}
            {subtitle && <p className="mt-1 text-sm text-ink-2">{subtitle}</p>}
          </div>
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

const EVIDENCE: Record<Evidence, { label: string; icon: string; className: string }> = {
  significativa: {
    label: "Significativa",
    icon: "●",
    className: "bg-ink text-white",
  },
  indicio: {
    label: "Indicio",
    icon: "◐",
    className: "bg-blue-100 text-blue-700",
  },
  no_concluyente: {
    label: "No concluyente",
    icon: "○",
    className: "bg-black/[0.05] text-ink-2",
  },
  muestra_insuficiente: {
    label: "n < 5",
    icon: "·",
    className: "bg-transparent text-ink-2 shadow-[inset_0_0_0_1px_var(--color-grid)]",
  },
};

const EVIDENCE_HELP: Record<Evidence, string> = {
  significativa: "q < 0,05 tras corregir por comparaciones múltiples.",
  indicio: "p < 0,05, pero no resiste la corrección por comparaciones múltiples.",
  no_concluyente: "La diferencia con el resto cabe en lo que produce el azar.",
  muestra_insuficiente: "Menos de 5 reuniones en el grupo o en el resto: sin veredicto.",
};

export function EvidenceChip({ evidence }: { evidence: Evidence }) {
  const e = EVIDENCE[evidence];
  return (
    <span
      title={EVIDENCE_HELP[evidence]}
      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ${e.className}`}
    >
      <span aria-hidden>{e.icon}</span>
      {e.label}
    </span>
  );
}

export function Notice({
  tone = "info",
  title,
  children,
}: {
  tone?: "info" | "warning" | "critical";
  title?: string;
  children: ReactNode;
}) {
  const styles = {
    info: { bar: "bg-series", icon: "i" },
    warning: { bar: "bg-warning", icon: "!" },
    critical: { bar: "bg-critical", icon: "×" },
  }[tone];
  return (
    <div
      role={tone === "critical" ? "alert" : "note"}
      className="flex gap-3 overflow-hidden rounded-lg bg-surface p-4 pl-0 shadow-[0_0_0_1px_var(--color-hairline)]"
    >
      <span className={`w-1 shrink-0 rounded-r ${styles.bar}`} aria-hidden />
      <span
        aria-hidden
        className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-black/[0.06] text-xs font-bold"
      >
        {styles.icon}
      </span>
      <div className="min-w-0 text-sm leading-relaxed">
        {title && <p className="font-semibold">{title}</p>}
        <div className="text-ink-2">{children}</div>
      </div>
    </div>
  );
}

/** Aviso cuando la API falla: la página sigue en pie y explica qué pasó. */
export function ApiErrorNotice({ error }: { error: ApiError }) {
  const down = error.status === 0;
  return (
    <Notice tone="critical" title={down ? "La API de análisis no está disponible" : "No se pudieron cargar los datos"}>
      <p>{error.message}</p>
      {down ? (
        <p className="mt-1">
          Revisa que el backend esté corriendo (<code className="font-mono text-xs">uvicorn app.main:app</code>)
          y que <code className="font-mono text-xs">API_URL</code> apunte a él. Luego recarga la página.
        </p>
      ) : (
        error.retryable && <p className="mt-1">Es un error temporal: recarga la página en unos segundos.</p>
      )}
    </Notice>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-axis px-6 py-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1 text-sm text-ink-2">{children}</div>}
    </div>
  );
}

export function StatTile({
  label,
  value,
  detail,
}: {
  label: string;
  value: ReactNode;
  detail?: ReactNode;
}) {
  return (
    <div className="rounded-lg bg-surface p-4 shadow-[0_0_0_1px_var(--color-hairline)]">
      <p className="text-xs text-ink-2">{label}</p>
      <p className="tabular mt-1 text-2xl font-semibold">{value}</p>
      {detail && <p className="mt-1 text-xs text-ink-2">{detail}</p>}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`animate-pulse rounded-lg bg-black/[0.05] ${className}`} />;
}

/** Tabla accesible que acompaña a cada gráfico. */
export function DataTable({
  caption,
  columns,
  rows,
}: {
  caption: string;
  columns: { label: string; align?: "left" | "right" }[];
  rows: ReactNode[][];
}) {
  return (
    <div className="overflow-x-auto">
      <table className="tabular w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-grid text-xs text-ink-2">
            {columns.map((c) => (
              <th
                key={c.label}
                scope="col"
                className={`px-2 py-2 font-medium ${c.align === "right" ? "text-right" : "text-left"}`}
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-b border-grid last:border-0">
              {row.map((cell, j) => (
                <td
                  key={j}
                  className={`px-2 py-2 ${columns[j]?.align === "right" ? "text-right" : "text-left"}`}
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

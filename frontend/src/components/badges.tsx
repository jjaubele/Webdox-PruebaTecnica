import type { Severity } from "@/lib/types";

/** Resultado de la reunión: ícono + texto, nunca solo color. */
export function OutcomeBadge({ cierre }: { cierre: number | null }) {
  if (cierre === 1) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-good/10 px-2 py-0.5 text-xs font-medium whitespace-nowrap text-good-text">
        <span aria-hidden>✓</span> Cerrada
      </span>
    );
  }
  if (cierre === 0) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-black/[0.05] px-2 py-0.5 text-xs whitespace-nowrap text-ink-2">
        <span aria-hidden>–</span> No cerrada
      </span>
    );
  }
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs whitespace-nowrap text-ink-2 shadow-[inset_0_0_0_1px_var(--color-grid)]"
      title="El valor de Cierre en el CSV no se pudo interpretar: queda fuera de las tasas."
    >
      <span aria-hidden>?</span> Desconocido
    </span>
  );
}

const SEVERITY: Record<Severity, { label: string; icon: string; dot: string }> = {
  info: { label: "Corregido", icon: "i", dot: "bg-series" },
  warning: { label: "Advertencia", icon: "!", dot: "bg-warning" },
  error: { label: "Afecta el análisis", icon: "×", dot: "bg-critical" },
};

export function SeverityIcon({ severity }: { severity: Severity }) {
  const s = SEVERITY[severity];
  return (
    <span
      aria-hidden
      className={`flex size-4 items-center justify-center rounded-full text-[10px] font-bold ${s.dot} ${
        severity === "warning" ? "text-ink" : "text-white"
      }`}
    >
      {s.icon}
    </span>
  );
}

export function SeverityBadge({ severity, count }: { severity: Severity; count?: number }) {
  const s = SEVERITY[severity];
  return (
    <span className="inline-flex items-center gap-1.5 text-xs whitespace-nowrap text-ink-2">
      <span
        aria-hidden
        className={`flex size-4 items-center justify-center rounded-full text-[10px] font-bold ${s.dot} ${
          severity === "warning" ? "text-ink" : "text-white"
        }`}
      >
        {s.icon}
      </span>
      {count !== undefined ? `${count} · ${s.label.toLowerCase()}` : s.label}
    </span>
  );
}

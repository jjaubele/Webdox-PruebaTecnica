import type { MomentumLevel } from "@/lib/types";

const LEVEL: Record<MomentumLevel, string> = { alto: "Alto", medio: "Medio", bajo: "Bajo" };

/** Medidor de 0 a 6 en segmentos: lectura rápida del momentum de una reunión. */
export function MomentumMeter({
  score,
  max = 6,
  level,
}: {
  score: number;
  max?: number;
  level: MomentumLevel;
}) {
  return (
    <span
      className="inline-flex items-center gap-2"
      role="img"
      aria-label={`Momentum ${LEVEL[level].toLowerCase()}: ${score} de ${max}`}
    >
      <span className="flex gap-[2px]" aria-hidden>
        {Array.from({ length: max }, (_, i) => (
          <span
            key={i}
            className={`h-2.5 w-3 first:rounded-l-sm last:rounded-r-sm ${i < score ? "bg-series" : "bg-grid"}`}
          />
        ))}
      </span>
      <span className="tabular text-xs text-ink-2">
        {LEVEL[level]} · {score}/{max}
      </span>
    </span>
  );
}

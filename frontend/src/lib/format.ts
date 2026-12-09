import type { Categories, Rate } from "./types";

const pct0 = new Intl.NumberFormat("es-CL", { style: "percent", maximumFractionDigits: 0 });

export function pct(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : pct0.format(value);
}

const pct1f = new Intl.NumberFormat("es-CL", { style: "percent", maximumFractionDigits: 1 });

/** Con un decimal: para exactitudes cercanas a 100 %, donde redondear engaña (99,7 % ≠ 100 %). */
export function pct1(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  // Nunca mostrar 100 % si no es exactamente 100 %.
  const v = value < 1 && value > 0.9995 ? 0.999 : value;
  return pct1f.format(v);
}

/** «39–64 %»: el intervalo de confianza, compacto. */
export function ci(rate: Rate): string {
  const [lo, hi] = rate.ic95;
  return `${Math.round(lo * 100)}–${Math.round(hi * 100)}%`;
}

export function ratio(rate: Rate): string {
  return `${rate.cerradas}/${rate.n}`;
}

export function pValue(p: number | null): string {
  if (p === null) return "—";
  if (p < 0.001) return "< 0,001";
  return p.toLocaleString("es-CL", { maximumFractionDigits: 3, minimumFractionDigits: 3 });
}

const dateFmt = new Intl.DateTimeFormat("es-CL", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

export function date(iso: string | null): string {
  if (!iso) return "Sin fecha";
  return dateFmt.format(new Date(`${iso}T00:00:00Z`));
}

/** Etiqueta legible de un valor de categoría, según /api/categories. */
export function makeLabeler(categories: Categories | null) {
  const byField = new Map(categories?.campos.map((c) => [c.field, c]) ?? []);
  return (field: string, value: string): string =>
    byField.get(field)?.values[value]?.label ?? value.replaceAll("_", " ");
}

export type Labeler = ReturnType<typeof makeLabeler>;

export function meetings(n: number): string {
  return n === 1 ? "reunión" : "reuniones";
}

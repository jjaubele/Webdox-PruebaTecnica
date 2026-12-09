import type { SelectFilter } from "@/components/filter-bar";
import type { Categories } from "./types";

const RESULTADO = [
  { value: "cerrada", label: "Cerrada" },
  { value: "no_cerrada", label: "No cerrada" },
  { value: "desconocido", label: "Resultado desconocido" },
];

function fieldFilter(categories: Categories, field: string, label?: string): SelectFilter | null {
  const meta = categories.campos.find((c) => c.field === field);
  if (!meta) return null;
  return {
    key: field,
    label: label ?? meta.label,
    options: Object.entries(meta.values).map(([value, v]) => ({ value, label: v.label })),
  };
}

/** Filtros por defecto del dashboard, con las etiquetas que define el backend. */
export function standardFilters(
  categories: Categories,
  { resultado = true }: { resultado?: boolean } = {},
): SelectFilter[] {
  const filters: (SelectFilter | null)[] = [
    {
      key: "vendedor",
      label: "Vendedor",
      options: categories.vendedores.map((v) => ({ value: v, label: v })),
    },
    resultado ? { key: "resultado", label: "Resultado", options: RESULTADO } : null,
    fieldFilter(categories, "industria"),
    fieldFilter(categories, "urgencia"),
    fieldFilter(categories, "acceso_decisor", "Decisor"),
    fieldFilter(categories, "objecion_principal", "Objeción"),
    {
      key: "momentum",
      label: "Momentum",
      options: Object.entries(categories.momentum.niveles).map(([value, label]) => ({
        value,
        label,
      })),
    },
  ];
  return filters.filter((f): f is SelectFilter => f !== null);
}

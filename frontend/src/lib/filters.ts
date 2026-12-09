// Filtros del dashboard: viven en la URL para que una vista filtrada se pueda compartir.

export type SearchParams = Record<string, string | string[] | undefined>;

/** Claves que el backend acepta (MeetingFilters). Cualquier otra se descarta. */
export const FILTER_KEYS = [
  "q",
  "vendedor",
  "desde",
  "hasta",
  "resultado",
  "industria",
  "dolor_principal",
  "urgencia",
  "detonante",
  "acceso_decisor",
  "rol_interlocutor",
  "objecion_principal",
  "siguiente_paso",
  "senal_de_compra",
  "momentum",
] as const;

export type FilterKey = (typeof FILTER_KEYS)[number];

/** Convierte los searchParams de la página en la query que se manda al backend. */
export function toApiQuery(params: SearchParams, extra: string[] = []): URLSearchParams {
  const allowed = new Set<string>([...FILTER_KEYS, ...extra]);
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (!allowed.has(key) || value === undefined) continue;
    for (const v of Array.isArray(value) ? value : [value]) {
      if (v.trim() !== "") query.append(key, v.trim());
    }
  }
  return query;
}

export function countActive(params: SearchParams): number {
  return FILTER_KEYS.filter((key) => {
    const value = params[key];
    return Array.isArray(value) ? value.length > 0 : Boolean(value);
  }).length;
}

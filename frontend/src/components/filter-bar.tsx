"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

export interface FilterOption {
  value: string;
  label: string;
}

export interface SelectFilter {
  key: string;
  label: string;
  options: FilterOption[];
}

interface Props {
  selects: SelectFilter[];
  /** Muestra los campos de fecha. */
  dates?: boolean;
  /** Placeholder del buscador; sin él no hay buscador. */
  searchPlaceholder?: string;
}

const control =
  "h-9 rounded-md border border-hairline bg-surface px-2.5 text-sm text-ink outline-none " +
  "focus-visible:ring-2 focus-visible:ring-series/40";

/**
 * Fila única de filtros sobre los gráficos. El estado vive en la URL, así una vista
 * filtrada se puede compartir y el botón «atrás» funciona.
 */
export function FilterBar({ selects, dates = true, searchPlaceholder }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [pending, startTransition] = useTransition();
  const [q, setQ] = useState(params.get("q") ?? "");
  const lastPushedQ = useRef(params.get("q") ?? "");

  function update(changes: Record<string, string | null>) {
    const next = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    const qs = next.toString();
    startTransition(() => router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false }));
  }

  // Búsqueda con espera corta para no pedir una página por tecla.
  useEffect(() => {
    if (q === lastPushedQ.current) return;
    const id = setTimeout(() => {
      lastPushedQ.current = q;
      update({ q: q.trim() || null });
    }, 350);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const keys = [...selects.map((s) => s.key), "q", "desde", "hasta"];
  const active = keys.filter((k) => params.get(k)).length;

  return (
    <div
      role="search"
      aria-label="Filtros"
      aria-busy={pending}
      className="mb-6 flex flex-wrap items-end gap-2 rounded-lg bg-surface p-3 shadow-[0_0_0_1px_var(--color-hairline)]"
    >
      {searchPlaceholder && (
        <label className="flex min-w-48 flex-1 flex-col gap-1">
          <span className="text-xs text-ink-2">Buscar</span>
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={searchPlaceholder}
            className={control}
          />
        </label>
      )}
      {selects.map((filter) => (
        <label key={filter.key} className="flex flex-col gap-1">
          <span className="text-xs text-ink-2">{filter.label}</span>
          <select
            value={params.get(filter.key) ?? ""}
            onChange={(e) => update({ [filter.key]: e.target.value || null })}
            className={`${control} max-w-48 pr-7`}
          >
            <option value="">Todos</option>
            {filter.options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
      ))}
      {dates && (
        <>
          <label className="flex flex-col gap-1">
            <span className="text-xs text-ink-2">Desde</span>
            <input
              type="date"
              value={params.get("desde") ?? ""}
              onChange={(e) => update({ desde: e.target.value || null })}
              className={control}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs text-ink-2">Hasta</span>
            <input
              type="date"
              value={params.get("hasta") ?? ""}
              onChange={(e) => update({ hasta: e.target.value || null })}
              className={control}
            />
          </label>
        </>
      )}
      <div className="ml-auto flex h-9 items-center gap-3 text-sm">
        {pending && <span className="text-ink-2">Actualizando…</span>}
        {active > 0 && (
          <button
            type="button"
            onClick={() => {
              setQ("");
              lastPushedQ.current = "";
              startTransition(() => router.replace(pathname, { scroll: false }));
            }}
            className="rounded-md px-2 py-1 text-series hover:bg-series/10"
          >
            Limpiar {active === 1 ? "1 filtro" : `${active} filtros`}
          </button>
        )}
      </div>
    </div>
  );
}

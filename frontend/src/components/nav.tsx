"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { FILTER_KEYS } from "@/lib/filters";

const ITEMS = [
  { href: "/", label: "Resumen", hint: "Conversión y hallazgos" },
  { href: "/que-mueve-la-venta", label: "Qué mueve la venta", hint: "Conversión por categoría" },
  { href: "/agenda", label: "Agenda del lunes", hint: "Dónde enfocarse" },
  { href: "/vendedores", label: "Vendedores", hint: "Conversión y mezcla por persona" },
  { href: "/reuniones", label: "Explorador", hint: "Cada reunión y su evidencia" },
  { href: "/preguntar", label: "Pregúntale a los datos", hint: "Respuestas con fuente", global: true },
  { href: "/clasificar", label: "Clasificar reunión", hint: "Probar el modelo en vivo", global: true },
  { href: "/calidad", label: "Calidad de datos", hint: "Problemas y decisiones", global: true },
  { href: "/validacion", label: "Validación del LLM", hint: "Qué tan bien clasifica", global: true },
] as const satisfies readonly { href: string; label: string; hint: string; global?: boolean }[];

function NavList({ pathname, query }: { pathname: string | null; query: string }) {
  return (
    <nav aria-label="Secciones" className="px-3 pb-4">
      <ul className="flex gap-1 overflow-x-auto lg:flex-col">
        {ITEMS.map((item) => {
          const active = item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
          return (
            <li key={item.href}>
              <Link
                href={query && !("global" in item) ? `${item.href}?${query}` : item.href}
                aria-current={active ? "page" : undefined}
                className={`block rounded-md px-3 py-2 text-sm whitespace-nowrap transition-colors ${
                  active
                    ? "bg-surface font-semibold shadow-[0_0_0_1px_var(--color-hairline)]"
                    : "text-ink-2 hover:bg-black/[0.04] hover:text-ink"
                }`}
              >
                {item.label}
                <span className="hidden text-xs font-normal text-ink-2 lg:block">{item.hint}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** Navegación que conserva los filtros activos al cambiar de sección. */
export function Nav() {
  const pathname = usePathname();
  const params = useSearchParams();
  // Solo se arrastran los filtros, no el estado propio de una vista (orden, reunión abierta).
  const kept = new URLSearchParams();
  for (const key of FILTER_KEYS) params.getAll(key).forEach((v) => kept.append(key, v));
  const query = kept.toString();
  return <NavList pathname={pathname} query={query} />;
}

export function NavFallback() {
  return <NavList pathname={null} query="" />;
}

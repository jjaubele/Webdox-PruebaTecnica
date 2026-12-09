"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

const ITEMS = [
  { href: "/", label: "Resumen", hint: "Conversión y hallazgos" },
  { href: "/que-mueve-la-venta", label: "Qué mueve la venta", hint: "Conversión por categoría" },
  { href: "/agenda", label: "Agenda del lunes", hint: "Dónde enfocarse" },
] as const;

function NavList({ pathname, query }: { pathname: string | null; query: string }) {
  return (
    <nav aria-label="Secciones" className="px-3 pb-4">
      <ul className="flex gap-1 overflow-x-auto lg:flex-col">
        {ITEMS.map((item) => {
          const active = item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
          return (
            <li key={item.href}>
              <Link
                href={query ? `${item.href}?${query}` : item.href}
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
  const query = useSearchParams().toString();
  return <NavList pathname={pathname} query={query} />;
}

export function NavFallback() {
  return <NavList pathname={null} query="" />;
}

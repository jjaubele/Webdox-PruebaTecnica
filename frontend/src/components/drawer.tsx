"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";

/**
 * Panel lateral controlado por la URL (?id=…): se puede compartir, y «atrás» o Escape
 * lo cierran sin perder los filtros de la tabla.
 */
export function Drawer({ closeHref, title, children }: { closeHref: string; title: string; children: ReactNode }) {
  const router = useRouter();
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") router.replace(closeHref, { scroll: false });
    };
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    panel.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
    };
  }, [closeHref, router]);

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <Link
        href={closeHref}
        scroll={false}
        replace
        aria-label="Cerrar detalle"
        className="absolute inset-0 bg-black/25"
      />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        className="relative flex h-full w-full max-w-3xl flex-col bg-plane shadow-2xl outline-none"
      >
        <div className="flex items-center justify-end border-b border-grid bg-surface px-5 py-2">
          <Link
            href={closeHref}
            scroll={false}
            replace
            className="rounded-md px-2 py-1 text-sm text-ink-2 hover:bg-black/[0.05] hover:text-ink"
          >
            Cerrar <span aria-hidden>✕</span>
          </Link>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">{children}</div>
      </div>
    </div>
  );
}

import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { OutcomeBadge, SeverityBadge } from "@/components/badges";
import { ClassificationView } from "@/components/classification-view";
import { Drawer } from "@/components/drawer";
import { StandardFilters } from "@/components/filters-section";
import { MomentumMeter } from "@/components/momentum-meter";
import { Transcript } from "@/components/transcript";
import { ApiErrorNotice, Card, EmptyState, PageHeader, Skeleton } from "@/components/ui";
import { api, load } from "@/lib/api";
import { FILTER_KEYS, toApiQuery, type SearchParams } from "@/lib/filters";
import { date, makeLabeler, type Labeler } from "@/lib/format";
import type { Categories, MeetingSummary } from "@/lib/types";

export const metadata: Metadata = { title: "Explorador" };

const ORDERS = [
  { value: "fecha", label: "Más recientes" },
  { value: "momentum", label: "Momentum" },
  { value: "cliente", label: "Cliente" },
] as const;

export default function Page(props: PageProps<"/reuniones">) {
  return (
    <>
      <PageHeader
        title="Explorador de reuniones"
        lead="Todas las reuniones con su clasificación. Abre una para ver la transcripción, la cita que respalda cada categoría y los problemas de datos que se corrigieron."
      />
      <Suspense fallback={<ExplorerSkeleton />}>
        <Explorer searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}

function single(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

/** URL del explorador con los filtros actuales y los cambios indicados. */
function hrefWith(params: SearchParams, changes: Record<string, string | null>): string {
  const next = new URLSearchParams();
  for (const key of [...FILTER_KEYS, "orden", "id"]) {
    const v = params[key];
    for (const item of Array.isArray(v) ? v : v ? [v] : []) next.append(key, item);
  }
  for (const [key, value] of Object.entries(changes)) {
    if (value) next.set(key, value);
    else next.delete(key);
  }
  const qs = next.toString();
  return qs ? `/reuniones?${qs}` : "/reuniones";
}

async function Explorer({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const params = await searchParams;
  const orden = single(params.orden) ?? "fecha";
  const openId = single(params.id);
  const [categories, list] = await Promise.all([
    load(api.categories()),
    load(api.meetings(toApiQuery(params, ["orden"]))),
  ]);
  if (!categories.ok) return <ApiErrorNotice error={categories.error} />;
  const filters = <StandardFilters categories={categories.data} />;
  if (!list.ok) {
    return (
      <>
        {filters}
        <ApiErrorNotice error={list.error} />
      </>
    );
  }

  const label = makeLabeler(categories.data);
  const { items, total } = list.data;

  return (
    <>
      {filters}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <p className="tabular text-sm text-ink-2">
          {total === 1 ? "1 reunión" : `${total} reuniones`}
        </p>
        <nav aria-label="Orden" className="inline-flex rounded-md bg-black/[0.04] p-0.5 text-xs">
          {ORDERS.map((o) => (
            <Link
              key={o.value}
              href={hrefWith(params, { orden: o.value === "fecha" ? null : o.value })}
              scroll={false}
              replace
              aria-current={orden === o.value ? "true" : undefined}
              className={`rounded px-2.5 py-1 ${
                orden === o.value ? "bg-surface font-medium shadow-sm" : "text-ink-2 hover:text-ink"
              }`}
            >
              {o.label}
            </Link>
          ))}
        </nav>
      </div>

      {items.length === 0 ? (
        <EmptyState title="Ninguna reunión cumple estos filtros">
          Prueba con menos filtros o con otra búsqueda.
        </EmptyState>
      ) : (
        <div className="overflow-x-auto rounded-lg bg-surface shadow-[0_0_0_1px_var(--color-hairline)]">
          <table className="tabular w-full min-w-[1080px] text-sm">
            <caption className="sr-only">Reuniones</caption>
            <thead>
              <tr className="border-b border-grid text-left text-xs text-ink-2">
                {["Fecha", "Cliente", "Vendedor", "Resultado", "Momentum", "Objeción", "Decisor", "Siguiente paso", "Datos"].map(
                  (h) => (
                    <th key={h} scope="col" className="px-3 py-2.5 font-medium">
                      {h}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {items.map((m) => (
                <Row key={m.id} meeting={m} href={hrefWith(params, { id: m.id })} label={label} open={m.id === openId} />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {openId && (
        <Drawer closeHref={hrefWith(params, { id: null })} title={`Reunión ${openId}`}>
          <Suspense fallback={<DetailSkeleton />}>
            <MeetingDetailView id={openId} categories={categories.data} />
          </Suspense>
        </Drawer>
      )}
    </>
  );
}

function Row({
  meeting: m,
  href,
  label,
  open,
}: {
  meeting: MeetingSummary;
  href: string;
  label: Labeler;
  open: boolean;
}) {
  const c = m.categorias;
  const missing = (
    <span className="text-ink-2">
      {m.estado === "sin_reunion" ? "Sin conversación" : m.clasificacion_estado === "error" ? "Error al clasificar" : "—"}
    </span>
  );
  return (
    <tr className={`border-b border-grid last:border-0 hover:bg-black/[0.02] ${open ? "bg-blue-100/40" : ""}`}>
      <td className="px-3 py-2.5 whitespace-nowrap text-ink-2">{date(m.fecha)}</td>
      <td className="min-w-[15rem] px-3 py-2.5">
        <Link href={href} scroll={false} className="font-medium text-ink hover:text-series hover:underline">
          {m.cliente}
        </Link>
        <span className="block text-xs text-ink-2">
          {m.id}
          {m.total_reuniones_cliente > 1 && ` · reunión ${m.n_reunion_cliente} de ${m.total_reuniones_cliente}`}
          {c?.senal_de_compra && " · ✓ señal de compra"}
        </span>
      </td>
      <td className="px-3 py-2.5 whitespace-nowrap">{m.vendedor ?? <span className="text-ink-2">Sin vendedor</span>}</td>
      <td className="px-3 py-2.5">
        <OutcomeBadge cierre={m.cierre} />
      </td>
      <td className="px-3 py-2.5">
        {m.momentum ? <MomentumMeter compact score={m.momentum.puntaje} max={m.momentum.maximo} level={m.momentum.nivel} /> : missing}
      </td>
      <td className="px-3 py-2.5">{c ? label("objecion_principal", c.objecion_principal) : missing}</td>
      <td className="px-3 py-2.5">{c ? label("acceso_decisor", c.acceso_decisor) : null}</td>
      <td className="px-3 py-2.5">{c ? label("siguiente_paso", c.siguiente_paso) : null}</td>
      <td className="px-3 py-2.5">
        {m.severidad_maxima ? <SeverityBadge severity={m.severidad_maxima} count={m.problemas_calidad} /> : <span className="text-ink-2">OK</span>}
      </td>
    </tr>
  );
}

async function MeetingDetailView({ id, categories }: { id: string; categories: Categories }) {
  const result = await load(api.meeting(id));
  if (!result.ok) {
    return result.error.status === 404 ? (
      <EmptyState title={`No existe la reunión ${id}`}>Revisa el enlace o cierra este panel.</EmptyState>
    ) : (
      <ApiErrorNotice error={result.error} />
    );
  }
  const m = result.data;
  const c = m.clasificacion;
  const meta = m.clasificacion_meta;

  return (
    <article className="space-y-6">
      <header>
        <p className="text-xs text-ink-2">
          {m.id}
          {m.total_reuniones_cliente > 1 && ` · reunión ${m.n_reunion_cliente} de ${m.total_reuniones_cliente} con este cliente`}
        </p>
        <h2 className="mt-1 text-xl font-semibold">{m.cliente}</h2>
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-2">
          <OutcomeBadge cierre={m.cierre} />
          <span>{m.vendedor ?? "Sin vendedor"}</span>
          <span>{date(m.fecha)}</span>
          {m.email && <span>{m.email}</span>}
          {m.telefono && <span>{m.telefono}</span>}
        </div>
      </header>

      <section aria-labelledby="clasif">
        <h3 id="clasif" className="mb-3 text-sm font-semibold tracking-wide text-ink-2 uppercase">
          Clasificación del LLM
        </h3>
        {c ? (
          <>
            <ClassificationView classification={c} momentum={m.momentum} categories={categories} />
            {meta && (
              <p className="mt-3 text-xs text-ink-2">
                {meta.modelo} · prompt {meta.prompt_version}
                {meta.latencia_ms != null && ` · ${(meta.latencia_ms / 1000).toLocaleString("es-CL", { maximumFractionDigits: 1 })} s`}
                {meta.intentos > 1 && ` · ${meta.intentos} intentos`}
                {meta.fallback_usado && " · se usó el modelo de respaldo"}
              </p>
            )}
          </>
        ) : (
          <EmptyState
            title={m.estado === "sin_reunion" ? "No hay conversación que clasificar" : "Sin clasificación"}
          >
            {m.estado === "sin_reunion"
              ? "La transcripción está vacía o no tiene diálogo, así que no se envió al modelo."
              : meta?.error ?? "La reunión todavía no se clasifica."}
          </EmptyState>
        )}
      </section>

      <section aria-labelledby="calidad">
        <h3 id="calidad" className="mb-3 text-sm font-semibold tracking-wide text-ink-2 uppercase">
          Calidad de los datos
        </h3>
        {m.problemas.length === 0 ? (
          <p className="text-sm text-ink-2">Sin problemas detectados en esta fila.</p>
        ) : (
          <ul className="space-y-2">
            {m.problemas.map((p, i) => (
              <li key={i} className="rounded-md bg-surface p-3 text-sm shadow-[0_0_0_1px_var(--color-hairline)]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">{p.detail}</span>
                  <SeverityBadge severity={p.severity} />
                </div>
                {p.raw_value && p.field !== "transcripcion" && (
                  <p className="mt-1 text-xs text-ink-2">
                    Valor original en el CSV: <code className="font-mono">{JSON.stringify(p.raw_value)}</code>
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <Card title="Transcripción">
        <Transcript text={m.transcripcion} quotes={c ? Object.values(c.evidencias) : []} />
      </Card>
    </article>
  );
}

function ExplorerSkeleton() {
  return (
    <div className="space-y-4" aria-busy aria-label="Cargando">
      <Skeleton className="h-[72px]" />
      <Skeleton className="h-[480px]" />
    </div>
  );
}

function DetailSkeleton() {
  return (
    <div className="space-y-4" aria-busy aria-label="Cargando">
      <Skeleton className="h-16" />
      <Skeleton className="h-72" />
      <Skeleton className="h-96" />
    </div>
  );
}

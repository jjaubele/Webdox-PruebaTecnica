import type { Metadata } from "next";
import { Suspense, type ReactNode } from "react";
import { StandardFilters } from "@/components/filters-section";
import { MomentumMeter } from "@/components/momentum-meter";
import { MomentumTable } from "@/components/momentum-explainer";
import { ApiErrorNotice, EmptyState, PageHeader, Skeleton } from "@/components/ui";
import { api, load } from "@/lib/api";
import { toApiQuery, type SearchParams } from "@/lib/filters";
import { date, makeLabeler, type Labeler } from "@/lib/format";
import type { AgendaItem } from "@/lib/types";

export const metadata: Metadata = { title: "Agenda del lunes" };

export default function Page(props: PageProps<"/agenda">) {
  return (
    <>
      <PageHeader
        title="Agenda del lunes"
        lead="Oportunidades que aún no cierran, ordenadas por dónde rinde más el tiempo de preventa. La prioridad parte del momentum de la reunión y sube un nivel si el cliente mostró señal de compra; las acciones salen de reglas fijas por objeción, decisor y siguiente paso."
      />
      <Suspense fallback={<AgendaSkeleton />}>
        <Agenda searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}

const GROUPS = [
  { key: "alta", title: "Prioridad alta", icon: "▲", hint: "Momentum alto, o medio con señal de compra." },
  { key: "media", title: "Prioridad media", icon: "■", hint: "Hay tracción, pero falta algo: decisor, urgencia o un siguiente paso firme." },
  { key: "baja", title: "Prioridad baja", icon: "▼", hint: "Poca tracción: mantener el contacto sin invertir mucho tiempo." },
] as const;

async function Agenda({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const query = toApiQuery(await searchParams);
  const [categories, agenda] = await Promise.all([load(api.categories()), load(api.agenda(query))]);
  if (!categories.ok) return <ApiErrorNotice error={categories.error} />;
  const filters = <StandardFilters categories={categories.data} resultado={false} />;
  if (!agenda.ok) {
    return (
      <>
        {filters}
        <ApiErrorNotice error={agenda.error} />
      </>
    );
  }

  const items = agenda.data;
  const label = makeLabeler(categories.data);

  return (
    <>
      {filters}
      <details className="mb-6 rounded-lg bg-surface px-4 py-3 text-sm shadow-[0_0_0_1px_var(--color-hairline)]">
        <summary className="cursor-pointer font-medium select-none">¿Cómo se calcula el momentum?</summary>
        <div className="mt-3">
          <MomentumTable categories={categories.data} />
        </div>
      </details>
      {items.length === 0 ? (
        <EmptyState title="No hay oportunidades abiertas con estos filtros">
          La agenda solo incluye reuniones clasificadas que no terminaron en venta, de clientes que
          todavía no compran.
        </EmptyState>
      ) : (
        <div className="space-y-8">
          {GROUPS.map((group) => {
            const groupItems = items.filter((i) => i.prioridad === group.key);
            if (groupItems.length === 0) return null;
            return (
              <section key={group.key} aria-labelledby={`g-${group.key}`}>
                <div className="mb-3 flex flex-wrap items-baseline gap-x-3">
                  <h2 id={`g-${group.key}`} className="text-base font-semibold">
                    <span aria-hidden className="mr-1.5 text-xs text-ink-2">
                      {group.icon}
                    </span>
                    {group.title} <span className="tabular font-normal text-ink-2">({groupItems.length})</span>
                  </h2>
                  <p className="text-sm text-ink-2">{group.hint}</p>
                </div>
                <ol className="grid gap-3 xl:grid-cols-2">
                  {groupItems.map((item) => (
                    <AgendaCard key={item.meeting_id} item={item} label={label} />
                  ))}
                </ol>
              </section>
            );
          })}
        </div>
      )}
    </>
  );
}

function Tag({ children, strong = false }: { children: ReactNode; strong?: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs whitespace-nowrap ${
        strong ? "bg-blue-100 font-medium text-blue-700" : "bg-black/[0.05] text-ink-2"
      }`}
    >
      {children}
    </span>
  );
}

function AgendaCard({ item, label }: { item: AgendaItem; label: Labeler }) {
  return (
    <li className="flex flex-col rounded-lg bg-surface p-4 shadow-[0_0_0_1px_var(--color-hairline)]">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <h3 className="font-semibold">{item.cliente}</h3>
          <p className="text-sm text-ink-2">
            {item.vendedor ?? "Sin vendedor"} · {date(item.fecha)} · {item.meeting_id}
            {item.cierre === null && " · resultado desconocido"}
          </p>
        </div>
        <MomentumMeter score={item.momentum} level={item.momentum_nivel} />
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {item.senal_de_compra ? <Tag strong>✓ Señal de compra</Tag> : <Tag>Sin señal de compra</Tag>}
        <Tag>{label("acceso_decisor", item.acceso_decisor)}</Tag>
        <Tag>{label("siguiente_paso", item.siguiente_paso)}</Tag>
        {item.objecion !== "ninguna" && (
          <Tag strong={item.objecion_resoluble}>
            Objeción: {item.objecion_etiqueta}
            {item.objecion_resoluble && " · resoluble"}
          </Tag>
        )}
      </div>

      <p className="mt-3 text-sm leading-relaxed text-ink-2">{item.resumen}</p>

      <div className="mt-4 grid gap-4 border-t border-grid pt-3 text-sm sm:grid-cols-2">
        <div>
          <p className="text-xs font-medium tracking-wide text-ink-2 uppercase">Qué hacer</p>
          <ul className="mt-1.5 space-y-1.5">
            {item.acciones.map((a) => (
              <li key={a} className="flex gap-2">
                <span aria-hidden className="mt-[3px] size-3.5 shrink-0 rounded-[3px] border border-axis" />
                <span>{a}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <p className="text-xs font-medium tracking-wide text-ink-2 uppercase">Por qué</p>
          <ul className="mt-1.5 space-y-1 text-ink-2">
            {item.razones.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
      </div>
    </li>
  );
}

function AgendaSkeleton() {
  return (
    <div className="space-y-4" aria-busy aria-label="Cargando">
      <Skeleton className="h-[72px]" />
      <div className="grid gap-3 xl:grid-cols-2">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-56" />
        ))}
      </div>
    </div>
  );
}

import Link from "next/link";
import { Suspense } from "react";
import { StandardFilters } from "@/components/filters-section";
import {
  ApiErrorNotice,
  Card,
  EmptyState,
  EvidenceChip,
  Notice,
  PageHeader,
  Skeleton,
  StatTile,
} from "@/components/ui";
import { api, load } from "@/lib/api";
import { countActive, toApiQuery, type SearchParams } from "@/lib/filters";
import { ci, meetings, pct, ratio } from "@/lib/format";
import type { AgendaItem, Finding, Rate } from "@/lib/types";

export default function Page(props: PageProps<"/">) {
  return (
    <>
      <PageHeader
        title="Resumen"
        lead="Cuántas reuniones terminan en venta y qué patrones aparecen en las que cierran, según la clasificación del LLM. Con una muestra de este tamaño, mira siempre el intervalo antes que el porcentaje."
      />
      <Suspense fallback={<SummarySkeleton />}>
        <Summary searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}

async function Summary({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const params = await searchParams;
  const query = toApiQuery(params);
  const [categories, metrics, agenda] = await Promise.all([
    load(api.categories()),
    load(api.metrics(query)),
    load(api.agenda(query)),
  ]);

  if (!categories.ok) return <ApiErrorNotice error={categories.error} />;
  const filters = <StandardFilters categories={categories.data} />;
  if (!metrics.ok) {
    return (
      <>
        {filters}
        <ApiErrorNotice error={metrics.error} />
      </>
    );
  }

  const m = metrics.data;
  const filtered = countActive(params) > 0;
  const qs = query.toString();

  return (
    <>
      {filters}
      {m.cobertura.reuniones === 0 ? (
        <EmptyState title="Ninguna reunión cumple estos filtros">
          Quita alguno de los filtros para ver resultados.
        </EmptyState>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <Hero rate={m.conversion} filtered={filtered} />
            <div className="grid grid-cols-2 gap-4">
              <StatTile
                label={filtered ? "Reuniones en el filtro" : "Registros"}
                value={m.cobertura.reuniones}
                detail={`${m.cobertura.base} con resultado conocido`}
              />
              <StatTile
                label="Base de las tasas"
                value={m.cobertura.base}
                detail="Clasificadas y con cierre 0 o 1"
              />
              <StatTile
                label="Sin conversación"
                value={m.cobertura.sin_reunion}
                detail="Vacías o llamada no contestada"
              />
              <StatTile
                label="Cierre ilegible"
                value={m.cobertura.cierre_desconocido}
                detail="Fuera de las tasas, sin imputar"
              />
            </div>
          </div>

          {m.advertencias.length > 0 && (
            <Notice tone="warning" title="Cómo leer estos números">
              <ul className="list-disc space-y-0.5 pl-4">
                {m.advertencias.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            </Notice>
          )}

          <Card
            title="Lo que más se asocia al cierre"
            subtitle="Grupos cuya tasa se aleja de la del resto más de lo que explicaría el azar (test exacto de Fisher). Son asociaciones, no causas."
            actions={
              <Link
                href={qs ? `/que-mueve-la-venta?${qs}` : "/que-mueve-la-venta"}
                className="text-sm text-series hover:underline"
              >
                Ver todas las categorías →
              </Link>
            }
          >
            {m.hallazgos.length === 0 ? (
              <EmptyState title="Ningún grupo se separa del resto con estos datos">
                Con pocas reuniones, una diferencia tiene que ser grande para no confundirse con
                el azar.
              </EmptyState>
            ) : (
              <ul className="grid gap-3 md:grid-cols-2">
                {m.hallazgos.map((f) => (
                  <FindingCard key={`${f.campo}-${f.valor}`} finding={f} overall={m.conversion.tasa} />
                ))}
              </ul>
            )}
            {m.hallazgos.length > 0 && m.hallazgos.every((f) => f.evidencia !== "significativa") && (
              <p className="mt-4 text-xs leading-relaxed text-ink-2">
                Ninguno es significativo tras corregir por comparaciones múltiples (Benjamini-Hochberg):
                se probaron muchas categorías a la vez, así que algún p &lt; 0,05 aparecería por azar.
                Trátalos como hipótesis para validar con más reuniones.
              </p>
            )}
          </Card>

          {agenda.ok && <AgendaPreview items={agenda.data} qs={qs} />}
        </div>
      )}
    </>
  );
}

function Hero({ rate, filtered }: { rate: Rate; filtered: boolean }) {
  const [lo, hi] = rate.ic95;
  return (
    <Card>
      <p className="text-sm text-ink-2">Conversión {filtered ? "en el filtro" : "general"}</p>
      <p className="tabular mt-1 text-5xl font-semibold tracking-tight">{pct(rate.tasa)}</p>
      <p className="mt-2 text-sm text-ink-2">
        {rate.cerradas} de {rate.n} {meetings(rate.n)} con resultado conocido {rate.cerradas === 1 ? "terminó" : "terminaron"} en venta.
      </p>
      {rate.n > 0 && (
        <div className="mt-5">
          <div className="relative h-6" aria-hidden>
            <span className="absolute inset-x-0 top-1/2 h-px bg-grid" />
            <span
              className="absolute top-1/2 h-2 -translate-y-1/2 rounded-full bg-blue-150"
              style={{ left: `${lo * 100}%`, width: `${(hi - lo) * 100}%` }}
            />
            {rate.tasa !== null && (
              <span
                className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-series ring-2 ring-surface"
                style={{ left: `${rate.tasa * 100}%` }}
              />
            )}
          </div>
          <div className="tabular flex justify-between text-[11px] text-ink-2" aria-hidden>
            <span>0%</span>
            <span>50%</span>
            <span>100%</span>
          </div>
          <p className="mt-2 text-sm">
            Intervalo de confianza al 95 %: <span className="tabular font-medium">{ci(rate)}</span>.{" "}
            <span className="text-ink-2">
              Con {rate.n} {meetings(rate.n)}, la tasa real podría estar en cualquier punto de ese rango.
            </span>
          </p>
        </div>
      )}
    </Card>
  );
}

function FindingCard({ finding: f, overall }: { finding: Finding; overall: number | null }) {
  const better = overall !== null && (f.conversion.tasa ?? 0) > overall;
  return (
    <li className="rounded-md p-4 shadow-[0_0_0_1px_var(--color-hairline)]">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-xs text-ink-2">{f.campo_etiqueta}</p>
          <p className="font-medium">{f.etiqueta}</p>
        </div>
        <EvidenceChip evidence={f.evidencia} />
      </div>
      <p className="tabular mt-3 text-sm">
        <span className="text-2xl font-semibold">{pct(f.conversion.tasa)}</span>{" "}
        <span className="text-ink-2">
          cierra ({ratio(f.conversion)}) · {better ? "sobre" : "bajo"} el {pct(overall)} general
        </span>
      </p>
      <p className="tabular mt-1 text-xs text-ink-2">
        IC 95 %: {ci(f.conversion)}
        {f.lift != null && ` · ×${f.lift.toLocaleString("es-CL", { maximumFractionDigits: 2 })} frente al resto`}
      </p>
    </li>
  );
}

function AgendaPreview({ items, qs }: { items: AgendaItem[]; qs: string }) {
  const top = items.slice(0, 3);
  return (
    <Card
      title="Para esta semana"
      subtitle="Oportunidades abiertas con más tracción, según momentum, señal de compra y objeción."
      actions={
        <Link href={qs ? `/agenda?${qs}` : "/agenda"} className="text-sm text-series hover:underline">
          Ver agenda completa ({items.length}) →
        </Link>
      }
    >
      {top.length === 0 ? (
        <EmptyState title="No hay oportunidades abiertas con estos filtros" />
      ) : (
        <ol className="divide-y divide-grid">
          {top.map((item) => (
            <li key={item.meeting_id} className="flex flex-wrap items-baseline justify-between gap-2 py-3">
              <div className="min-w-0">
                <p className="font-medium">{item.cliente}</p>
                <p className="text-sm text-ink-2">{item.acciones[0] ?? item.razones[0]}</p>
              </div>
              <span className="tabular text-sm text-ink-2">
                {item.vendedor ?? "Sin vendedor"} · momentum {item.momentum}/6
              </span>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

function SummarySkeleton() {
  return (
    <div className="space-y-6" aria-busy aria-label="Cargando">
      <Skeleton className="h-[72px]" />
      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <Skeleton className="h-56" />
        <Skeleton className="h-56" />
      </div>
      <Skeleton className="h-64" />
    </div>
  );
}

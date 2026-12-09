import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { ConversionBars } from "@/components/charts/conversion-bars";
import { StandardFilters } from "@/components/filters-section";
import { ApiErrorNotice, Card, DataTable, EmptyState, Notice, PageHeader, Skeleton } from "@/components/ui";
import { api, load } from "@/lib/api";
import { toApiQuery, type SearchParams } from "@/lib/filters";
import { ci, makeLabeler, pct, ratio, type Labeler } from "@/lib/format";
import type { SellerStat } from "@/lib/types";

export const metadata: Metadata = { title: "Vendedores" };

export default function Page(props: PageProps<"/vendedores">) {
  return (
    <>
      <PageHeader
        title="Vendedores"
        lead="Conversión y tipo de reuniones de cada vendedor. Sirve para entender la cartera de cada uno, no para rankearlos: con 10 a 15 reuniones por persona, las diferencias de tasa casi nunca son concluyentes."
      />
      <Suspense fallback={<SellersSkeleton />}>
        <Sellers searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}

async function Sellers({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const query = toApiQuery(await searchParams);
  const [categories, metrics] = await Promise.all([load(api.categories()), load(api.metrics(query))]);
  if (!categories.ok) return <ApiErrorNotice error={categories.error} />;
  const filters = <StandardFilters categories={categories.data} resultado={false} />;
  if (!metrics.ok) {
    return (
      <>
        {filters}
        <ApiErrorNotice error={metrics.error} />
      </>
    );
  }

  const m = metrics.data;
  const label = makeLabeler(categories.data);
  const breakdown = m.por_campo.find((f) => f.campo === "vendedor");
  const sellers = [...m.vendedores].sort((a, b) => b.reuniones - a.reuniones);

  if (sellers.length === 0) {
    return (
      <>
        {filters}
        <EmptyState title="Ninguna reunión cumple estos filtros" />
      </>
    );
  }

  return (
    <>
      {filters}
      <div className="space-y-6">
        <Notice title="Antes de comparar personas">
          La tasa de un vendedor depende de qué reuniones le tocan (industria, urgencia, si el
          decisor está), no solo de cómo vende. Úsalo para conversar sobre casos, no como ranking.
        </Notice>

        {breakdown && (
          <Card
            title="Conversión por vendedor"
            subtitle="Cada vendedor contra el resto del equipo. La línea punteada es la conversión general."
          >
            <ConversionBars
              rows={breakdown.valores.map((v) => ({
                key: v.valor,
                label: v.etiqueta,
                rate: v.conversion,
                evidence: v.evidencia,
                lift: v.lift,
                p: v.p_valor,
                q: v.q_valor,
                share: v.participacion,
              }))}
              reference={m.conversion.tasa}
              caption="Conversión por vendedor"
            />
          </Card>
        )}

        <Card
          title="Cartera de cada vendedor"
          subtitle="Las objeciones y los dolores que más aparecen en sus reuniones, y el momentum promedio (0 a 6)."
        >
          <DataTable
            caption="Cartera por vendedor"
            columns={[
              { label: "Vendedor" },
              { label: "Reuniones", align: "right" },
              { label: "Cierre", align: "right" },
              { label: "IC 95 %", align: "right" },
              { label: "Momentum", align: "right" },
              { label: "Objeciones frecuentes" },
              { label: "Dolores frecuentes" },
            ]}
            rows={sellers.map((s) => [
              <Link
                key="v"
                className="font-medium whitespace-nowrap text-ink hover:text-series hover:underline"
                href={`/reuniones?vendedor=${encodeURIComponent(s.vendedor)}`}
              >
                {s.vendedor}
              </Link>,
              s.reuniones,
              <span key="c" className="whitespace-nowrap">
                {pct(s.conversion.tasa)} <span className="text-xs text-ink-2">{ratio(s.conversion)}</span>
              </span>,
              <span key="ic" className="whitespace-nowrap">{s.conversion.n > 0 ? ci(s.conversion) : "—"}</span>,
              s.momentum_promedio != null
                ? s.momentum_promedio.toLocaleString("es-CL", { minimumFractionDigits: 1, maximumFractionDigits: 1 })
                : "—",
              <Top key="o" counts={s.objeciones} field="objecion_principal" label={label} />,
              <Top key="d" counts={s.dolores} field="dolor_principal" label={label} />,
            ])}
          />
          <p className="mt-3 text-xs text-ink-2">
            Haz clic en un vendedor para ver sus reuniones en el explorador.
          </p>
        </Card>
      </div>
    </>
  );
}

function Top({
  counts,
  field,
  label,
}: {
  counts: SellerStat["objeciones"];
  field: string;
  label: Labeler;
}) {
  const entries = Object.entries(counts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3);
  if (entries.length === 0) return <span className="text-ink-2">—</span>;
  return (
    <span className="flex flex-wrap gap-1">
      {entries.map(([value, n]) => (
        <span key={value} className="rounded-full bg-black/[0.05] px-2 py-0.5 text-xs whitespace-nowrap">
          {label(field, value)} <span className="tabular text-ink-2">{n}</span>
        </span>
      ))}
    </span>
  );
}

function SellersSkeleton() {
  return (
    <div className="space-y-6" aria-busy aria-label="Cargando">
      <Skeleton className="h-[72px]" />
      <Skeleton className="h-20" />
      <Skeleton className="h-64" />
      <Skeleton className="h-72" />
    </div>
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { ConversionBars, type BarRow } from "@/components/charts/conversion-bars";
import { Heatmap } from "@/components/charts/heatmap";
import { StandardFilters } from "@/components/filters-section";
import { ApiErrorNotice, Card, EmptyState, PageHeader, Skeleton } from "@/components/ui";
import { api, load } from "@/lib/api";
import { toApiQuery, type SearchParams } from "@/lib/filters";
import { pct } from "@/lib/format";
import type { Categories, FieldBreakdown } from "@/lib/types";

export const metadata: Metadata = { title: "Qué mueve la venta" };

export default function Page(props: PageProps<"/que-mueve-la-venta">) {
  return (
    <>
      <PageHeader
        title="Qué mueve la venta"
        lead="Tasa de cierre de cada categoría que asignó el LLM, comparada con la conversión general. El bigote es el intervalo de confianza al 95 %: si cruza la línea punteada, la diferencia puede ser azar."
      />
      <Suspense fallback={<DriversSkeleton />}>
        <Drivers searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}

function rowsOf(breakdown: FieldBreakdown): BarRow[] {
  return breakdown.valores.map((v) => ({
    key: v.valor,
    label: v.etiqueta,
    rate: v.conversion,
    evidence: v.evidencia,
    lift: v.lift,
    p: v.p_valor,
    q: v.q_valor,
    share: v.participacion,
  }));
}

async function Drivers({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const query = toApiQuery(await searchParams);
  const [categories, metrics] = await Promise.all([
    load(api.categories()),
    load(api.metrics(query)),
  ]);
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
  const overall = m.conversion.tasa;
  if (m.cobertura.base === 0) {
    return (
      <>
        {filters}
        <EmptyState title="No hay reuniones con resultado conocido en este filtro">
          Las tasas necesitan reuniones clasificadas con cierre 0 o 1.
        </EmptyState>
      </>
    );
  }

  const fields = m.por_campo.filter((f) => f.campo !== "vendedor");

  return (
    <>
      {filters}
      <p className="tabular mb-4 text-sm text-ink-2">
        Base: <span className="font-medium text-ink">{m.cobertura.base}</span> reuniones con
        resultado conocido · conversión general{" "}
        <span className="font-medium text-ink">{pct(overall)}</span>
        {m.cobertura.base < 20 && " · con tan pocas reuniones casi nada será concluyente"}
      </p>
      <div className="space-y-6">
        <Card
          title="Momentum de la reunión"
          subtitle={<MomentumHelp categories={categories.data} />}
        >
          <ConversionBars rows={rowsOf(m.momentum)} reference={overall} caption="Conversión por momentum" />
        </Card>

        <Card
          title="Urgencia × acceso al decisor"
          subtitle={`Las dos condiciones juntas. Cada celda es la tasa de cierre de las reuniones que cumplen ambas; con ${m.cobertura.base} reuniones repartidas en 16 celdas, muchas quedan con muy pocos casos.`}
        >
          <Heatmap data={m.urgencia_x_decisor} rowsTitle="Urgencia" columnsTitle="Acceso al decisor" />
        </Card>

        <div className="grid gap-6 2xl:grid-cols-2">
          {fields.map((f) => (
            <Card key={f.campo} title={f.etiqueta} subtitle={f.pregunta ?? undefined}>
              <ConversionBars rows={rowsOf(f)} reference={overall} caption={`Conversión por ${f.etiqueta.toLowerCase()}`} />
            </Card>
          ))}
        </div>

        <MethodologyNote methodology={m.metodologia} />
      </div>
    </>
  );
}

function MomentumHelp({ categories }: { categories: Categories }) {
  const { puntos, maximo } = categories.momentum;
  const label = (field: string, value: string) =>
    categories.campos.find((c) => c.field === field)?.values[value]?.label ?? value;
  return (
    <>
      Índice definido antes de mirar los resultados (0 a {maximo} puntos):{" "}
      {Object.entries(puntos).map(([field, table], i) => (
        <span key={field}>
          {i > 0 && "; "}
          {Object.entries(table)
            .filter(([, p]) => p > 0)
            .map(([v, p]) => `${label(field, v)} ${p}`)
            .join(", ")}
        </span>
      ))}
      .
    </>
  );
}

function MethodologyNote({ methodology }: { methodology: Record<string, string> }) {
  const titles: Record<string, string> = {
    base: "Base",
    intervalo: "Intervalo",
    comparacion: "Comparación",
    multiples_comparaciones: "Comparaciones múltiples",
    minimo: "Mínimo",
    causalidad: "Causalidad",
  };
  return (
    <Card title="Metodología">
      <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[10rem_1fr]">
        {Object.entries(methodology).map(([key, text]) => (
          <div key={key} className="contents">
            <dt className="font-medium">{titles[key] ?? key}</dt>
            <dd className="text-ink-2">{text}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function DriversSkeleton() {
  return (
    <div className="space-y-6" aria-busy aria-label="Cargando">
      <Skeleton className="h-[72px]" />
      <Skeleton className="h-60" />
      <Skeleton className="h-80" />
      <div className="grid gap-6 2xl:grid-cols-2">
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
      </div>
    </div>
  );
}

import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { ApiErrorNotice, Card, DataTable, Notice, PageHeader, Skeleton, StatTile } from "@/components/ui";
import { api, load } from "@/lib/api";
import { makeLabeler, pct, pct1, type Labeler } from "@/lib/format";
import type { SetScore, SourceScore, ValidationReport } from "@/lib/types";

export const metadata: Metadata = { title: "Validación del LLM" };

export default function Page() {
  return (
    <>
      <PageHeader
        title="Validación de la clasificación"
        lead="Cómo sabemos que las categorías del LLM son confiables: comparación contra reuniones etiquetadas a mano, contra un clasificador por reglas, entre corridas repetidas y entre modelos."
      />
      <Suspense fallback={<ValidationSkeleton />}>
        <Validation />
      </Suspense>
    </>
  );
}

const EXTRA_FIELDS: Record<string, string> = {
  senal_de_compra: "Señal de compra",
  idioma: "Idioma",
  intento_manipulacion: "Intento de manipulación",
};

const MODEL_NAMES: Record<string, string> = {
  "claude-haiku-5-5": "Haiku 5.5",
  "claude-sonnet-5-5": "Sonnet 5.5",
  "claude-opus-5-5": "Opus 5.5",
};

function wilson(k: number, n: number): [number, number] {
  if (n === 0) return [0, 1];
  const z = 1.959964;
  const p = k / n;
  const denom = 1 + (z * z) / n;
  const center = (p + (z * z) / (2 * n)) / denom;
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / denom;
  return [Math.max(0, center - half), Math.min(1, center + half)];
}

/** Usa los conteos exactos si el reporte los trae; el porcentaje guardado viene redondeado. */
function ratioOf(a: { acuerdo: number; iguales?: number; n?: number }): number {
  return a.iguales != null && a.n ? a.iguales / a.n : a.acuerdo;
}

function counts(a: { iguales?: number; n?: number }): string {
  return a.iguales != null && a.n ? `${a.iguales}/${a.n} etiquetas ` : "Etiquetas ";
}

function sourceName(key: string, s: SourceScore): string {
  if (key === "reglas") return "Reglas por frases clave";
  const model = s.meta.modelos?.map((m) => MODEL_NAMES[m] ?? m).join(", ") ?? key;
  const prompt = s.meta.prompts?.join(", ");
  const suffix = key === "produccion" ? " · producción" : key.endsWith("repeticion") ? " · repetición" : "";
  return `${model}${prompt ? ` · prompt ${prompt}` : ""}${suffix}`;
}

function show(value: unknown, field: string, label: Labeler): string {
  if (value === null || value === undefined) return "sin respuesta";
  if (typeof value === "boolean") return value ? "sí" : "no";
  return label(field, String(value));
}

async function Validation() {
  const [report, categories] = await Promise.all([load(api.validation()), load(api.categories())]);
  if (!report.ok) {
    return report.error.status === 404 ? (
      <Notice tone="warning" title="Aún no hay reporte de validación">
        {report.error.message}
      </Notice>
    ) : (
      <ApiErrorNotice error={report.error} />
    );
  }
  const r: ValidationReport = report.data;
  const label = makeLabeler(categories.ok ? categories.data : null);
  const fieldLabel = (f: string) =>
    EXTRA_FIELDS[f] ??
    (categories.ok ? categories.data.campos.find((c) => c.field === f)?.label : undefined) ??
    f;

  const prod = r.fuentes.produccion;
  const nAjuste = r.conjuntos.ajuste?.length ?? 0;
  const nPrueba = r.conjuntos.prueba?.length ?? 0;
  const stability = Object.entries(r.pares).find(([k]) => k.startsWith("produccion|"));
  const prodErrors = prod ? [...prod.ajuste.errores, ...prod.prueba.errores] : [];

  return (
    <div className="space-y-6">
      {prod && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatTile
            label={`Exactitud · set de prueba (${nPrueba} reuniones)`}
            value={pct1(prod.prueba.exactitud)}
            detail={`${prod.prueba.aciertos}/${prod.prueba.n} etiquetas · no se usó para ajustar el prompt`}
          />
          <StatTile
            label={`Exactitud · set de ajuste (${nAjuste} reuniones)`}
            value={pct1(prod.ajuste.exactitud)}
            detail={`${prod.ajuste.aciertos}/${prod.ajuste.n} etiquetas · optimista: se usó para ajustar`}
          />
          {stability && (
            <StatTile
              label="Estabilidad entre corridas"
              value={pct1(ratioOf(stability[1]))}
              detail={`${counts(stability[1])}iguales al clasificar dos veces las 60 reuniones`}
            />
          )}
          <StatTile
            label="Acuerdo con las reglas"
            value={pct1(ratioOf(r.produccion_vs_reglas))}
            detail={`${counts(r.produccion_vs_reglas)}iguales con un segundo anotador independiente, en todo el dataset`}
          />
        </div>
      )}

      <Notice title="Cómo leer estas cifras">
        <p>
          Las {nAjuste + nPrueba} reuniones del set las etiquetó Claude Opus leyendo cada
          transcripción, sin ver la salida del modelo evaluado, y después las revisó una persona. Las{" "}
          {nAjuste} del set de ajuste se usaron para corregir el prompt, así que su exactitud es
          optimista; las {nPrueba} de prueba se dejaron aparte, pero son pocas: un 100 % en 8
          reuniones es compatible con una exactitud real bastante menor. Por eso se suma el
          acuerdo con un clasificador por reglas en las 60 reuniones.
        </p>
      </Notice>

      {prod && (
        <Card
          title="Exactitud por campo · modelo en producción"
          subtitle="Ajuste y prueba juntos, con intervalo de Wilson al 95 %."
        >
          <DataTable
            caption="Exactitud por campo"
            columns={[
              { label: "Campo" },
              { label: "Ajuste", align: "right" },
              { label: "Prueba", align: "right" },
              { label: "Total", align: "right" },
              { label: "IC 95 %", align: "right" },
            ]}
            rows={r.campos.map((f) => {
              const a = prod.ajuste.por_campo[f];
              const p = prod.prueba.por_campo[f];
              const k = (a?.aciertos ?? 0) + (p?.aciertos ?? 0);
              const n = (a?.n ?? 0) + (p?.n ?? 0);
              const [lo, hi] = wilson(k, n);
              return [
                fieldLabel(f),
                a ? `${a.aciertos}/${a.n}` : "—",
                p ? `${p.aciertos}/${p.n}` : "—",
                n ? pct1(k / n) : "—",
                n ? `${Math.round(lo * 100)}–${Math.round(hi * 100)}%` : "—",
              ];
            })}
          />
        </Card>
      )}

      <Card
        title="Errores del modelo en producción"
        subtitle="Cada campo que no coincide con la etiqueta humana. Algunos casos admiten más de una respuesta válida."
      >
        {prodErrors.length === 0 ? (
          <p className="text-sm text-ink-2">Sin errores.</p>
        ) : (
          <ErrorsList errors={prodErrors} label={label} fieldLabel={fieldLabel} />
        )}
      </Card>

      <Card
        title="Comparación de modelos y prompts"
        subtitle="Las mismas reuniones etiquetadas, clasificadas con cada variante. Se eligió Haiku: Sonnet y Opus aciertan lo mismo en el set de prueba y cuestan unas 12 y 27 veces más por reunión."
      >
        <DataTable
          caption="Comparación de fuentes"
          columns={[
            { label: "Variante" },
            { label: "Ajuste", align: "right" },
            { label: "Prueba", align: "right" },
            { label: "Costo por reunión", align: "right" },
            { label: "Latencia mediana", align: "right" },
          ]}
          rows={Object.entries(r.fuentes).map(([key, s]) => [
            <span key="n" className={key === "produccion" ? "font-semibold" : undefined}>
              {sourceName(key, s)}
            </span>,
            <Score key="a" score={s.ajuste} />,
            <Score key="p" score={s.prueba} />,
            s.meta.costo_medio_usd != null
              ? `US$ ${s.meta.costo_medio_usd.toLocaleString("es-CL", { maximumSignificantDigits: 2 })}`
              : key === "reglas"
                ? "US$ 0"
                : "—",
            s.meta.latencia_mediana_ms != null
              ? `${(s.meta.latencia_mediana_ms / 1000).toLocaleString("es-CL", { maximumFractionDigits: 1 })} s`
              : "—",
          ])}
        />
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card
          title="Desacuerdos con las reglas"
          subtitle="Donde el LLM y el clasificador por frases difieren, en las 60 reuniones."
        >
          <DisagreementList items={r.produccion_vs_reglas.desacuerdos} a="LLM" b="Reglas" label={label} fieldLabel={fieldLabel} />
        </Card>
        {stability && (
          <Card
            title="Cambios entre dos corridas"
            subtitle="Campos que cambiaron al volver a clasificar con el mismo modelo y prompt."
          >
            <DisagreementList items={stability[1].desacuerdos} a="Corrida 1" b="Corrida 2" label={label} fieldLabel={fieldLabel} />
          </Card>
        )}
      </div>

      <Card
        title="¿La confianza que declara el modelo sirve?"
        subtitle="La confianza es una autoevaluación del modelo: la elige él mismo con los criterios de la tabla. Aquí se compara con sus errores reales en el set etiquetado."
      >
        <DataTable
          caption="Calibración de la confianza"
          columns={[
            { label: "Confianza" },
            { label: "Criterio que recibe el modelo" },
            { label: "Reuniones", align: "right" },
            { label: "Sin error", align: "right" },
          ]}
          rows={Object.entries(r.calibracion_confianza).map(([level, v]) => [
            categories.ok ? (categories.data.confianza[level]?.label ?? level) : level,
            categories.ok ? (categories.data.confianza[level]?.description ?? "") : "",
            v.reuniones,
            `${v.sin_error}/${v.reuniones} (${pct(v.reuniones ? v.sin_error / v.reuniones : null)})`,
          ])}
        />
      </Card>
    </div>
  );
}

function Score({ score }: { score: SetScore }) {
  return (
    <span>
      {pct1(score.exactitud)} <span className="text-xs text-ink-2">{score.reuniones_sin_error}/{score.reuniones_evaluadas}</span>
    </span>
  );
}

function ErrorsList({
  errors,
  label,
  fieldLabel,
}: {
  errors: SetScore["errores"];
  label: Labeler;
  fieldLabel: (f: string) => string;
}) {
  return (
    <ul className="divide-y divide-grid text-sm">
      {errors.map((e, i) => (
        <li key={i} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2">
          <Link href={`/reuniones?id=${e.meeting_id}`} className="tabular font-medium text-series hover:underline">
            {e.meeting_id}
          </Link>
          <span className="text-ink-2">{fieldLabel(e.field)}:</span>
          <span>
            dijo <span className="font-medium">{show(e.predicted, e.field, label)}</span>, la etiqueta humana es{" "}
            <span className="font-medium">{e.expected.map((v) => show(v, e.field, label)).join(" o ")}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function DisagreementList({
  items,
  a,
  b,
  label,
  fieldLabel,
}: {
  items: ValidationReport["produccion_vs_reglas"]["desacuerdos"];
  a: string;
  b: string;
  label: Labeler;
  fieldLabel: (f: string) => string;
}) {
  if (items.length === 0) return <p className="text-sm text-ink-2">Ninguno.</p>;
  return (
    <ul className="divide-y divide-grid text-sm">
      {items.map((d, i) => (
        <li key={i} className="py-2">
          <Link href={`/reuniones?id=${d.meeting_id}`} className="tabular font-medium text-series hover:underline">
            {d.meeting_id}
          </Link>{" "}
          <span className="text-ink-2">· {fieldLabel(d.field)}</span>
          <p>
            {a}: <span className="font-medium">{show(d.a, d.field, label)}</span> · {b}:{" "}
            <span className="font-medium">{show(d.b, d.field, label)}</span>
          </p>
        </li>
      ))}
    </ul>
  );
}

function ValidationSkeleton() {
  return (
    <div className="space-y-6" aria-busy aria-label="Cargando">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-28" />
        ))}
      </div>
      <Skeleton className="h-24" />
      <Skeleton className="h-96" />
    </div>
  );
}

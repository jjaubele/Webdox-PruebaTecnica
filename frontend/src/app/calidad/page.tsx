import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { SeverityIcon } from "@/components/badges";
import { ApiErrorNotice, Card, PageHeader, Skeleton } from "@/components/ui";
import { api, load } from "@/lib/api";
import type { DataQualityReport, Metrics, Severity } from "@/lib/types";

export const metadata: Metadata = { title: "Calidad de datos" };

export default function Page() {
  return (
    <>
      <PageHeader
        title="Calidad de datos"
        lead="El CSV trae problemas a propósito. Cada uno se detecta al cargar, queda registrado en la fila y tiene una decisión explícita: corregir, marcar o excluir de las tasas. Nada se imputa."
      />
      <Suspense fallback={<QualitySkeleton />}>
        <Quality />
      </Suspense>
    </>
  );
}

const SEVERITY_ORDER: Severity[] = ["error", "warning", "info"];
const SEVERITY_TITLE: Record<Severity, string> = {
  error: "Afectan el análisis",
  warning: "Datos faltantes o descartados",
  info: "Corregidos sin pérdida",
};
const SEVERITY_HELP: Record<Severity, string> = {
  error: "El dato queda fuera de alguna métrica.",
  warning: "Falta o se descartó un dato que no cambia el análisis principal.",
  info: "Se normalizó el formato; la información original se conserva.",
};

async function Quality() {
  const [quality, metrics] = await Promise.all([load(api.dataQuality()), load(api.metrics())]);
  if (!quality.ok) return <ApiErrorNotice error={quality.error} />;
  const q = quality.data;

  return (
    <div className="space-y-6">
      <Funnel q={q} metrics={metrics.ok ? metrics.data : null} />

      {q.filas_eliminadas.length > 0 && (
        <Card title="Filas eliminadas" subtitle="Duplicados exactos: se conserva la primera aparición.">
          <ul className="space-y-1 text-sm">
            {q.filas_eliminadas.map((d) => (
              <li key={d.fila}>
                {d.detail}{" "}
                <Link href={`/reuniones?id=${d.duplicado_de}`} className="text-series hover:underline">
                  Ver {d.duplicado_de}
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {SEVERITY_ORDER.map((severity) => {
        const issues = q.issues.filter((i) => i.severity === severity);
        if (issues.length === 0) return null;
        return (
          <Card
            key={severity}
            title={
              <span className="inline-flex items-center gap-2">
                <SeverityIcon severity={severity} /> {SEVERITY_TITLE[severity]}
              </span>
            }
            subtitle={SEVERITY_HELP[severity]}
          >
            <ul className="divide-y divide-grid">
              {issues.map((issue) => (
                <li key={issue.code} className="grid gap-2 py-3 md:grid-cols-[minmax(0,16rem)_1fr]">
                  <div>
                    <p className="font-medium">{issue.title}</p>
                    <p className="tabular text-xs text-ink-2">
                      {issue.count === 1 ? "1 caso" : `${issue.count} casos`}
                    </p>
                  </div>
                  <div className="text-sm">
                    <p className="text-ink-2">
                      <span className="font-medium text-ink">Decisión: </span>
                      {issue.decision}
                    </p>
                    <p className="mt-1.5 flex flex-wrap gap-1">
                      {issue.meeting_ids.slice(0, 12).map((id) => (
                        <Link
                          key={id}
                          href={`/reuniones?id=${id}`}
                          className="tabular rounded bg-black/[0.05] px-1.5 py-0.5 text-xs hover:bg-blue-100 hover:text-blue-700"
                        >
                          {id}
                        </Link>
                      ))}
                      {issue.meeting_ids.length > 12 && (
                        <span className="text-xs text-ink-2">y {issue.meeting_ids.length - 12} más</span>
                      )}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        );
      })}
    </div>
  );
}

function Funnel({ q, metrics }: { q: DataQualityReport; metrics: Metrics | null }) {
  const removed = q.total_filas - q.reuniones;
  const steps = [
    { label: "Filas en el CSV", value: q.total_filas, note: null },
    {
      label: "Reuniones",
      value: q.reuniones,
      note: removed > 0 ? `−${removed} duplicada${removed === 1 ? "" : "s"}` : null,
    },
    {
      label: "Con conversación",
      value: q.reuniones_analizables,
      note: `−${q.reuniones - q.reuniones_analizables} vacías o sin diálogo`,
    },
    ...(metrics
      ? [
          {
            label: "Base de las tasas",
            value: metrics.cobertura.base,
            note: `−${q.reuniones_analizables - metrics.cobertura.base} con cierre ilegible o sin clasificar`,
          },
        ]
      : []),
  ];
  const max = q.total_filas;
  return (
    <Card title="De las filas del CSV a la base del análisis">
      <ol className="space-y-2">
        {steps.map((s) => (
          <li key={s.label} className="grid grid-cols-[9.5rem_1fr_auto] items-center gap-3 text-sm">
            <span>{s.label}</span>
            <span className="relative h-5">
              <span
                aria-hidden
                className="absolute inset-y-0 left-0 rounded-r-[4px] bg-series"
                style={{ width: `${(s.value / max) * 100}%` }}
              />
            </span>
            <span className="tabular w-80 text-right">
              <span className="font-semibold">{s.value}</span>{" "}
              {s.note && <span className="text-xs text-ink-2">{s.note}</span>}
            </span>
          </li>
        ))}
      </ol>
    </Card>
  );
}

function QualitySkeleton() {
  return (
    <div className="space-y-6" aria-busy aria-label="Cargando">
      <Skeleton className="h-48" />
      <Skeleton className="h-72" />
      <Skeleton className="h-72" />
    </div>
  );
}

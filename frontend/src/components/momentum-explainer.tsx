import type { Categories, Classification, Momentum } from "@/lib/types";

// Cómo se calcula el momentum, armado con la misma tabla de puntos que usa el backend
// (GET /api/categories → momentum.puntos): si cambian los pesos, la explicación cambia sola.

const POINT_COLUMNS = [2, 1, 0] as const;

function fieldInfo(categories: Categories, field: string) {
  const campo = categories.campos.find((c) => c.field === field);
  return {
    label: campo?.label ?? field,
    value: (v: string) => campo?.values[v]?.label ?? v,
  };
}

/** Tabla: qué categoría de cada dimensión vale 2, 1 o 0 puntos, y los niveles. */
export function MomentumTable({ categories }: { categories: Categories }) {
  const { puntos, maximo, niveles } = categories.momentum;
  return (
    <div className="space-y-2">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Puntos de momentum por categoría</caption>
        <thead>
          <tr className="border-b border-hairline text-xs text-ink-2">
            <th scope="col" className="py-1.5 pr-4 font-medium">Dimensión</th>
            {POINT_COLUMNS.map((p) => (
              <th key={p} scope="col" className="py-1.5 pr-4 font-medium">
                {p} {p === 1 ? "punto" : "puntos"}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.entries(puntos).map(([field, table]) => {
            const info = fieldInfo(categories, field);
            return (
              <tr key={field} className="border-b border-hairline last:border-0 align-top">
                <th scope="row" className="py-1.5 pr-4 font-medium">{info.label}</th>
                {POINT_COLUMNS.map((p) => (
                  <td key={p} className="py-1.5 pr-4 text-ink-2">
                    {Object.entries(table)
                      .filter(([, pts]) => pts === p)
                      .map(([v]) => info.value(v))
                      .join(", ") || "—"}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="text-xs text-ink-2">
        Se suman las tres dimensiones (0 a {maximo} puntos). Niveles: {Object.values(niveles).join(" · ")}. Los
        pesos se definieron por criterio antes de mirar los resultados; no se ajustaron a los datos.
      </p>
    </div>
  );
}

/** Desglose de una reunión: qué categoría aportó cada punto, con la tabla a un clic. */
export function MomentumBreakdown({
  momentum,
  classification,
  categories,
}: {
  momentum: Momentum;
  classification: Classification;
  categories: Categories;
}) {
  const values = classification as unknown as Record<string, string>;
  const parts = Object.keys(categories.momentum.puntos).map((field) => {
    const info = fieldInfo(categories, field);
    return {
      field,
      label: info.label,
      value: info.value(values[field]),
      points: momentum.componentes[field] ?? 0,
    };
  });
  return (
    <div className="rounded-md bg-black/[0.03] px-3 py-2 text-sm">
      <p className="tabular">
        <span className="font-medium">
          Momentum {momentum.puntaje}/{momentum.maximo}
        </span>{" "}
        ={" "}
        {parts.map((p, i) => (
          <span key={p.field}>
            {i > 0 && " + "}
            {p.label}: {p.value} <span className="font-medium">({p.points})</span>
          </span>
        ))}
      </p>
      <details className="mt-1">
        <summary className="cursor-pointer text-xs text-series select-none">¿Cómo se calcula?</summary>
        <div className="mt-2">
          <MomentumTable categories={categories} />
        </div>
      </details>
    </div>
  );
}

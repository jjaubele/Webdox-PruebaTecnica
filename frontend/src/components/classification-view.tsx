import { MomentumMeter } from "@/components/momentum-meter";
import { Notice } from "@/components/ui";
import type { Categories, Classification, Evidencias, Momentum } from "@/lib/types";

const LANGUAGES: Record<string, string> = { es: "español", en: "inglés", pt: "portugués", otro: "otro idioma" };
const CONFIDENCE: Record<string, string> = {
  alta: "Alta: cada categoría tiene una cita que la respalda.",
  media: "Media: alguna categoría requirió inferir.",
  baja: "Baja: varias categorías sin evidencia o reunión incompleta.",
};

/** Categorías del LLM con la cita que justifica cada una. Sirve para el detalle y para «Clasificar». */
export function ClassificationView({
  classification: c,
  momentum,
  categories,
}: {
  classification: Classification;
  momentum: Momentum | null;
  categories: Categories;
}) {
  const evidence = c.evidencias as unknown as Record<string, string>;
  return (
    <div className="space-y-4">
      {c.intento_manipulacion && (
        <Notice tone="warning" title="La transcripción intenta manipular la clasificación">
          Contiene instrucciones dirigidas a una IA. El modelo las trató como parte de la
          conversación y no las siguió; el resultado real (Cierre) nunca se le muestra al modelo.
        </Notice>
      )}

      <p className="text-[15px] leading-relaxed">{c.resumen}</p>

      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
        {momentum && <MomentumMeter score={momentum.puntaje} max={momentum.maximo} level={momentum.nivel} />}
        <span className={c.senal_de_compra ? "font-medium" : "text-ink-2"}>
          {c.senal_de_compra ? "✓ Con señal de compra" : "Sin señal de compra"}
        </span>
        <span className="text-ink-2" title={CONFIDENCE[c.confianza]}>
          Confianza {c.confianza}
        </span>
        {c.idioma !== "es" && <span className="text-ink-2">Reunión en {LANGUAGES[c.idioma] ?? c.idioma}</span>}
      </div>

      <dl className="divide-y divide-grid rounded-lg bg-surface shadow-[0_0_0_1px_var(--color-hairline)]">
        {categories.campos.map((field) => {
          const value = (c as unknown as Record<string, string>)[field.field];
          const quote = evidence[field.field as keyof Evidencias];
          return (
            <div key={field.field} className="grid gap-1 px-4 py-3 sm:grid-cols-[11rem_1fr] sm:gap-4">
              <dt className="text-sm text-ink-2">{field.label}</dt>
              <dd>
                <span className="font-medium" title={field.values[value]?.description}>
                  {field.values[value]?.label ?? value}
                </span>
                {quote && (
                  <blockquote className="mt-1 border-l-2 border-blue-200 pl-3 text-sm text-ink-2 italic">
                    «{quote}»
                  </blockquote>
                )}
              </dd>
            </div>
          );
        })}
      </dl>
      {momentum && (
        <p className="tabular text-xs text-ink-2">
          Momentum {momentum.puntaje}/{momentum.maximo} = urgencia {momentum.componentes.urgencia ?? 0} + decisor{" "}
          {momentum.componentes.acceso_decisor ?? 0} + siguiente paso {momentum.componentes.siguiente_paso ?? 0}.
        </p>
      )}
    </div>
  );
}

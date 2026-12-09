import { FilterBar } from "@/components/filter-bar";
import { standardFilters } from "@/lib/filter-options";
import type { Categories } from "@/lib/types";

/** Barra de filtros estándar armada con las categorías del backend. */
export function StandardFilters({
  categories,
  resultado = true,
  search = true,
}: {
  categories: Categories;
  resultado?: boolean;
  search?: boolean;
}) {
  return (
    <FilterBar
      selects={standardFilters(categories, { resultado })}
      searchPlaceholder={search ? "Cliente, resumen o texto de la reunión" : undefined}
    />
  );
}

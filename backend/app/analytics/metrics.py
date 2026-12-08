"""Métricas de conversión por categoría, con honestidad estadística.

Base de cálculo: reuniones clasificadas con resultado conocido (`cierre` 0 o 1).
Las reuniones sin conversación o con cierre desconocido se cuentan aparte y se
informan en `advertencias`, nunca se imputan.

Para cada valor de cada categoría se reporta:
- conversión con intervalo de Wilson al 95 %,
- lift: conversión del grupo / conversión de todas las demás reuniones,
- p-valor del test exacto de Fisher (grupo vs. el resto),
- q-valor de Benjamini-Hochberg sobre todas las comparaciones de la respuesta,
- un veredicto en palabras (`evidencia`) para que el dashboard no tenga que
  interpretar p-valores.

La unidad es la reunión, no el cliente. Un cliente con dos reuniones (Ciberguarda:
la primera no cerró y la segunda sí) aporta dos observaciones; está documentado en
docs/DATA_QUALITY.md.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from app.analytics.momentum import LEVEL_LABELS, MomentumLevel
from app.analytics.stats import benjamini_hochberg, fisher_exact, wilson_interval
from app.llm.schema import GUIDE_BY_FIELD
from app.services.repository import MeetingView

# Por debajo de este tamaño (del grupo o del resto) no se emite veredicto.
MIN_GROUP_SIZE = 5
ALPHA = 0.05


class Evidence(StrEnum):
    SIGNIFICATIVA = "significativa"  # q < 0,05: resiste la corrección por comparaciones múltiples.
    INDICIO = "indicio"  # p < 0,05 pero no resiste la corrección: hipótesis a seguir.
    NO_CONCLUYENTE = "no_concluyente"  # La diferencia cabe dentro del azar.
    MUESTRA_INSUFICIENTE = "muestra_insuficiente"  # Menos de MIN_GROUP_SIZE reuniones.


EVIDENCE_LABELS = {
    Evidence.SIGNIFICATIVA: "Diferencia significativa",
    Evidence.INDICIO: "Indicio (no resiste corrección por comparaciones múltiples)",
    Evidence.NO_CONCLUYENTE: "No concluyente",
    Evidence.MUESTRA_INSUFICIENTE: "Muestra insuficiente",
}


class Rate(BaseModel):
    n: int
    cerradas: int
    tasa: float | None
    ic95: tuple[float, float]


def make_rate(closed: int, n: int) -> Rate:
    return Rate(
        n=n, cerradas=closed, tasa=closed / n if n else None, ic95=wilson_interval(closed, n)
    )


class CategoryStat(BaseModel):
    valor: str
    etiqueta: str
    conversion: Rate
    participacion: float  # Fracción de la base que tiene este valor.
    lift: float | None  # Conversión del grupo / conversión del resto.
    p_valor: float | None
    q_valor: float | None = None
    evidencia: Evidence = Evidence.MUESTRA_INSUFICIENTE


class FieldBreakdown(BaseModel):
    campo: str
    etiqueta: str
    pregunta: str | None
    valores: list[CategoryStat]


class HeatmapCell(BaseModel):
    fila: str
    columna: str
    conversion: Rate


class Heatmap(BaseModel):
    filas_campo: str
    columnas_campo: str
    filas: list[dict[str, str]]
    columnas: list[dict[str, str]]
    celdas: list[HeatmapCell]


class SellerStat(BaseModel):
    vendedor: str
    reuniones: int
    conversion: Rate
    momentum_promedio: float | None
    objeciones: dict[str, int]
    dolores: dict[str, int]


class Coverage(BaseModel):
    reuniones: int  # Después de aplicar filtros.
    sin_reunion: int  # Transcripción vacía o sin diálogo.
    sin_clasificar: int  # Analizables sin clasificación válida (error o pendiente).
    cierre_desconocido: int  # Clasificadas pero con Cierre ilegible.
    base: int  # Clasificadas con cierre conocido: la base de todas las tasas.


class Finding(BaseModel):
    """Un grupo con evidencia (significativa o indicio), listo para mostrar."""

    campo: str
    campo_etiqueta: str
    valor: str
    etiqueta: str
    conversion: Rate
    lift: float | None
    p_valor: float | None
    q_valor: float | None
    evidencia: Evidence


class Metrics(BaseModel):
    cobertura: Coverage
    conversion: Rate
    por_campo: list[FieldBreakdown]
    momentum: FieldBreakdown
    urgencia_x_decisor: Heatmap
    vendedores: list[SellerStat]
    hallazgos: list[Finding]  # Del más al menos sólido.
    advertencias: list[str]
    metodologia: dict[str, str]


# --------------------------------------------------------------------- campos

BOOL_LABELS = {
    "senal_de_compra": {"true": "Con señal de compra", "false": "Sin señal de compra"},
}

# Campos de la clasificación que se cruzan con el cierre, en orden de presentación.
CLASSIFICATION_FIELDS = [
    "senal_de_compra",
    "objecion_principal",
    "acceso_decisor",
    "urgencia",
    "siguiente_paso",
    "detonante",
    "dolor_principal",
    "industria",
    "rol_interlocutor",
]


def _value_key(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _field_meta(field: str) -> tuple[str, str | None, dict[str, str]]:
    if field in GUIDE_BY_FIELD:
        guide = GUIDE_BY_FIELD[field]
        return guide.label, guide.question, {k: v.label for k, v in guide.values.items()}
    if field == "senal_de_compra":
        return (
            "Señal de compra",
            "¿El cliente preguntó cómo partir, pidió material para avanzar o acordó empezar?",
            BOOL_LABELS[field],
        )
    if field == "vendedor":
        return "Vendedor", None, {}
    if field == "momentum":
        return (
            "Momentum",
            "Urgencia + acceso al decisor + siguiente paso (0 a 6 puntos).",
            {lvl.value: lbl for lvl, lbl in LEVEL_LABELS.items()},
        )
    raise KeyError(field)


Getter = Callable[[MeetingView], Any]


def _getter(field: str) -> Getter:
    if field == "vendedor":
        return lambda v: v.meeting.vendedor or "Sin vendedor"
    if field == "momentum":
        return lambda v: v.momentum.nivel if v.momentum else None
    return lambda v: getattr(v.classification, field)


def _breakdown(
    field: str,
    base: list[MeetingView],
    getter: Getter | None = None,
    order: list[str] | None = None,
) -> FieldBreakdown:
    getter = getter or _getter(field)
    label, question, value_labels = _field_meta(field)
    total_n = len(base)
    total_closed = sum(v.meeting.cierre for v in base)

    groups: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for view in base:
        key = _value_key(getter(view))
        groups[key][0] += 1
        groups[key][1] += view.meeting.cierre

    keys = order or list(value_labels) or sorted(groups)
    keys = [k for k in keys if k in groups] + sorted(k for k in groups if k not in keys)

    stats = []
    for key in keys:
        n, closed = groups[key]
        rest_n, rest_closed = total_n - n, total_closed - closed
        rest_rate = rest_closed / rest_n if rest_n else None
        lift = (closed / n) / rest_rate if n and rest_rate else None
        testable = n >= MIN_GROUP_SIZE and rest_n >= MIN_GROUP_SIZE
        p = (
            fisher_exact(closed, n - closed, rest_closed, rest_n - rest_closed)
            if testable
            else None
        )
        stats.append(
            CategoryStat(
                valor=key,
                etiqueta=value_labels.get(key, key),
                conversion=make_rate(closed, n),
                participacion=n / total_n if total_n else 0.0,
                lift=lift,
                p_valor=p,
            )
        )
    return FieldBreakdown(campo=field, etiqueta=label, pregunta=question, valores=stats)


def _apply_fdr(breakdowns: Iterable[FieldBreakdown]) -> None:
    """Corrige por comparaciones múltiples y asigna el veredicto de cada grupo.

    En un campo con dos valores, «A contra el resto» y «B contra el resto» son la
    misma prueba: se cuenta una sola vez y el segundo hereda el resultado.
    """
    tested: list[CategoryStat] = []
    mirrors: list[tuple[CategoryStat, CategoryStat]] = []
    for breakdown in breakdowns:
        stats = [s for s in breakdown.valores if s.p_valor is not None]
        if len(breakdown.valores) == 2 and len(stats) == 2:
            tested.append(stats[0])
            mirrors.append((stats[1], stats[0]))
        else:
            tested.extend(stats)

    for stat, q in zip(tested, benjamini_hochberg([s.p_valor for s in tested]), strict=True):
        stat.q_valor = q
        if q < ALPHA:
            stat.evidencia = Evidence.SIGNIFICATIVA
        elif stat.p_valor < ALPHA:
            stat.evidencia = Evidence.INDICIO
        else:
            stat.evidencia = Evidence.NO_CONCLUYENTE
    for mirror, source in mirrors:
        mirror.q_valor, mirror.evidencia = source.q_valor, source.evidencia


def _heatmap(base: list[MeetingView]) -> Heatmap:
    rows_field, cols_field = "urgencia", "acceso_decisor"
    _, _, row_labels = _field_meta(rows_field)
    _, _, col_labels = _field_meta(cols_field)
    cells: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for view in base:
        c = view.classification
        key = (str(getattr(c, rows_field)), str(getattr(c, cols_field)))
        cells[key][0] += 1
        cells[key][1] += view.meeting.cierre
    return Heatmap(
        filas_campo=rows_field,
        columnas_campo=cols_field,
        filas=[{"valor": k, "etiqueta": v} for k, v in row_labels.items()],
        columnas=[{"valor": k, "etiqueta": v} for k, v in col_labels.items()],
        celdas=[
            HeatmapCell(fila=r, columna=c, conversion=make_rate(closed, n))
            for (r, c), (n, closed) in sorted(cells.items())
        ],
    )


def _sellers(views: list[MeetingView], base: list[MeetingView]) -> list[SellerStat]:
    by_seller: dict[str, list[MeetingView]] = defaultdict(list)
    for view in views:
        if view.classification is not None:
            by_seller[view.meeting.vendedor or "Sin vendedor"].append(view)
    base_ids = {v.meeting.id for v in base}
    result = []
    for seller, items in by_seller.items():
        known = [v for v in items if v.meeting.id in base_ids]
        scores = [v.momentum.puntaje for v in items if v.momentum]
        result.append(
            SellerStat(
                vendedor=seller,
                reuniones=len(items),
                conversion=make_rate(sum(v.meeting.cierre for v in known), len(known)),
                momentum_promedio=sum(scores) / len(scores) if scores else None,
                objeciones=dict(
                    Counter(str(v.classification.objecion_principal) for v in items).most_common()
                ),
                dolores=dict(
                    Counter(str(v.classification.dolor_principal) for v in items).most_common()
                ),
            )
        )
    return sorted(result, key=lambda s: (-(s.conversion.tasa or 0), s.vendedor))


_EVIDENCE_ORDER = {
    Evidence.SIGNIFICATIVA: 0,
    Evidence.INDICIO: 1,
    Evidence.NO_CONCLUYENTE: 2,
    Evidence.MUESTRA_INSUFICIENTE: 3,
}


def _findings(breakdowns: list[FieldBreakdown]) -> list[Finding]:
    """Los grupos con alguna evidencia, del más al menos sólido.

    En campos de dos valores se muestra solo el lado que convierte más, para no
    repetir el mismo hallazgo dos veces.
    """
    found = [
        Finding(
            campo=b.campo,
            campo_etiqueta=b.etiqueta,
            valor=s.valor,
            etiqueta=s.etiqueta,
            conversion=s.conversion,
            lift=s.lift,
            p_valor=s.p_valor,
            q_valor=s.q_valor,
            evidencia=s.evidencia,
        )
        for b in breakdowns
        for s in b.valores
        if s.evidencia in (Evidence.SIGNIFICATIVA, Evidence.INDICIO)
        and not (len(b.valores) == 2 and (s.lift or 0) < 1)
    ]
    return sorted(found, key=lambda f: (_EVIDENCE_ORDER[f.evidencia], f.p_valor or 1.0))


def _warnings(coverage: Coverage) -> list[str]:
    notes = [
        f"Muestra chica: las tasas se calculan sobre {coverage.base} reuniones. Mira los "
        "intervalos de confianza antes que los porcentajes.",
    ]
    if coverage.base < 2 * MIN_GROUP_SIZE:
        notes.append(
            f"Con estos filtros quedan {coverage.base} reuniones con resultado conocido: "
            "no alcanza para comparar grupos."
        )
    if coverage.cierre_desconocido:
        notes.append(
            f"{coverage.cierre_desconocido} reunión(es) con cierre ilegible en el CSV quedan "
            "fuera de las tasas (no se imputan)."
        )
    if coverage.sin_reunion:
        notes.append(
            f"{coverage.sin_reunion} registro(s) sin conversación (vacíos o llamada no "
            "contestada) no se clasifican ni entran en las tasas."
        )
    if coverage.sin_clasificar:
        notes.append(
            f"{coverage.sin_clasificar} reunión(es) analizables aún no tienen clasificación "
            "válida; corre el batch para incluirlas."
        )
    return notes


METHODOLOGY = {
    "base": "Reuniones clasificadas con resultado conocido (Cierre 0 o 1).",
    "intervalo": "Intervalo de Wilson al 95 %.",
    "comparacion": "Test exacto de Fisher bilateral: el grupo contra todas las demás reuniones.",
    "multiples_comparaciones": "q-valor de Benjamini-Hochberg sobre todas las comparaciones de "
    "la respuesta. 'Significativa' exige q < 0,05; 'indicio' es p < 0,05 sin q < 0,05.",
    "minimo": f"Sin veredicto para grupos (o restos) de menos de {MIN_GROUP_SIZE} reuniones.",
    "causalidad": "Son asociaciones, no causas: una objeción de presupuesto puede reflejar "
    "un cliente que ya venía con poca intención de compra.",
}


def compute_metrics(views: list[MeetingView]) -> Metrics:
    classified = [v for v in views if v.classification is not None]
    base = [v for v in classified if v.meeting.cierre is not None]
    coverage = Coverage(
        reuniones=len(views),
        sin_reunion=sum(1 for v in views if not v.meeting.analizable),
        sin_clasificar=sum(1 for v in views if v.meeting.analizable and v.classification is None),
        cierre_desconocido=len(classified) - len(base),
        base=len(base),
    )

    breakdowns = [_breakdown(field, base) for field in CLASSIFICATION_FIELDS]
    breakdowns.append(_breakdown("vendedor", base))
    momentum_breakdown = _breakdown("momentum", base, order=[lvl.value for lvl in MomentumLevel])
    _apply_fdr([*breakdowns, momentum_breakdown])

    return Metrics(
        cobertura=coverage,
        conversion=make_rate(sum(v.meeting.cierre for v in base), len(base)),
        por_campo=breakdowns,
        momentum=momentum_breakdown,
        urgencia_x_decisor=_heatmap(base),
        vendedores=_sellers(views, base),
        hallazgos=_findings([*breakdowns, momentum_breakdown]),
        advertencias=_warnings(coverage),
        metodologia=METHODOLOGY,
    )

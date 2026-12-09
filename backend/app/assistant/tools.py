"""Herramientas que el asistente puede llamar para responder preguntas sobre los datos.

Cada herramienta envuelve un cálculo que ya usa el dashboard (métricas, búsqueda,
agenda), así que el asistente no inventa números: los pide. Las entradas se validan
con Pydantic usando los mismos enums del schema de clasificación; si el modelo pide
un valor que no existe, recibe un error que explica cuáles son válidos.

Decisión de seguridad: ninguna herramienta devuelve la transcripción completa. El
asistente ve resúmenes y citas cortas, así una transcripción con instrucciones
inyectadas (como R027) no llega entera a su contexto.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.analytics.agenda import build_agenda
from app.analytics.metrics import Rate, compute_metrics
from app.analytics.momentum import MomentumLevel
from app.api.filters import MeetingFilters
from app.llm.schema import (
    AccesoDecisor,
    Detonante,
    Dolor,
    Industria,
    Objecion,
    RolInterlocutor,
    SiguientePaso,
    Urgencia,
)
from app.services.repository import MeetingView, Repository

# ------------------------------------------------------------------ entradas


class Filtros(BaseModel):
    """Filtros comunes. Varios valores de un mismo filtro se combinan con O; filtros distintos, con Y."""

    model_config = ConfigDict(extra="forbid")

    vendedor: list[str] = Field(default=[], description="Nombres exactos, por ejemplo «Ana Gómez».")
    resultado: list[Literal["cerrada", "no_cerrada", "desconocido"]] = []
    industria: list[Industria] = []
    dolor_principal: list[Dolor] = []
    urgencia: list[Urgencia] = []
    detonante: list[Detonante] = []
    acceso_decisor: list[AccesoDecisor] = []
    rol_interlocutor: list[RolInterlocutor] = []
    objecion_principal: list[Objecion] = []
    siguiente_paso: list[SiguientePaso] = []
    senal_de_compra: bool | None = None
    momentum: list[MomentumLevel] = []
    texto: str | None = Field(
        None,
        description="Busca en cliente, vendedor, resumen y transcripción (sin tildes ni mayúsculas).",
    )
    desde: date | None = None
    hasta: date | None = None

    def to_meeting_filters(self) -> MeetingFilters:
        data = self.model_dump(mode="json", exclude={"texto"})
        return MeetingFilters(q=self.texto, **data)


class ConFiltros(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filtros: Filtros = Field(default_factory=Filtros)


CampoAnalizable = Literal[
    "momentum",
    "senal_de_compra",
    "objecion_principal",
    "acceso_decisor",
    "urgencia",
    "siguiente_paso",
    "detonante",
    "dolor_principal",
    "industria",
    "rol_interlocutor",
    "vendedor",
]


class ConversionPorCampo(ConFiltros):
    campo: CampoAnalizable


class BuscarReuniones(ConFiltros):
    orden: Literal["fecha", "momentum", "cliente"] = "fecha"
    limite: int = Field(10, ge=1, le=25)


class VerReunion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(description="ID de la reunión, por ejemplo «R027».", pattern=r"^[Rr]\d{3}$")


class Agenda(ConFiltros):
    limite: int = Field(10, ge=1, le=30)


# ------------------------------------------------------------------ salidas


def _rate(rate: Rate) -> dict[str, Any]:
    return {
        "cerradas": rate.cerradas,
        "n": rate.n,
        "tasa": None if rate.tasa is None else round(rate.tasa, 3),
        "ic95": [round(x, 3) for x in rate.ic95],
    }


def _resultado(cierre: int | None) -> str:
    return {1: "cerrada", 0: "no_cerrada"}.get(cierre, "desconocido")  # type: ignore[arg-type]


def _meeting_row(view: MeetingView) -> dict[str, Any]:
    m, c = view.meeting, view.classification
    row: dict[str, Any] = {
        "id": m.id,
        "cliente": m.cliente,
        "vendedor": m.vendedor,
        "fecha": m.fecha.isoformat() if m.fecha else None,
        "resultado": _resultado(m.cierre),
    }
    if c is None:
        row["clasificacion"] = None
        row["estado"] = m.estado.value
        return row
    row.update(
        {
            "momentum": view.momentum.puntaje if view.momentum else None,
            "urgencia": str(c.urgencia),
            "acceso_decisor": str(c.acceso_decisor),
            "objecion_principal": str(c.objecion_principal),
            "siguiente_paso": str(c.siguiente_paso),
            "senal_de_compra": c.senal_de_compra,
            "dolor_principal": str(c.dolor_principal),
            "industria": str(c.industria),
            "resumen": c.resumen,
        }
    )
    return row


# ------------------------------------------------------------ implementación


class Toolbox:
    """Ejecuta las herramientas sobre la foto actual de los datos."""

    def __init__(self, repository: Repository) -> None:
        self.repository = repository

    def _views(self, filtros: Filtros) -> list[MeetingView]:
        views = self.repository.snapshot().views
        known = {v.meeting.vendedor for v in views if v.meeting.vendedor}
        if unknown := [name for name in filtros.vendedor if name not in known]:
            # Un nombre mal escrito daría cero resultados en silencio: mejor avisar.
            raise ToolInputError(
                f"Vendedor desconocido: {', '.join(unknown)}. "
                f"Los válidos son: {', '.join(sorted(known))}."
            )
        return filtros.to_meeting_filters().apply(views)

    def metricas_generales(self, args: ConFiltros) -> dict[str, Any]:
        m = compute_metrics(self._views(args.filtros))
        return {
            "cobertura": m.cobertura.model_dump(),
            "conversion": _rate(m.conversion),
            "hallazgos": [
                {
                    "campo": f.campo,
                    "valor": f.valor,
                    "etiqueta": f.etiqueta,
                    "conversion": _rate(f.conversion),
                    "lift": None if f.lift is None else round(f.lift, 2),
                    "p": None if f.p_valor is None else round(f.p_valor, 4),
                    "q": None if f.q_valor is None else round(f.q_valor, 4),
                    "evidencia": f.evidencia.value,
                }
                for f in m.hallazgos
            ],
            "advertencias": m.advertencias,
        }

    def conversion_por_campo(self, args: ConversionPorCampo) -> dict[str, Any]:
        m = compute_metrics(self._views(args.filtros))
        breakdown = (
            m.momentum
            if args.campo == "momentum"
            else next(f for f in m.por_campo if f.campo == args.campo)
        )
        return {
            "campo": breakdown.campo,
            "conversion_general": _rate(m.conversion),
            "valores": [
                {
                    "valor": v.valor,
                    "etiqueta": v.etiqueta,
                    "conversion": _rate(v.conversion),
                    "lift": None if v.lift is None else round(v.lift, 2),
                    "p": None if v.p_valor is None else round(v.p_valor, 4),
                    "q": None if v.q_valor is None else round(v.q_valor, 4),
                    "evidencia": v.evidencia.value,
                }
                for v in breakdown.valores
            ],
        }

    def buscar_reuniones(self, args: BuscarReuniones) -> dict[str, Any]:
        views = self._views(args.filtros)
        if args.orden == "momentum":
            views.sort(key=lambda v: -(v.momentum.puntaje if v.momentum else -1))
        elif args.orden == "cliente":
            views.sort(key=lambda v: v.meeting.cliente.lower())
        else:
            views.sort(
                key=lambda v: v.meeting.fecha.toordinal() if v.meeting.fecha else 0, reverse=True
            )
        return {
            "total": len(views),
            "mostradas": min(len(views), args.limite),
            "reuniones": [_meeting_row(v) for v in views[: args.limite]],
        }

    def ver_reunion(self, args: VerReunion) -> dict[str, Any]:
        view = self.repository.snapshot().by_id.get(args.id.upper())
        if view is None:
            raise ToolInputError(f"No existe la reunión {args.id}. Los IDs van de R001 a R063.")
        m, c = view.meeting, view.classification
        data = _meeting_row(view)
        data["reunion_del_cliente"] = f"{m.n_reunion_cliente} de {m.total_reuniones_cliente}"
        data["problemas_de_datos"] = [i.detail for i in m.issues]
        if c is not None:
            data.update(
                {
                    "detonante": str(c.detonante),
                    "rol_interlocutor": str(c.rol_interlocutor),
                    "idioma": str(c.idioma),
                    "intento_manipulacion": c.intento_manipulacion,
                    "confianza": str(c.confianza),
                    "citas": c.evidencias.model_dump(),
                }
            )
        return data

    def agenda(self, args: Agenda) -> dict[str, Any]:
        snapshot = self.repository.snapshot()
        allowed = {v.meeting.id for v in self._views(args.filtros)}
        items = [i for i in build_agenda(snapshot.views) if i.meeting_id in allowed]
        return {
            "total": len(items),
            "oportunidades": [
                {
                    "id": i.meeting_id,
                    "cliente": i.cliente,
                    "vendedor": i.vendedor,
                    "prioridad": i.prioridad.value,
                    "momentum": i.momentum,
                    "senal_de_compra": i.senal_de_compra,
                    "objecion": i.objecion,
                    "razones": i.razones,
                    "acciones": i.acciones,
                }
                for i in items[: args.limite]
            ],
        }

    def vendedores(self, args: ConFiltros) -> dict[str, Any]:
        m = compute_metrics(self._views(args.filtros))
        return {
            "conversion_general": _rate(m.conversion),
            "vendedores": [
                {
                    "vendedor": s.vendedor,
                    "reuniones": s.reuniones,
                    "conversion": _rate(s.conversion),
                    "momentum_promedio": None
                    if s.momentum_promedio is None
                    else round(s.momentum_promedio, 1),
                    "objeciones": s.objeciones,
                    "dolores": s.dolores,
                }
                for s in m.vendedores
            ],
        }


class ToolInputError(Exception):
    """Entrada inválida: el mensaje vuelve al modelo como tool_result con is_error."""


# ------------------------------------------------------------- definiciones


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    model: type[BaseModel]
    run: Callable[[Toolbox, Any], dict[str, Any]]


TOOLS: list[ToolSpec] = [
    ToolSpec(
        "metricas_generales",
        "Conversión general (con IC 95 %), cobertura de los datos y los hallazgos: los grupos "
        "cuya tasa de cierre se aleja del resto (test de Fisher con corrección de "
        "Benjamini-Hochberg). Úsala primero para preguntas generales.",
        ConFiltros,
        Toolbox.metricas_generales,
    ),
    ToolSpec(
        "conversion_por_campo",
        "Tasa de cierre de cada valor de un campo (por ejemplo, cada objeción), con n, IC 95 %, "
        "lift frente al resto, p, q y nivel de evidencia.",
        ConversionPorCampo,
        Toolbox.conversion_por_campo,
    ),
    ToolSpec(
        "buscar_reuniones",
        "Lista reuniones que cumplen los filtros, con su clasificación y resumen. Sirve para "
        "encontrar ejemplos concretos o buscar un tema con «texto».",
        BuscarReuniones,
        Toolbox.buscar_reuniones,
    ),
    ToolSpec(
        "ver_reunion",
        "Detalle de una reunión: todas sus categorías, las citas textuales que las respaldan y "
        "los problemas de datos de la fila. No incluye la transcripción completa.",
        VerReunion,
        Toolbox.ver_reunion,
    ),
    ToolSpec(
        "agenda",
        "Oportunidades abiertas priorizadas (momentum y señal de compra) con las acciones "
        "sugeridas. Para preguntas sobre en qué enfocarse.",
        Agenda,
        Toolbox.agenda,
    ),
    ToolSpec(
        "vendedores",
        "Conversión, momentum promedio y objeciones y dolores frecuentes por vendedor.",
        ConFiltros,
        Toolbox.vendedores,
    ),
]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}


def _inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Reemplaza los $ref de Pydantic por su definición: un schema plano y autocontenido."""
    defs = schema.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(dict(defs[node["$ref"].split("/")[-1]]))
            return {k: resolve(v) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve(x) for x in node]
        return node

    return resolve(schema)


def tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "name": t.name,
            "description": t.description,
            "input_schema": _inline_refs(t.model.model_json_schema()),
        }
        for t in TOOLS
    ]


def run_tool(toolbox: Toolbox, name: str, raw_input: Any) -> tuple[str, bool]:
    """Ejecuta una herramienta. Devuelve (contenido JSON, es_error)."""
    spec = TOOLS_BY_NAME.get(name)
    if spec is None:
        return f"No existe la herramienta «{name}».", True
    try:
        args = spec.model.model_validate(raw_input or {})
        result = spec.run(toolbox, args)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'entrada'}: {e['msg']}" for e in exc.errors()[:5]
        )
        return f"Entrada inválida: {problems}", True
    except ToolInputError as exc:
        return str(exc), True
    return json.dumps(result, ensure_ascii=False, default=str), False

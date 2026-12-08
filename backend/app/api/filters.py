"""Filtros comunes de /api/meetings, /api/metrics y /api/agenda.

Se reciben como query string, por ejemplo:
    ?vendedor=Ana Gómez&urgencia=alta&urgencia=media&resultado=no_cerrada&q=SAP

Varios valores del mismo filtro se combinan con O; filtros distintos, con Y.
Un filtro por categoría deja fuera las reuniones sin clasificar.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.analytics.momentum import MomentumLevel
from app.data.normalizers import fold
from app.services.repository import MeetingView

Resultado = Literal["cerrada", "no_cerrada", "desconocido"]

CATEGORY_FILTERS = [
    "industria",
    "dolor_principal",
    "urgencia",
    "detonante",
    "acceso_decisor",
    "rol_interlocutor",
    "objecion_principal",
    "siguiente_paso",
]


class MeetingFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str | None = Field(None, description="Texto libre: cliente, resumen o transcripción.")
    vendedor: list[str] = []
    desde: date | None = None
    hasta: date | None = None
    resultado: list[Resultado] = []
    industria: list[str] = []
    dolor_principal: list[str] = []
    urgencia: list[str] = []
    detonante: list[str] = []
    acceso_decisor: list[str] = []
    rol_interlocutor: list[str] = []
    objecion_principal: list[str] = []
    siguiente_paso: list[str] = []
    senal_de_compra: bool | None = None
    momentum: list[MomentumLevel] = []
    incluir_sin_reunion: bool = True

    def _uses_classification(self) -> bool:
        return bool(
            any(getattr(self, f) for f in CATEGORY_FILTERS)
            or self.senal_de_compra is not None
            or self.momentum
        )

    def matches(self, view: MeetingView) -> bool:
        m, c = view.meeting, view.classification
        if not self.incluir_sin_reunion and not m.analizable:
            return False
        if self.vendedor and m.vendedor not in self.vendedor:
            return False
        if self.desde and (m.fecha is None or m.fecha < self.desde):
            return False
        if self.hasta and (m.fecha is None or m.fecha > self.hasta):
            return False
        if self.resultado and _resultado(m.cierre) not in self.resultado:
            return False
        if self._uses_classification():
            if c is None:
                return False
            for field in CATEGORY_FILTERS:
                wanted = getattr(self, field)
                if wanted and str(getattr(c, field)) not in wanted:
                    return False
            if self.senal_de_compra is not None and c.senal_de_compra != self.senal_de_compra:
                return False
            if self.momentum and (
                view.momentum is None or view.momentum.nivel not in self.momentum
            ):
                return False
        if self.q:
            needle = fold(self.q)
            haystack = [m.cliente, m.vendedor or "", m.transcripcion]
            if c is not None:
                haystack.append(c.resumen)
            if not any(needle in fold(text) for text in haystack):
                return False
        return True

    def apply(self, views: list[MeetingView]) -> list[MeetingView]:
        return [v for v in views if self.matches(v)]


class MeetingListParams(MeetingFilters):
    """Filtros más el orden del listado."""

    orden: Literal["fecha", "momentum", "cliente"] = "fecha"


def _resultado(cierre: int | None) -> Resultado:
    if cierre is None:
        return "desconocido"
    return "cerrada" if cierre == 1 else "no_cerrada"

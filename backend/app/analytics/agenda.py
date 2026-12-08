"""Agenda del lunes: qué oportunidades sin cerrar conviene empujar y cómo.

Candidatas: reuniones clasificadas que no terminaron en venta (Cierre 0 o
desconocido), excluyendo clientes que ya compraron en otra reunión (Ciberguarda
cerró en su segunda reunión: la primera ya no es una oportunidad abierta).

Prioridad, transparente y sin modelo oculto:
- parte del nivel de Momentum (alto, medio, bajo);
- sube un nivel si el cliente mostró señal de compra (el indicio más fuerte del
  análisis de conversión).

Las acciones sugeridas salen de reglas fijas por objeción, acceso al decisor y
siguiente paso; cada una explica de dónde viene.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel

from app.analytics.momentum import MomentumLevel
from app.llm.schema import GUIDE_BY_FIELD, AccesoDecisor, Objecion, SiguientePaso
from app.services.repository import MeetingView


class Priority(StrEnum):
    ALTA = "alta"
    MEDIA = "media"
    BAJA = "baja"


_RANK = {Priority.ALTA: 0, Priority.MEDIA: 1, Priority.BAJA: 2}
_FROM_MOMENTUM = {
    MomentumLevel.ALTO: Priority.ALTA,
    MomentumLevel.MEDIO: Priority.MEDIA,
    MomentumLevel.BAJO: Priority.BAJA,
}
_BUMP = {Priority.BAJA: Priority.MEDIA, Priority.MEDIA: Priority.ALTA, Priority.ALTA: Priority.ALTA}

OBJECTION_ACTIONS: dict[Objecion, str] = {
    Objecion.SEGURIDAD_DATOS: "Enviar la documentación de seguridad y agendar el cuestionario con TI.",
    Objecion.INTEGRACION: "Agendar una sesión técnica con TI para revisar la integración vía API.",
    Objecion.VALIDEZ_FIRMA: "Enviar el respaldo legal de la firma electrónica y ofrecer firma "
    "avanzada para los casos que la exigen.",
    Objecion.ADOPCION: "Proponer un piloto con capacitación incluida para el equipo que más "
    "sufre el problema.",
    Objecion.RESISTENCIA_CAMBIO: "Proponer un piloto chico con el equipo más afectado y medir "
    "el resultado antes de escalar.",
    Objecion.PRESUPUESTO: "Ofrecer un plan acotado a un área con un caso de ahorro concreto.",
    Objecion.ALCANCE_FUNCIONAL: "Aclarar el alcance: confirmar si el caso de uso principal calza "
    "antes de invertir más tiempo.",
}

# Objeciones que se resuelven con información o una sesión técnica.
RESOLVABLE = {
    Objecion.SEGURIDAD_DATOS,
    Objecion.INTEGRACION,
    Objecion.VALIDEZ_FIRMA,
    Objecion.ADOPCION,
}


class AgendaItem(BaseModel):
    meeting_id: str
    cliente: str
    vendedor: str | None
    fecha: str | None
    cierre: int | None
    prioridad: Priority
    momentum: int
    momentum_nivel: MomentumLevel
    senal_de_compra: bool
    objecion: str
    objecion_etiqueta: str
    objecion_resoluble: bool
    acceso_decisor: str
    siguiente_paso: str
    razones: list[str]
    acciones: list[str]
    resumen: str


def _label(field: str, value: str) -> str:
    return GUIDE_BY_FIELD[field].values[value].label


def _item(view: MeetingView) -> AgendaItem:
    c = view.classification
    mom = view.momentum
    assert c is not None and mom is not None

    priority = _FROM_MOMENTUM[mom.nivel]
    reasons = [f"Momentum {mom.nivel.value} ({mom.puntaje}/{mom.maximo})."]
    if c.senal_de_compra:
        priority = _BUMP[priority]
        reasons.append("El cliente mostró señal de compra.")

    actions = []
    if c.acceso_decisor is AccesoDecisor.DECISOR_AUSENTE:
        actions.append("Conseguir una reunión con quien decide: no estuvo en la conversación.")
    elif c.acceso_decisor is AccesoDecisor.COMITE:
        actions.append("Preparar material para el comité (caso de negocio, seguridad, precios).")
    if c.objecion_principal in OBJECTION_ACTIONS:
        actions.append(OBJECTION_ACTIONS[c.objecion_principal])
    if c.siguiente_paso in (SiguientePaso.SEGUIMIENTO_ABIERTO, SiguientePaso.NINGUNO):
        actions.append("Fijar una fecha concreta de seguimiento: la reunión terminó sin una.")
    if not actions:
        actions.append("Retomar el siguiente paso acordado.")

    objection = c.objecion_principal
    if objection is not Objecion.NINGUNA:
        reasons.append(f"Objeción principal: {_label('objecion_principal', objection).lower()}.")

    return AgendaItem(
        meeting_id=view.meeting.id,
        cliente=view.meeting.cliente,
        vendedor=view.meeting.vendedor,
        fecha=view.meeting.fecha.isoformat() if view.meeting.fecha else None,
        cierre=view.meeting.cierre,
        prioridad=priority,
        momentum=mom.puntaje,
        momentum_nivel=mom.nivel,
        senal_de_compra=c.senal_de_compra,
        objecion=objection.value,
        objecion_etiqueta=_label("objecion_principal", objection),
        objecion_resoluble=objection in RESOLVABLE,
        acceso_decisor=c.acceso_decisor.value,
        siguiente_paso=c.siguiente_paso.value,
        razones=reasons,
        acciones=actions,
        resumen=c.resumen,
    )


def build_agenda(views: list[MeetingView]) -> list[AgendaItem]:
    won_clients = {v.meeting.cliente_id for v in views if v.meeting.cierre == 1}
    candidates = [
        v
        for v in views
        if v.classification is not None
        and v.meeting.cierre != 1
        and v.meeting.cliente_id not in won_clients
    ]
    items = [_item(v) for v in candidates]
    return sorted(
        items,
        key=lambda i: (_RANK[i.prioridad], -i.momentum, not i.objecion_resoluble, i.meeting_id),
    )

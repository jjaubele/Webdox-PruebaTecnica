"""Índice Momentum: qué tan avanzada quedó una oportunidad después de la reunión.

Suma tres dimensiones que la metodología de ventas consultivas suele mirar
(cuándo, quién decide, qué sigue), de 0 a 2 puntos cada una:

| Dimensión       | 2 puntos                       | 1 punto              | 0 puntos                      |
|-----------------|--------------------------------|----------------------|-------------------------------|
| Urgencia        | alta                           | media                | baja, exploratoria            |
| Acceso decisor  | decisor presente o invitado    | comité               | decisor ausente               |
| Siguiente paso  | compromiso concreto            | seguimiento agendado | seguimiento abierto, ninguno  |

Los pesos se fijaron en el plan, antes de mirar la relación con el cierre, para que el
índice no esté ajustado a estas 58 reuniones. El dashboard muestra la conversión por
nivel de Momentum para que se pueda juzgar si sirve, no para darlo por hecho.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel

from app.llm.schema import AccesoDecisor, Classification, SiguientePaso, Urgencia

POINTS: dict[str, dict[str, int]] = {
    "urgencia": {
        Urgencia.ALTA: 2,
        Urgencia.MEDIA: 1,
        Urgencia.BAJA: 0,
        Urgencia.EXPLORATORIA: 0,
    },
    "acceso_decisor": {
        AccesoDecisor.DECISOR_PRESENTE: 2,
        AccesoDecisor.DECISOR_INVITADO: 2,
        AccesoDecisor.COMITE: 1,
        AccesoDecisor.DECISOR_AUSENTE: 0,
    },
    "siguiente_paso": {
        SiguientePaso.COMPROMISO_CONCRETO: 2,
        SiguientePaso.SEGUIMIENTO_AGENDADO: 1,
        SiguientePaso.SEGUIMIENTO_ABIERTO: 0,
        SiguientePaso.NINGUNO: 0,
    },
}
MAX_SCORE = sum(max(table.values()) for table in POINTS.values())


class MomentumLevel(StrEnum):
    ALTO = "alto"  # 5-6
    MEDIO = "medio"  # 3-4
    BAJO = "bajo"  # 0-2


LEVEL_LABELS = {
    MomentumLevel.ALTO: "Alto (5–6)",
    MomentumLevel.MEDIO: "Medio (3–4)",
    MomentumLevel.BAJO: "Bajo (0–2)",
}


class Momentum(BaseModel):
    puntaje: int
    maximo: int = MAX_SCORE
    nivel: MomentumLevel
    componentes: dict[str, int]


def level_for(score: int) -> MomentumLevel:
    if score >= 5:
        return MomentumLevel.ALTO
    if score >= 3:
        return MomentumLevel.MEDIO
    return MomentumLevel.BAJO


def momentum(classification: Classification) -> Momentum:
    parts = {field: table[getattr(classification, field)] for field, table in POINTS.items()}
    score = sum(parts.values())
    return Momentum(puntaje=score, nivel=level_for(score), componentes=parts)

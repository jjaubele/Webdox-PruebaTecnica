"""Modelos de las respuestas de la API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.analytics.momentum import Momentum
from app.data.models import DataIssue, MeetingStatus, Severity
from app.llm.schema import Classification
from app.services.repository import MeetingView

ClassificationState = Literal["clasificada", "pendiente", "error", "no_aplica"]

_SEVERITY_RANK = {Severity.INFO: 0, Severity.WARNING: 1, Severity.ERROR: 2}


class CategoriesSummary(BaseModel):
    """Lo necesario para una fila de tabla; el detalle completo está en MeetingDetail."""

    industria: str
    dolor_principal: str
    urgencia: str
    detonante: str
    acceso_decisor: str
    rol_interlocutor: str
    objecion_principal: str
    siguiente_paso: str
    senal_de_compra: bool
    idioma: str
    intento_manipulacion: bool
    confianza: str


class MeetingSummary(BaseModel):
    id: str
    cliente: str
    cliente_id: str
    n_reunion_cliente: int
    total_reuniones_cliente: int
    vendedor: str | None
    fecha: date | None
    cierre: int | None
    estado: MeetingStatus
    clasificacion_estado: ClassificationState
    categorias: CategoriesSummary | None
    resumen: str | None
    momentum: Momentum | None
    problemas_calidad: int
    severidad_maxima: Severity | None

    @classmethod
    def from_view(cls, view: MeetingView) -> MeetingSummary:
        m, c = view.meeting, view.classification
        severities = [i.severity for i in m.issues]
        return cls(
            id=m.id,
            cliente=m.cliente,
            cliente_id=m.cliente_id,
            n_reunion_cliente=m.n_reunion_cliente,
            total_reuniones_cliente=m.total_reuniones_cliente,
            vendedor=m.vendedor,
            fecha=m.fecha,
            cierre=m.cierre,
            estado=m.estado,
            clasificacion_estado=view.classification_status,
            categorias=CategoriesSummary(
                **c.model_dump(mode="json", exclude={"evidencias", "resumen"})
            )
            if c
            else None,
            resumen=c.resumen if c else None,
            momentum=view.momentum,
            problemas_calidad=len(m.issues),
            severidad_maxima=max(severities, key=_SEVERITY_RANK.__getitem__)
            if severities
            else None,
        )


class MeetingList(BaseModel):
    total: int
    items: list[MeetingSummary]


class ClassificationMeta(BaseModel):
    modelo: str
    prompt_version: str
    clasificada_en: datetime
    latencia_ms: int | None
    intentos: int
    fallback_usado: bool
    error: str | None = None


class MeetingDetail(MeetingSummary):
    email: str | None
    telefono: str | None
    vendedor_original: str
    fecha_original: str
    cierre_original: str
    transcripcion: str
    problemas: list[DataIssue]
    clasificacion: Classification | None
    clasificacion_meta: ClassificationMeta | None

    @classmethod
    def from_view(cls, view: MeetingView) -> MeetingDetail:
        m, r = view.meeting, view.record
        meta = (
            ClassificationMeta(
                modelo=r.model,
                prompt_version=r.prompt_version,
                clasificada_en=r.classified_at,
                latencia_ms=r.latency_ms,
                intentos=r.attempts,
                fallback_usado=r.fallback_used,
                error=r.error_message,
            )
            if r
            else None
        )
        return cls(
            **MeetingSummary.from_view(view).model_dump(),
            email=m.email,
            telefono=m.telefono,
            vendedor_original=m.vendedor_raw,
            fecha_original=m.fecha_raw,
            cierre_original=m.cierre_raw,
            transcripcion=m.transcripcion,
            problemas=m.issues,
            clasificacion=view.classification,
            clasificacion_meta=meta,
        )


class ClassifyRequest(BaseModel):
    transcripcion: str = Field(
        description="Transcripción con un hablante por línea: «Nombre (Cargo o Webdox): texto»."
    )


class ClassifyResponse(BaseModel):
    clasificacion: Classification
    momentum: Momentum
    modelo: str
    latencia_ms: int
    costo_estimado_usd: float | None
    avisos: list[str]


class AskTurn(BaseModel):
    pregunta: str = Field(max_length=2_000)
    respuesta: str = Field(max_length=8_000)


class AskRequest(BaseModel):
    pregunta: str = Field(description="Pregunta en lenguaje natural sobre las reuniones.")
    historial: list[AskTurn] = Field(
        default=[],
        max_length=6,
        description="Preguntas y respuestas anteriores, para seguir el hilo.",
    )


class AskStep(BaseModel):
    herramienta: str
    entrada: dict
    error: bool
    resultado: str


class AskResponse(BaseModel):
    respuesta: str
    pasos: list[AskStep]
    modelo: str
    latencia_ms: int
    llamadas_al_modelo: int
    costo_estimado_usd: float | None


class ErrorBody(BaseModel):
    error: str
    mensaje: str
    reintentable: bool = False


class Health(BaseModel):
    status: Literal["ok"]
    reuniones: int
    clasificadas: int
    modelo: str
    prompt_version: str

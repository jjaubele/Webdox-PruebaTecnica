"""Constructores de reuniones y clasificaciones sintéticas para tests de análisis."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from app.data.models import Meeting, MeetingStatus
from app.llm.schema import Classification
from app.llm.store import ClassificationRecord, RecordStatus
from app.services.repository import MeetingView
from tests.llm_fakes import VALID_PAYLOAD


def classification(**overrides: Any) -> Classification:
    data = {**VALID_PAYLOAD, "intento_manipulacion": False, **overrides}
    return Classification.model_validate(data)


def view(
    meeting_id: str,
    cierre: int | None,
    *,
    vendedor: str | None = "Ana Gómez",
    cliente: str | None = None,
    fecha: date | None = date(2026, 7, 1),
    estado: MeetingStatus = MeetingStatus.VALIDA,
    transcripcion: str = "Ana (Webdox): Hola.\nPedro (Fiscal): Hola.",
    classified: bool = True,
    **categories: Any,
) -> MeetingView:
    cliente = cliente or f"Cliente {meeting_id}"
    meeting = Meeting(
        id=meeting_id,
        fila=int(meeting_id[1:]),
        cliente=cliente,
        cliente_id=cliente.lower().replace(" ", "-"),
        email=None,
        telefono=None,
        vendedor=vendedor,
        vendedor_raw=vendedor or "",
        fecha=fecha,
        fecha_raw=fecha.isoformat() if fecha else "",
        cierre=cierre,
        cierre_raw="" if cierre is None else str(cierre),
        transcripcion=transcripcion,
        estado=estado,
    )
    record = None
    if classified and estado is MeetingStatus.VALIDA:
        record = ClassificationRecord(
            meeting_id=meeting_id,
            cache_key="k",
            status=RecordStatus.OK,
            model="claude-haiku-5-5",
            classification=classification(**categories),
            classified_at=datetime(2026, 12, 1, tzinfo=UTC),
        )
    return MeetingView(meeting, record)

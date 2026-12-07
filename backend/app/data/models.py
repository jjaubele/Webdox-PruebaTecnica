"""Modelos del dominio de datos: reunión limpia, problemas de calidad y reporte."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class Severity(StrEnum):
    INFO = "info"  # Se corrigió sin pérdida de información.
    WARNING = "warning"  # Dato faltante o descartado que no afecta el análisis principal.
    ERROR = "error"  # Afecta el análisis: el dato queda fuera de alguna métrica.


class IssueCode(StrEnum):
    CLIENTE_FALTANTE = "cliente_faltante"
    CLIENTE_ESPACIOS = "cliente_espacios"
    CLIENTE_MULTIPLES_REUNIONES = "cliente_multiples_reuniones"
    EMAIL_FALTANTE = "email_faltante"
    EMAIL_INVALIDO = "email_invalido"
    TELEFONO_FALTANTE = "telefono_faltante"
    TELEFONO_INVALIDO = "telefono_invalido"
    TELEFONO_REFORMATEADO = "telefono_reformateado"
    VENDEDOR_VARIANTE = "vendedor_variante"
    VENDEDOR_FALTANTE = "vendedor_faltante"
    VENDEDOR_INFERIDO = "vendedor_inferido"
    FECHA_FALTANTE = "fecha_faltante"
    FECHA_FORMATO_ALTERNATIVO = "fecha_formato_alternativo"
    FECHA_INVALIDA = "fecha_invalida"
    FECHA_SOSPECHOSA = "fecha_sospechosa"
    CIERRE_REFORMATEADO = "cierre_reformateado"
    CIERRE_FALTANTE = "cierre_faltante"
    CIERRE_INVALIDO = "cierre_invalido"
    TRANSCRIPCION_VACIA = "transcripcion_vacia"
    TRANSCRIPCION_SIN_DIALOGO = "transcripcion_sin_dialogo"
    TRANSCRIPCION_EXTENSA = "transcripcion_extensa"
    POSIBLE_PROMPT_INJECTION = "posible_prompt_injection"
    DUPLICADO_ELIMINADO = "duplicado_eliminado"


class MeetingStatus(StrEnum):
    VALIDA = "valida"  # Hay una conversación que se puede clasificar.
    SIN_REUNION = "sin_reunion"  # Transcripción vacía o sin diálogo: no se envía al LLM.


class DataIssue(BaseModel):
    code: IssueCode
    field: str
    severity: Severity
    raw_value: str | None = None
    detail: str


class Meeting(BaseModel):
    """Una reunión comercial después de la limpieza."""

    id: str
    fila: int = Field(description="Número de fila de datos en el CSV original (1 = primera).")
    cliente: str
    cliente_id: str
    n_reunion_cliente: int = 1
    total_reuniones_cliente: int = 1
    email: str | None
    telefono: str | None
    vendedor: str | None
    vendedor_raw: str
    fecha: date | None
    fecha_raw: str
    cierre: int | None = Field(description="1 = cerrada, 0 = no cerrada, None = desconocido.")
    cierre_raw: str
    transcripcion: str
    estado: MeetingStatus
    issues: list[DataIssue] = Field(default_factory=list)

    @property
    def analizable(self) -> bool:
        """Se puede enviar al LLM y entra en las métricas por categoría."""
        return self.estado is MeetingStatus.VALIDA

    @property
    def cierre_conocido(self) -> bool:
        return self.cierre is not None


class DroppedRow(BaseModel):
    fila: int
    motivo: IssueCode
    duplicado_de: str
    detail: str


class IssueSummary(BaseModel):
    code: IssueCode
    severity: Severity
    title: str
    decision: str
    count: int
    meeting_ids: list[str]


class DataQualityReport(BaseModel):
    total_filas: int
    reuniones: int
    reuniones_analizables: int
    reuniones_con_cierre_conocido: int
    filas_eliminadas: list[DroppedRow]
    issues: list[IssueSummary]

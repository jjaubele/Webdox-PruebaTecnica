"""Caché persistente de clasificaciones (`data/classifications.json`).

Cada registro guarda una `cache_key` que depende de la transcripción, la versión del
prompt, el schema, el modelo y el esfuerzo. Si cualquiera de esos cambia, la reunión
se vuelve a clasificar; si no, se reutiliza. Así el batch es idempotente: correrlo
de nuevo solo procesa lo nuevo, lo modificado o lo que falló.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

from app.llm.client import OUTPUT_SCHEMA
from app.llm.errors import LLMErrorKind
from app.llm.prompt import PROMPT_VERSION
from app.llm.schema import Classification

STORE_FORMAT_VERSION = 1
_SCHEMA_HASH = hashlib.sha256(json.dumps(OUTPUT_SCHEMA, sort_keys=True).encode()).hexdigest()[:12]


def cache_key(transcript: str, model: str, effort: str) -> str:
    material = "\n".join([PROMPT_VERSION, _SCHEMA_HASH, model, effort, transcript])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


class RecordStatus(StrEnum):
    OK = "ok"
    ERROR = "error"


class UsageRecord(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


class ClassificationRecord(BaseModel):
    meeting_id: str
    cache_key: str
    status: RecordStatus
    prompt_version: str = PROMPT_VERSION
    model: str
    classification: Classification | None = None
    error_kind: LLMErrorKind | None = None
    error_message: str | None = None
    usage: UsageRecord = Field(default_factory=UsageRecord)
    latency_ms: int | None = None
    attempts: int = 0
    fallback_used: bool = False
    classified_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class StoreFile(BaseModel):
    format_version: int = STORE_FORMAT_VERSION
    records: dict[str, ClassificationRecord] = Field(default_factory=dict)


class ClassificationStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._data = self._load()

    def _load(self) -> StoreFile:
        if not self.path.exists():
            return StoreFile()
        try:
            return StoreFile.model_validate_json(self.path.read_text(encoding="utf-8"))
        except ValueError:
            # Archivo corrupto o de otra versión: se respalda y se parte de cero,
            # en vez de impedir que la aplicación arranque.
            backup = self.path.with_suffix(".invalid.json")
            self.path.replace(backup)
            return StoreFile()

    @property
    def records(self) -> dict[str, ClassificationRecord]:
        return self._data.records

    def get(self, meeting_id: str) -> ClassificationRecord | None:
        return self._data.records.get(meeting_id)

    def is_fresh(self, meeting_id: str, key: str) -> bool:
        record = self.get(meeting_id)
        return record is not None and record.status is RecordStatus.OK and record.cache_key == key

    def put(self, record: ClassificationRecord) -> None:
        self._data.records[record.meeting_id] = record

    def save(self) -> None:
        """Escritura atómica: un corte a mitad nunca deja el archivo a medias."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        ordered = StoreFile(records=dict(sorted(self._data.records.items())))
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(ordered.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

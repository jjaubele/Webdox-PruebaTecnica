"""Datos que sirve la API: reuniones limpias unidas a su clasificación.

La API no llama al LLM para el dataset: lee `data/classifications.json`, que
genera el batch (`scripts/classify_batch.py`). Si el CSV o las clasificaciones
cambian en disco, el repositorio se recarga en la siguiente consulta.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from app.analytics.momentum import Momentum, momentum
from app.core.config import BACKEND_DIR, Settings
from app.data import CleanDataset, load_clean_dataset
from app.data.models import DataQualityReport, Meeting
from app.llm.schema import Classification
from app.llm.store import ClassificationRecord, ClassificationStore, RecordStatus

VALIDATION_REPORT_PATH = BACKEND_DIR / "data" / "validation_report.json"


@dataclass(frozen=True)
class MeetingView:
    meeting: Meeting
    record: ClassificationRecord | None

    @property
    def classification(self) -> Classification | None:
        if self.record and self.record.status is RecordStatus.OK:
            return self.record.classification
        return None

    @cached_property
    def momentum(self) -> Momentum | None:
        return momentum(self.classification) if self.classification else None

    @property
    def classification_status(self) -> str:
        """clasificada · pendiente · error · no_aplica (sin reunión)."""
        if not self.meeting.analizable:
            return "no_aplica"
        if self.classification is not None:
            return "clasificada"
        if self.record is not None and self.record.status is RecordStatus.ERROR:
            return "error"
        return "pendiente"


@dataclass(frozen=True)
class Snapshot:
    dataset: CleanDataset
    views: list[MeetingView]
    by_id: dict[str, MeetingView]

    @property
    def quality(self) -> DataQualityReport:
        return self.dataset.report


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except FileNotFoundError:
        return None


class Repository:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._snapshot: Snapshot | None = None
        self._stamp: tuple[float | None, float | None] | None = None

    def _current_stamp(self) -> tuple[float | None, float | None]:
        return (
            _mtime(self.settings.data_csv_path),
            _mtime(self.settings.classifications_path),
        )

    def _build(self) -> Snapshot:
        dataset = load_clean_dataset(self.settings.data_csv_path, self.settings.reference_date)
        store = ClassificationStore(self.settings.classifications_path)
        views = [MeetingView(m, store.get(m.id)) for m in dataset.meetings]
        return Snapshot(dataset=dataset, views=views, by_id={v.meeting.id: v for v in views})

    def snapshot(self) -> Snapshot:
        stamp = self._current_stamp()
        with self._lock:
            if self._snapshot is None or stamp != self._stamp:
                self._snapshot = self._build()
                self._stamp = stamp
            return self._snapshot

    def validation_report(self) -> dict[str, Any] | None:
        if not VALIDATION_REPORT_PATH.exists():
            return None
        return json.loads(VALIDATION_REPORT_PATH.read_text(encoding="utf-8"))

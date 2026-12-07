"""Clasificación en lote de las reuniones, con caché y control de errores.

- Solo se envían al LLM las reuniones analizables cuya clasificación no esté al día.
- Se procesan `concurrency` reuniones en paralelo.
- Cada resultado (éxito o error) se guarda de inmediato: un corte no pierde trabajo.
- Un error fatal (credenciales, saldo, modelo inválido) detiene el lote: los demás
  fallarían igual. Varios errores transitorios seguidos también lo detienen.
- Un error transitorio en una reunión no detiene el resto; esa reunión queda como
  error y se reintenta la próxima vez que se corra el lote.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from app.data.models import Meeting
from app.llm.client import ClaudeClassifier, Usage
from app.llm.errors import LLMError, LLMErrorKind
from app.llm.store import (
    ClassificationRecord,
    ClassificationStore,
    RecordStatus,
    UsageRecord,
    cache_key,
)

MAX_CONSECUTIVE_TRANSIENT_ERRORS = 5


@dataclass
class BatchSummary:
    analizables: int = 0
    reutilizadas: int = 0
    clasificadas: int = 0
    fallidas: int = 0
    no_procesadas: int = 0
    errores: Counter[LLMErrorKind] = field(default_factory=Counter)
    usage: Usage = field(default_factory=Usage)
    abort_error: LLMError | None = None


class BatchAborted(Exception):
    def __init__(self, error: LLMError, summary: BatchSummary) -> None:
        self.error = error
        self.summary = summary
        super().__init__(str(error))


ProgressCallback = Callable[[Meeting, ClassificationRecord], None]


def key_for(meeting: Meeting, classifier: ClaudeClassifier) -> str:
    return cache_key(meeting.transcripcion, classifier.model, classifier.settings.llm_effort)


async def classify_meetings(
    meetings: Iterable[Meeting],
    classifier: ClaudeClassifier,
    store: ClassificationStore,
    *,
    concurrency: int = 4,
    force: bool = False,
    on_result: ProgressCallback | None = None,
) -> BatchSummary:
    summary = BatchSummary()
    analizables = [m for m in meetings if m.analizable]
    summary.analizables = len(analizables)

    pending = []
    for meeting in analizables:
        if not force and store.is_fresh(meeting.id, key_for(meeting, classifier)):
            summary.reutilizadas += 1
        else:
            pending.append(meeting)

    semaphore = asyncio.Semaphore(max(1, concurrency))
    lock = asyncio.Lock()
    consecutive_transient = 0

    async def process(meeting: Meeting) -> None:
        nonlocal consecutive_transient
        async with semaphore:
            if summary.abort_error is not None:
                summary.no_procesadas += 1
                return
            key = key_for(meeting, classifier)
            try:
                result = await classifier.classify(meeting.transcripcion)
            except LLMError as error:
                record = ClassificationRecord(
                    meeting_id=meeting.id,
                    cache_key=key,
                    status=RecordStatus.ERROR,
                    model=classifier.model,
                    error_kind=error.kind,
                    error_message=str(error),
                )
                async with lock:
                    summary.fallidas += 1
                    summary.errores[error.kind] += 1
                    if error.retryable:
                        consecutive_transient += 1
                    if error.fatal or consecutive_transient >= MAX_CONSECUTIVE_TRANSIENT_ERRORS:
                        summary.abort_error = summary.abort_error or error
                    store.put(record)
                    store.save()
            else:
                record = ClassificationRecord(
                    meeting_id=meeting.id,
                    cache_key=key,
                    status=RecordStatus.OK,
                    model=result.model,
                    classification=result.classification,
                    usage=UsageRecord(**vars(result.usage)),
                    latency_ms=result.latency_ms,
                    attempts=result.attempts,
                    fallback_used=result.fallback_used,
                )
                async with lock:
                    summary.clasificadas += 1
                    summary.usage = summary.usage + result.usage
                    consecutive_transient = 0
                    store.put(record)
                    store.save()
            if on_result:
                on_result(meeting, record)

    await asyncio.gather(*(process(m) for m in pending))

    if summary.abort_error is not None:
        raise BatchAborted(summary.abort_error, summary)
    return summary

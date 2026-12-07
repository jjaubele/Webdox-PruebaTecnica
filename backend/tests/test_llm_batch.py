import asyncio
import json
from datetime import date

import anthropic
import pytest

from app.data.cleaning import clean_rows
from app.data.loader import RawRow
from app.llm.classifier import MAX_CONSECUTIVE_TRANSIENT_ERRORS, BatchAborted, classify_meetings
from app.llm.client import ClaudeClassifier
from app.llm.errors import LLMErrorKind
from app.llm.store import ClassificationStore, RecordStatus
from tests.llm_fakes import FakeAnthropic, api_error, make_response, make_settings


def meetings(n: int, *, with_empty: bool = False):
    rows = [
        RawRow(
            fila=i,
            values={
                "cliente": f"Cliente {i}",
                "email": f"c{i}@x.cl",
                "telefono": "+56911111111",
                "vendedor": "Ana Gómez",
                "fecha": f"2026-07-{i:02d}",
                "cierre": "1",
                "transcripcion": f"Ana (Webdox): Hola {i}\nPepe (Fiscal): Hola",
            },
        )
        for i in range(1, n + 1)
    ]
    if with_empty:
        rows.append(
            RawRow(fila=99, values={**rows[0].values, "cliente": "Vacío", "transcripcion": ""})
        )
    return clean_rows(rows, date(2026, 12, 6)).meetings


def run(items, outcomes, store, **kwargs):
    fake = FakeAnthropic(outcomes)
    classifier = ClaudeClassifier(make_settings(), client=fake)
    summary = asyncio.run(classify_meetings(items, classifier, store, concurrency=1, **kwargs))
    return fake, summary


@pytest.fixture
def store(tmp_path):
    return ClassificationStore(tmp_path / "classifications.json")


def test_only_meetings_with_dialogue_are_sent(store):
    items = meetings(2, with_empty=True)
    fake, summary = run(items, [make_response(), make_response()], store)
    assert len(fake.calls) == 2
    assert summary.analizables == 2
    assert summary.clasificadas == 2
    assert "R099" not in store.records


def test_second_run_reuses_cache_and_force_does_not(store):
    items = meetings(2)
    run(items, [make_response(), make_response()], store)

    fake, summary = run(items, [], store)
    assert fake.calls == []
    assert summary.reutilizadas == 2

    fake, summary = run(items, [make_response(), make_response()], store, force=True)
    assert len(fake.calls) == 2


def test_cache_is_invalidated_when_transcript_changes(store):
    items = meetings(1)
    run(items, [make_response()], store)
    changed = [
        items[0].model_copy(update={"transcripcion": items[0].transcripcion + "\nX (Y): más"})
    ]
    fake, _ = run(changed, [make_response()], store)
    assert len(fake.calls) == 1


def test_results_are_persisted_to_disk(store, tmp_path):
    run(meetings(1), [make_response()], store)
    reloaded = ClassificationStore(tmp_path / "classifications.json")
    record = reloaded.get("R001")
    assert record.status is RecordStatus.OK
    assert record.classification.dolor_principal == "repositorio"
    assert record.usage.output_tokens == 300


def test_transient_error_is_recorded_and_batch_continues(store):
    items = meetings(3)
    outcomes = [make_response(), api_error(anthropic.RateLimitError, 429), make_response()]
    _, summary = run(items, outcomes, store)
    assert summary.clasificadas == 2
    assert summary.fallidas == 1
    assert summary.errores[LLMErrorKind.RATE_LIMIT] == 1
    assert store.get("R002").status is RecordStatus.ERROR

    # La reunión con error se reintenta en la siguiente corrida; las otras no.
    fake, summary = run(items, [make_response()], store)
    assert len(fake.calls) == 1
    assert store.get("R002").status is RecordStatus.OK


def test_fatal_error_stops_the_batch(store):
    items = meetings(4)
    outcomes = [make_response(), api_error(anthropic.AuthenticationError, 401)]
    fake = FakeAnthropic(outcomes)
    classifier = ClaudeClassifier(make_settings(), client=fake)
    with pytest.raises(BatchAborted) as info:
        asyncio.run(classify_meetings(items, classifier, store, concurrency=1))
    assert info.value.error.kind is LLMErrorKind.AUTH
    assert info.value.summary.clasificadas == 1
    assert info.value.summary.no_procesadas == 2
    assert len(fake.calls) == 2  # no siguió llamando con una credencial inválida
    assert store.get("R001").status is RecordStatus.OK  # lo ya hecho quedó guardado


def test_many_consecutive_transient_errors_stop_the_batch(store):
    n = MAX_CONSECUTIVE_TRANSIENT_ERRORS + 3
    outcomes = [api_error(anthropic.OverloadedError, 529)] * n
    fake = FakeAnthropic(outcomes)
    classifier = ClaudeClassifier(make_settings(), client=fake)
    with pytest.raises(BatchAborted) as info:
        asyncio.run(classify_meetings(meetings(n), classifier, store, concurrency=1))
    assert info.value.error.kind is LLMErrorKind.OVERLOADED
    assert len(fake.calls) == MAX_CONSECUTIVE_TRANSIENT_ERRORS


def test_corrupt_store_is_backed_up_instead_of_crashing(tmp_path):
    path = tmp_path / "classifications.json"
    path.write_text("{esto no es json", encoding="utf-8")
    store = ClassificationStore(path)
    assert store.records == {}
    assert (tmp_path / "classifications.invalid.json").exists()


def test_store_file_is_valid_json_sorted_by_id(store, tmp_path):
    run(meetings(3), [make_response()] * 3, store)
    data = json.loads((tmp_path / "classifications.json").read_text(encoding="utf-8"))
    assert list(data["records"]) == ["R001", "R002", "R003"]

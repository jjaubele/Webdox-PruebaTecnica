"""Clasifica las reuniones con el LLM y guarda el resultado en data/classifications.json.

Uso (desde backend/):
    python -m scripts.classify_batch                    # todo lo pendiente
    python -m scripts.classify_batch --ids R001,R027    # solo esas reuniones
    python -m scripts.classify_batch --limit 3          # las primeras 3 pendientes
    python -m scripts.classify_batch --force            # reclasifica aunque esté en caché
    python -m scripts.classify_batch --show-prompt R027 # muestra el prompt, sin llamar a la API

Para experimentos (comparar modelos) sin tocar data/classifications.json:
    python -m scripts.classify_batch --model claude-sonnet-5-5 --output data/runs/sonnet.json
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from app.core.config import get_settings
from app.data import DataLoadError, load_clean_dataset
from app.data.models import Meeting
from app.llm.classifier import BatchAborted, BatchSummary, classify_meetings
from app.llm.client import ClaudeClassifier
from app.llm.pricing import estimate_cost_usd
from app.llm.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_message
from app.llm.store import ClassificationRecord, ClassificationStore, RecordStatus


def _print_result(meeting: Meeting, record: ClassificationRecord) -> None:
    if record.status is RecordStatus.OK and record.classification:
        c = record.classification
        extra = " [fallback]" if record.fallback_used else ""
        flag = " ⚠ manipulación" if c.intento_manipulacion else ""
        print(
            f"  ✓ {meeting.id} {meeting.cliente[:32]:32} {c.dolor_principal:18} "
            f"urg={c.urgencia:12} decisor={c.acceso_decisor:17} "
            f"({record.latency_ms} ms){extra}{flag}"
        )
    else:
        print(
            f"  ✗ {meeting.id} {meeting.cliente[:32]:32} {record.error_kind}: {record.error_message}"
        )


def _print_summary(summary: BatchSummary, model: str) -> None:
    print("\nResumen")
    print(f"  Reuniones analizables:   {summary.analizables}")
    print(f"  Reutilizadas de caché:   {summary.reutilizadas}")
    print(f"  Clasificadas ahora:      {summary.clasificadas}")
    print(f"  Con error:               {summary.fallidas}")
    if summary.no_procesadas:
        print(f"  No procesadas (lote detenido): {summary.no_procesadas}")
    for kind, count in summary.errores.items():
        print(f"    - {kind}: {count}")
    u = summary.usage
    print(
        f"  Tokens: entrada {u.input_tokens}, salida {u.output_tokens}, "
        f"caché leída {u.cache_read_input_tokens}, caché escrita {u.cache_creation_input_tokens}"
    )
    cost = estimate_cost_usd(model, u)
    if cost is not None:
        print(f"  Costo estimado: US$ {cost:.4f}")


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--ids", help="IDs separados por coma (por ejemplo, R001,R027).")
    parser.add_argument("--limit", type=int, help="Máximo de reuniones a procesar.")
    parser.add_argument("--force", action="store_true", help="Ignora la caché.")
    parser.add_argument("--concurrency", type=int, default=settings.llm_concurrency)
    parser.add_argument(
        "--show-prompt", metavar="ID", help="Imprime el prompt de una reunión y sale."
    )
    parser.add_argument("--model", help=f"Modelo a usar (por defecto {settings.llm_model}).")
    parser.add_argument(
        "--output",
        type=Path,
        help=f"Archivo de resultados (por defecto {settings.classifications_path}).",
    )
    args = parser.parse_args()
    if args.model:
        settings = settings.model_copy(update={"llm_model": args.model})
    output = args.output or settings.classifications_path

    try:
        dataset = load_clean_dataset(settings.data_csv_path, settings.reference_date)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    by_id = dataset.by_id()

    if args.show_prompt:
        meeting = by_id.get(args.show_prompt)
        if meeting is None:
            print(f"No existe la reunión {args.show_prompt}.", file=sys.stderr)
            return 1
        print(f"=== SYSTEM (prompt {PROMPT_VERSION}) ===\n{SYSTEM_PROMPT}\n")
        print(f"=== USER ===\n{build_user_message(meeting.transcripcion)}")
        return 0

    meetings = dataset.meetings
    if args.ids:
        wanted = [i.strip().upper() for i in args.ids.split(",") if i.strip()]
        unknown = [i for i in wanted if i not in by_id]
        if unknown:
            print(f"IDs desconocidos: {', '.join(unknown)}", file=sys.stderr)
            return 1
        meetings = [by_id[i] for i in wanted]

    store = ClassificationStore(output)
    classifier = ClaudeClassifier(settings)

    if args.limit is not None:
        from app.llm.classifier import key_for

        pending = [
            m
            for m in meetings
            if m.analizable and (args.force or not store.is_fresh(m.id, key_for(m, classifier)))
        ]
        meetings = pending[: args.limit]

    print(
        f"Modelo {classifier.model} · esfuerzo {settings.llm_effort} · prompt {PROMPT_VERSION} · "
        f"concurrencia {args.concurrency}"
    )
    try:
        summary = asyncio.run(
            classify_meetings(
                meetings,
                classifier,
                store,
                concurrency=args.concurrency,
                force=args.force,
                on_result=_print_result,
            )
        )
    except BatchAborted as aborted:
        _print_summary(aborted.summary, classifier.model)
        print(f"\nLote detenido: {aborted.error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrumpido. Lo ya clasificado quedó guardado.", file=sys.stderr)
        return 130

    _print_summary(summary, classifier.model)
    print(f"\nResultados en {output}")
    return 0 if summary.fallidas == 0 else 3


if __name__ == "__main__":
    raise SystemExit(main())

"""Valida las clasificaciones contra el set etiquetado a mano y contra las reglas.

Uso (desde backend/):
    python -m scripts.validate                      # producción + reglas + data/runs/*.json
    python -m scripts.validate --pair a,b           # además, acuerdo entre dos fuentes
    python -m scripts.validate --json               # escribe data/validation_report.json

Fuentes:
- produccion: data/classifications.json (lo que usa la app).
- reglas: clasificador por frases de la plantilla (app/validation/rules.py).
- cada archivo de data/runs/ (corridas de comparación: otros modelos o prompts).
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.core.config import BACKEND_DIR, get_settings
from app.data import load_clean_dataset
from app.llm.client import Usage
from app.llm.pricing import estimate_cost_usd
from app.llm.store import ClassificationStore, RecordStatus
from app.validation.agreement import GoldReport, compare_sources, score_against_gold
from app.validation.gold import EVALUATED_FIELDS, load_gold
from app.validation.rules import classify_by_rules

GOLD_PATH = BACKEND_DIR / "data" / "gold_labels.json"
RUNS_DIR = BACKEND_DIR / "data" / "runs"
REPORT_PATH = BACKEND_DIR / "data" / "validation_report.json"


def _load_llm_source(path: Path) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    store = ClassificationStore(path)
    preds, costs, latencies, models, prompts, confidence = {}, [], [], set(), set(), {}
    for meeting_id, record in store.records.items():
        if record.status is not RecordStatus.OK or record.classification is None:
            continue
        preds[meeting_id] = record.classification.model_dump(mode="json")
        confidence[meeting_id] = record.classification.confianza.value
        models.add(record.model)
        prompts.add(record.prompt_version)
        cost = estimate_cost_usd(record.model, Usage(**record.usage.model_dump()))
        if cost is not None:
            costs.append(cost)
        if record.latency_ms is not None:
            latencies.append(record.latency_ms)
    meta = {
        "archivo": str(path.relative_to(BACKEND_DIR)),
        "modelos": sorted(models),
        "prompts": sorted(prompts),
        "reuniones": len(preds),
        "costo_medio_usd": statistics.mean(costs) if costs else None,
        "latencia_mediana_ms": statistics.median(latencies) if latencies else None,
        "confianza": confidence,
    }
    return preds, meta


def _gold_section(report: GoldReport) -> dict[str, Any]:
    return {
        "aciertos": report.hits,
        "n": report.n,
        "exactitud": round(report.accuracy, 4),
        "reuniones_evaluadas": len(report.evaluated),
        "reuniones_sin_error": report.exact_meetings,
        "faltantes": report.missing_meetings,
        "por_campo": {
            f.field: {
                "aciertos": f.hits,
                "n": f.n,
                "exactitud": round(f.accuracy, 4),
                "ic95": [round(x, 3) for x in f.ci95],
            }
            for f in report.fields
        },
        "errores": [asdict(m) for m in report.misses],
    }


def _subset(gold, ids):
    return {i: gold[i] for i in ids}


def _print_gold(name: str, set_name: str, report: GoldReport) -> None:
    if not report.evaluated:
        return
    lo, hi = _wilson_overall(report)
    print(
        f"  {name:32} {set_name:7} {report.accuracy:6.1%}  ({report.hits}/{report.n}, "
        f"IC95 {lo:.0%}–{hi:.0%})  reuniones sin error {report.exact_meetings}/"
        f"{len(report.evaluated)}"
    )


def _wilson_overall(report: GoldReport) -> tuple[float, float]:
    from app.analytics.stats import wilson_interval

    return wilson_interval(report.hits, report.n)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--pair", action="append", default=[], help="Dos fuentes: a,b")
    parser.add_argument("--json", action="store_true", help=f"Escribe {REPORT_PATH.name}.")
    parser.add_argument("--verbose", action="store_true", help="Lista cada error.")
    args = parser.parse_args()

    settings = get_settings()
    dataset = load_clean_dataset(settings.data_csv_path, settings.reference_date)
    gold, sets = load_gold(GOLD_PATH)

    sources: dict[str, dict[str, dict[str, Any]]] = {}
    metas: dict[str, dict[str, Any]] = {}
    rules_skip: dict[str, set[str]] = {}
    rules: dict[str, dict[str, Any]] = {}
    for meeting in dataset.meetings:
        if meeting.analizable:
            result = classify_by_rules(meeting.transcripcion)
            rules[meeting.id] = result.labels
            rules_skip[meeting.id] = result.sin_regla
    sources["reglas"] = rules

    if settings.classifications_path.exists():
        sources["produccion"], metas["produccion"] = _load_llm_source(settings.classifications_path)
    for path in sorted(RUNS_DIR.glob("*.json")):
        sources[path.stem], metas[path.stem] = _load_llm_source(path)

    report: dict[str, Any] = {"campos": EVALUATED_FIELDS, "conjuntos": sets, "fuentes": {}}

    print("Exactitud contra el set etiquetado a mano")
    print("  (ajuste = usado para corregir el prompt; prueba = nunca visto al ajustar)\n")
    for name, preds in sources.items():
        entry: dict[str, Any] = {"meta": {k: v for k, v in metas.get(name, {}).items()}}
        entry["meta"].pop("confianza", None)
        for set_name, ids in sets.items():
            rep = score_against_gold(name, preds, _subset(gold, ids))
            entry[set_name] = _gold_section(rep)
            _print_gold(name, set_name, rep)
            if args.verbose:
                for miss in rep.misses:
                    print(
                        f"      x {miss.meeting_id} {miss.field}: {miss.predicted} "
                        f"(esperado {'/'.join(map(str, miss.expected))})"
                    )
        report["fuentes"][name] = entry

    print("\nExactitud por campo (ajuste + prueba)")
    header = "  " + " " * 22 + "".join(f"{n[:14]:>15}" for n in sources)
    print(header)
    full = {name: score_against_gold(name, preds, gold) for name, preds in sources.items()}
    for i, field in enumerate(EVALUATED_FIELDS):
        cells = "".join(f"{full[n].fields[i].accuracy:>15.0%}" for n in sources)
        print(f"  {field:22}{cells}")

    print("\nCosto y latencia por reunión")
    for name, meta in metas.items():
        cost = meta["costo_medio_usd"]
        lat = meta["latencia_mediana_ms"]
        print(
            f"  {name:32} {','.join(meta['modelos']):20} prompt {','.join(meta['prompts']):4} "
            f"US$ {cost:.5f}  mediana {lat / 1000:.1f} s"
            if cost and lat
            else f"  {name}: sin datos"
        )

    if "produccion" in sources:
        print("\nCalibración de la confianza (producción, set etiquetado completo)")
        by_level: dict[str, list[bool]] = defaultdict(list)
        conf = metas["produccion"]["confianza"]
        for meeting_id in gold:
            if meeting_id not in conf:
                continue
            wrong = any(m.meeting_id == meeting_id for m in full["produccion"].misses)
            by_level[conf[meeting_id]].append(not wrong)
        report["calibracion_confianza"] = {}
        for level in ("alta", "media", "baja"):
            results = by_level.get(level, [])
            ok = sum(results)
            report["calibracion_confianza"][level] = {"reuniones": len(results), "sin_error": ok}
            if results:
                print(f"  {level:6} {ok}/{len(results)} reuniones sin ningún campo errado")
            else:
                print(f"  {level:6} sin reuniones")

        pair = compare_sources(
            "produccion", sources["produccion"], "reglas", rules, skip=rules_skip
        )
        print(
            f"\nAcuerdo producción vs reglas en las {len(rules)} reuniones: {pair.agreement:.1%}"
            " (excluye campos en que ninguna regla calzó)"
        )
        for d in pair.disagreements:
            print(f"  ≠ {d.meeting_id} {d.field}: LLM={d.a} reglas={d.b}")
        report["produccion_vs_reglas"] = {
            "acuerdo": round(pair.agreement, 4),
            "iguales": sum(f.hits for f in pair.fields),
            "n": sum(f.n for f in pair.fields),
            "por_campo": {f.field: {"iguales": f.hits, "n": f.n} for f in pair.fields},
            "desacuerdos": [asdict(d) for d in pair.disagreements],
        }

    report["pares"] = {}
    for spec in args.pair:
        a, b = (s.strip() for s in spec.split(","))
        if a not in sources or b not in sources:
            print(f"\nFuente desconocida en --pair {spec}. Disponibles: {', '.join(sources)}")
            return 1
        pair = compare_sources(a, sources[a], b, sources[b])
        print(f"\nAcuerdo {a} vs {b}: {pair.agreement:.1%}")
        for f in pair.fields:
            if f.hits != f.n:
                print(f"  {f.field:22} {f.hits}/{f.n}")
        report["pares"][f"{a}|{b}"] = {
            "acuerdo": round(pair.agreement, 4),
            "iguales": sum(f.hits for f in pair.fields),
            "n": sum(f.n for f in pair.fields),
            "desacuerdos": [asdict(d) for d in pair.disagreements],
        }

    if args.json:
        REPORT_PATH.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        print(f"\nReporte en {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

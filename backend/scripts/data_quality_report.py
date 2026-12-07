"""Imprime el reporte de calidad de datos del CSV.

Uso (desde backend/):
    python -m scripts.data_quality_report
    python -m scripts.data_quality_report --json data/data_quality.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from app.core.config import get_settings
from app.data import DataLoadError, load_clean_dataset


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=settings.data_csv_path)
    parser.add_argument(
        "--reference-date", type=date.fromisoformat, default=settings.reference_date
    )
    parser.add_argument("--json", type=Path, help="Guarda el reporte completo en este archivo.")
    args = parser.parse_args()

    try:
        dataset = load_clean_dataset(args.csv, args.reference_date)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    report = dataset.report
    print(f"Filas en el CSV:            {report.total_filas}")
    print(f"Filas eliminadas:           {len(report.filas_eliminadas)}")
    print(f"Reuniones:                  {report.reuniones}")
    print(f"Analizables (van al LLM):   {report.reuniones_analizables}")
    print(f"Con cierre conocido:        {report.reuniones_con_cierre_conocido}")
    print()
    for summary in report.issues:
        print(
            f"[{summary.severity.value:7}] {summary.code.value:28} x{summary.count:<3} {summary.title}"
        )
        by_id = dataset.by_id()
        for meeting_id in summary.meeting_ids:
            for issue in by_id[meeting_id].issues:
                if issue.code == summary.code:
                    print(f"           {meeting_id}  {issue.detail}")

    if args.json:
        payload = {
            "report": report.model_dump(mode="json"),
            "meetings": [
                m.model_dump(mode="json", exclude={"transcripcion"}) for m in dataset.meetings
            ],
        }
        args.json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nReporte guardado en {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

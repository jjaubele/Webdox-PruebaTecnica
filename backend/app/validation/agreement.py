"""Comparación de clasificaciones: contra el set etiquetado y entre anotadores."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from app.analytics.stats import wilson_interval
from app.validation.gold import EVALUATED_FIELDS, GoldLabels

Predictions = Mapping[str, Mapping[str, Any]]


@dataclass
class Miss:
    meeting_id: str
    field: str
    predicted: Any
    expected: list[Any]


@dataclass
class FieldScore:
    field: str
    hits: int
    n: int

    @property
    def accuracy(self) -> float:
        return self.hits / self.n if self.n else 0.0

    @property
    def ci95(self) -> tuple[float, float]:
        return wilson_interval(self.hits, self.n)


@dataclass
class GoldReport:
    source: str
    fields: list[FieldScore]
    misses: list[Miss] = field(default_factory=list)
    evaluated: list[str] = field(default_factory=list)
    missing_meetings: list[str] = field(default_factory=list)

    @property
    def hits(self) -> int:
        return sum(f.hits for f in self.fields)

    @property
    def n(self) -> int:
        return sum(f.n for f in self.fields)

    @property
    def accuracy(self) -> float:
        return self.hits / self.n if self.n else 0.0

    @property
    def exact_meetings(self) -> int:
        """Reuniones sin ningún campo errado."""
        wrong = {m.meeting_id for m in self.misses}
        return len(set(self.evaluated) - wrong)


def score_against_gold(
    source: str,
    predictions: Predictions,
    gold: GoldLabels,
    fields: list[str] = EVALUATED_FIELDS,
) -> GoldReport:
    scores = {f: FieldScore(f, 0, 0) for f in fields}
    report = GoldReport(source=source, fields=list(scores.values()))
    for meeting_id, expected in sorted(gold.items()):
        predicted = predictions.get(meeting_id)
        if predicted is None:
            report.missing_meetings.append(meeting_id)
            continue
        report.evaluated.append(meeting_id)
        for f in fields:
            score = scores[f]
            score.n += 1
            if predicted.get(f) in expected[f]:
                score.hits += 1
            else:
                report.misses.append(
                    Miss(meeting_id, f, predicted.get(f), sorted(expected[f], key=str))
                )
    return report


@dataclass
class Disagreement:
    meeting_id: str
    field: str
    a: Any
    b: Any


@dataclass
class PairReport:
    a: str
    b: str
    fields: list[FieldScore]
    disagreements: list[Disagreement]

    @property
    def agreement(self) -> float:
        n = sum(f.n for f in self.fields)
        return sum(f.hits for f in self.fields) / n if n else 0.0


def compare_sources(
    a_name: str,
    a: Predictions,
    b_name: str,
    b: Predictions,
    fields: list[str] = EVALUATED_FIELDS,
    skip: Mapping[str, set[str]] | None = None,
) -> PairReport:
    """Acuerdo campo a campo entre dos fuentes sobre las reuniones que ambas tienen.

    `skip[meeting_id]` lista campos a excluir (por ejemplo, donde las reglas no
    tienen una frase que calce).
    """
    scores = {f: FieldScore(f, 0, 0) for f in fields}
    disagreements = []
    for meeting_id in sorted(set(a) & set(b)):
        excluded = (skip or {}).get(meeting_id, set())
        for f in fields:
            if f in excluded:
                continue
            scores[f].n += 1
            if a[meeting_id].get(f) == b[meeting_id].get(f):
                scores[f].hits += 1
            else:
                disagreements.append(
                    Disagreement(meeting_id, f, a[meeting_id].get(f), b[meeting_id].get(f))
                )
    return PairReport(a_name, b_name, list(scores.values()), disagreements)

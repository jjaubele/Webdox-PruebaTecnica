"""Set de reuniones etiquetadas a mano (`data/gold_labels.json`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.llm.schema import GUIDE_BY_FIELD, Classification

# Campos que se evalúan: todas las categorías y marcas de `Classification`,
# no el texto libre (evidencias, resumen) ni la autoevaluación (confianza).
EVALUATED_FIELDS = [
    "industria",
    "dolor_principal",
    "urgencia",
    "detonante",
    "acceso_decisor",
    "rol_interlocutor",
    "objecion_principal",
    "senal_de_compra",
    "siguiente_paso",
    "idioma",
    "intento_manipulacion",
]

Label = str | bool
GoldLabels = dict[str, dict[str, set[Label]]]


class GoldError(ValueError):
    pass


def _allowed_values(field: str) -> set[Label] | None:
    if field in GUIDE_BY_FIELD:
        return set(GUIDE_BY_FIELD[field].values)
    annotation = Classification.model_fields[field].annotation
    if annotation is bool:
        return {True, False}
    enum = annotation
    return {v.value for v in enum}  # type: ignore[union-attr]


def parse_gold(data: dict[str, Any]) -> GoldLabels:
    """Valida el archivo y normaliza cada etiqueta a un conjunto de valores aceptados."""
    gold: GoldLabels = {}
    for meeting_id, raw in data.get("reuniones", {}).items():
        if not isinstance(raw, dict):
            raise GoldError(f"{meeting_id}: se esperaba un objeto")
        labels: dict[str, set[Label]] = {}
        for field in EVALUATED_FIELDS:
            if field not in raw:
                raise GoldError(f"{meeting_id}: falta el campo {field}")
            values = raw[field] if isinstance(raw[field], list) else [raw[field]]
            allowed = _allowed_values(field)
            bad = [v for v in values if allowed is not None and v not in allowed]
            if bad or not values:
                raise GoldError(f"{meeting_id}.{field}: valor inválido {bad or values}")
            labels[field] = set(values)
        gold[meeting_id] = labels
    return gold


def parse_sets(data: dict[str, Any], gold: GoldLabels) -> dict[str, list[str]]:
    """Subconjuntos del set etiquetado (por ejemplo, 'ajuste' y 'prueba')."""
    sets = {
        name: list(ids)
        for name, ids in data.get("conjuntos", {}).items()
        if not name.startswith("_")
    }
    for name, ids in sets.items():
        unknown = [i for i in ids if i not in gold]
        if unknown:
            raise GoldError(f"conjunto {name}: IDs sin etiquetas {unknown}")
    return sets


def load_gold(path: Path) -> tuple[GoldLabels, dict[str, list[str]]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    gold = parse_gold(data)
    return gold, parse_sets(data, gold)

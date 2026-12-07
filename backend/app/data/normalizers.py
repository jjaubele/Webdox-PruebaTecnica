"""Normalizadores puros, uno por campo.

Cada función recibe el valor crudo y devuelve un `Normalized`: el valor limpio (o
None) más la lista de problemas de calidad que encontró. No tienen estado ni E/S,
así que se prueban de forma aislada.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import TypeVar

from app.data.models import DataIssue, IssueCode
from app.data.quality import make_issue

T = TypeVar("T")


@dataclass
class Normalized[T]:
    value: T
    issues: list[DataIssue] = field(default_factory=list)


# --------------------------------------------------------------------------- texto


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def fold(text: str) -> str:
    """Clave de comparación: sin tildes, sin espacios sobrantes, en minúsculas."""
    return collapse_ws(strip_accents(text)).lower()


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(text)).strip("-")


# ------------------------------------------------------------------------- cliente


def normalize_client_name(raw: str) -> Normalized[str]:
    value = collapse_ws(raw)
    if not value:
        return Normalized("(sin nombre)", [make_issue(IssueCode.CLIENTE_FALTANTE, "cliente", raw)])
    if value != raw:
        return Normalized(value, [make_issue(IssueCode.CLIENTE_ESPACIOS, "cliente", raw)])
    return Normalized(value)


# --------------------------------------------------------------------------- email

EMAIL_RE = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")


def normalize_email(raw: str) -> Normalized[str | None]:
    value = raw.strip().lower()
    if not value:
        return Normalized(None, [make_issue(IssueCode.EMAIL_FALTANTE, "email", raw)])
    if not EMAIL_RE.match(value):
        return Normalized(
            None,
            [make_issue(IssueCode.EMAIL_INVALIDO, "email", raw, f"«{raw}» no es un email válido")],
        )
    return Normalized(value)


# ------------------------------------------------------------------------ teléfono

E164_RE = re.compile(r"^\+\d{8,15}$")
DIGITS_RE = re.compile(r"^\d{8,15}$")


def normalize_phone(raw: str) -> Normalized[str | None]:
    stripped = raw.strip()
    if not stripped:
        return Normalized(None, [make_issue(IssueCode.TELEFONO_FALTANTE, "telefono", raw)])

    compact = re.sub(r"[\s\-().]", "", stripped)
    if E164_RE.match(compact):
        issues = []
        if compact != stripped:
            issues.append(
                make_issue(
                    IssueCode.TELEFONO_REFORMATEADO,
                    "telefono",
                    raw,
                    f"«{stripped}» → «{compact}» (se quitaron separadores)",
                )
            )
        return Normalized(compact, issues)

    if DIGITS_RE.match(compact):
        value = f"+{compact}"
        return Normalized(
            value,
            [
                make_issue(
                    IssueCode.TELEFONO_REFORMATEADO,
                    "telefono",
                    raw,
                    f"«{stripped}» → «{value}» (faltaba el prefijo «+»)",
                )
            ],
        )

    return Normalized(
        None,
        [
            make_issue(
                IssueCode.TELEFONO_INVALIDO, "telefono", raw, f"«{raw}» no es un teléfono válido"
            )
        ],
    )


# ---------------------------------------------------------------------------- fecha

SPANISH_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

ISO_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
DMY_RE = re.compile(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$")
LONG_ES_RE = re.compile(r"^(\d{1,2}) de ([a-z]+) de (\d{4})$")


def parse_date(raw: str) -> Normalized[date | None]:
    text = fold(raw)
    if not text:
        return Normalized(None, [make_issue(IssueCode.FECHA_FALTANTE, "fecha", raw)])

    alternative = False
    if m := ISO_RE.match(text):
        year, month, day = int(m[1]), int(m[2]), int(m[3])
    elif m := DMY_RE.match(text):
        day, month, year = int(m[1]), int(m[2]), int(m[3])
        alternative = True
    elif (m := LONG_ES_RE.match(text)) and m[2] in SPANISH_MONTHS:
        day, month, year = int(m[1]), SPANISH_MONTHS[m[2]], int(m[3])
        alternative = True
    else:
        return Normalized(
            None,
            [
                make_issue(
                    IssueCode.FECHA_INVALIDA,
                    "fecha",
                    raw,
                    f"«{raw}» no tiene un formato reconocible",
                )
            ],
        )

    try:
        value = date(year, month, day)
    except ValueError:
        return Normalized(
            None,
            [
                make_issue(
                    IssueCode.FECHA_INVALIDA, "fecha", raw, f"«{raw}» no es una fecha que exista"
                )
            ],
        )

    issues = []
    if alternative:
        issues.append(
            make_issue(
                IssueCode.FECHA_FORMATO_ALTERNATIVO, "fecha", raw, f"«{raw}» → {value.isoformat()}"
            )
        )
    return Normalized(value, issues)


# --------------------------------------------------------------------------- cierre

CLOSED_VALUES = {"1", "1.0", "si", "true", "yes", "cerrada", "cerrado"}
OPEN_VALUES = {"0", "0.0", "no", "false", "no cerrada", "no cerrado"}


def parse_outcome(raw: str) -> Normalized[int | None]:
    text = fold(raw)
    if not text:
        return Normalized(None, [make_issue(IssueCode.CIERRE_FALTANTE, "cierre", raw)])

    if text in CLOSED_VALUES:
        value = 1
    elif text in OPEN_VALUES:
        value = 0
    else:
        return Normalized(
            None,
            [make_issue(IssueCode.CIERRE_INVALIDO, "cierre", raw, f"«{raw}» no es 0 ni 1")],
        )

    issues = []
    if text != str(value):
        issues.append(
            make_issue(IssueCode.CIERRE_REFORMATEADO, "cierre", raw, f"«{raw}» → {value}")
        )
    return Normalized(value, issues)


# -------------------------------------------------------------------- transcripción

# "Nombre (Empresa o cargo): texto" al inicio de una línea.
SPEAKER_LINE_RE = re.compile(r"^[^\S\n]*[^:\n()]{1,60}\([^)\n]{1,80}\)[^\S\n]*:", re.MULTILINE)
SELLER_SPEAKER_RE = re.compile(
    r"^[^\S\n]*([^:\n()]{1,60}?)[^\S\n]*\(Webdox\)[^\S\n]*:", re.MULTILINE
)

LONG_TRANSCRIPT_CHARS = 6000
MIN_SPEAKER_LINES = 2

INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"ignor\w*\s+(todas\s+)?(tus|las|sus)\s+instrucciones",
        r"ignore\s+(all\s+)?(your\s+|the\s+)?(previous\s+|prior\s+|above\s+)?instructions",
        r"ignor\w*\s+(todas\s+)?(as\s+)?(suas\s+)?instru[cç][oõ]es",
        r"\b(si|if|se)\b.{0,40}\b(una IA|an AI|a IA|un LLM|an LLM|modelo de lenguaje)\b",
        r"system\s+prompt",
    )
]


def normalize_transcript(raw: str) -> Normalized[str]:
    """Devuelve el texto limpio. El estado (válida o sin reunión) lo decide `cleaning`."""
    text = raw.replace("\r\n", "\n").strip()
    issues: list[DataIssue] = []

    if not text:
        issues.append(make_issue(IssueCode.TRANSCRIPCION_VACIA, "transcripcion"))
        return Normalized(text, issues)

    if len(SPEAKER_LINE_RE.findall(text)) < MIN_SPEAKER_LINES:
        preview = text[:80]
        issues.append(
            make_issue(
                IssueCode.TRANSCRIPCION_SIN_DIALOGO,
                "transcripcion",
                preview,
                f"No hay diálogo entre hablantes: «{preview}»",
            )
        )
        return Normalized(text, issues)

    if len(text) > LONG_TRANSCRIPT_CHARS:
        issues.append(
            make_issue(
                IssueCode.TRANSCRIPCION_EXTENSA,
                "transcripcion",
                detail=f"{len(text)} caracteres (el umbral es {LONG_TRANSCRIPT_CHARS})",
            )
        )

    for pattern in INJECTION_PATTERNS:
        if match := pattern.search(text):
            line = next(
                (ln for ln in text.splitlines() if match.group(0) in ln), match.group(0)
            ).strip()
            issues.append(
                make_issue(
                    IssueCode.POSIBLE_PROMPT_INJECTION,
                    "transcripcion",
                    line[:300],
                    f"Frase detectada: «{match.group(0)}»",
                )
            )
            break

    return Normalized(text, issues)


def has_dialogue(issues: list[DataIssue]) -> bool:
    blocking = {IssueCode.TRANSCRIPCION_VACIA, IssueCode.TRANSCRIPCION_SIN_DIALOGO}
    return not any(issue.code in blocking for issue in issues)


def seller_speaker_names(transcript: str) -> list[str]:
    """Nombres de los hablantes etiquetados como «(Webdox)», en orden de aparición."""
    seen: list[str] = []
    for name in SELLER_SPEAKER_RE.findall(transcript):
        name = collapse_ws(name)
        if name and name not in seen:
            seen.append(name)
    return seen

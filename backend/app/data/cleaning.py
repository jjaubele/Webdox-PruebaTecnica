"""Pipeline de limpieza del dataset completo.

Pasos:
1. Normalizar cada campo, fila por fila (`normalizers`).
2. Eliminar duplicados exactos.
3. Unificar los nombres de vendedores e inferir los que faltan.
4. Marcar las fechas sospechosas (futuras o aisladas del resto de la serie).
5. Agrupar las reuniones de un mismo cliente.
6. Armar el reporte de calidad.

Ninguna fila rompe el pipeline: todo lo anómalo queda registrado como `DataIssue`.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app.data.loader import RawRow, read_raw_rows
from app.data.models import (
    DataIssue,
    DataQualityReport,
    DroppedRow,
    IssueCode,
    IssueSummary,
    Meeting,
    MeetingStatus,
)
from app.data.normalizers import (
    collapse_ws,
    fold,
    has_dialogue,
    normalize_client_name,
    normalize_email,
    normalize_phone,
    normalize_transcript,
    parse_date,
    parse_outcome,
    seller_speaker_names,
    slugify,
)
from app.data.quality import CATALOG, make_issue

# Una fecha a más de esta distancia de la reunión más cercana se considera aislada.
OUTLIER_GAP_DAYS = 90


@dataclass
class CleanDataset:
    meetings: list[Meeting]
    report: DataQualityReport

    def by_id(self) -> dict[str, Meeting]:
        return {m.id: m for m in self.meetings}


@dataclass
class _Draft:
    """Fila en proceso: valores normalizados por campo más los problemas acumulados."""

    fila: int
    cliente: str
    email: str | None
    telefono: str | None
    vendedor_raw: str
    fecha: date | None
    fecha_raw: str
    cierre: int | None
    cierre_raw: str
    transcripcion: str
    issues: list[DataIssue] = field(default_factory=list)
    vendedor: str | None = None

    @property
    def id(self) -> str:
        return f"R{self.fila:03d}"

    @property
    def cliente_id(self) -> str:
        return slugify(self.cliente) or self.id.lower()

    def dedupe_key(self) -> tuple:
        return (
            self.cliente_id,
            self.fecha or fold(self.fecha_raw),
            self.email,
            self.telefono,
            fold(self.vendedor_raw),
            self.cierre if self.cierre is not None else fold(self.cierre_raw),
            self.transcripcion,
        )


# ------------------------------------------------------------------ 1. normalizar


def _normalize_row(row: RawRow) -> _Draft:
    v = row.values
    cliente = normalize_client_name(v["cliente"])
    email = normalize_email(v["email"])
    telefono = normalize_phone(v["telefono"])
    fecha = parse_date(v["fecha"])
    cierre = parse_outcome(v["cierre"])
    transcripcion = normalize_transcript(v["transcripcion"])
    return _Draft(
        fila=row.fila,
        cliente=cliente.value,
        email=email.value,
        telefono=telefono.value,
        vendedor_raw=v["vendedor"],
        fecha=fecha.value,
        fecha_raw=v["fecha"],
        cierre=cierre.value,
        cierre_raw=v["cierre"],
        transcripcion=transcripcion.value,
        issues=[
            *cliente.issues,
            *email.issues,
            *telefono.issues,
            *fecha.issues,
            *cierre.issues,
            *transcripcion.issues,
        ],
    )


# ------------------------------------------------------------------ 2. duplicados


def _drop_duplicates(drafts: list[_Draft]) -> tuple[list[_Draft], list[DroppedRow]]:
    kept: dict[tuple, _Draft] = {}
    dropped: list[DroppedRow] = []
    for draft in drafts:
        key = draft.dedupe_key()
        if original := kept.get(key):
            detail = f"La fila {draft.fila} es idéntica a la fila {original.fila} y se eliminó."
            dropped.append(
                DroppedRow(
                    fila=draft.fila,
                    motivo=IssueCode.DUPLICADO_ELIMINADO,
                    duplicado_de=original.id,
                    detail=detail,
                )
            )
            original.issues.append(
                make_issue(IssueCode.DUPLICADO_ELIMINADO, "fila", str(draft.fila), detail)
            )
        else:
            kept[key] = draft
    return list(kept.values()), dropped


# -------------------------------------------------------------------- 3. vendedores


def _is_initial_form(key: str) -> bool:
    """«c. mendoza» o «c mendoza»: inicial del nombre + apellido."""
    tokens = key.split()
    return len(tokens) >= 2 and len(tokens[0].rstrip(".")) == 1


def _pick_display(variants: Counter[str]) -> str:
    """Variante más frecuente; en empate, la que tiene tildes y luego mayúsculas."""

    def score(name: str) -> tuple[int, int, int]:
        accents = sum(1 for ch in name if ord(ch) > 127)
        capitalized = sum(1 for word in name.split() if word[:1].isupper())
        return (variants[name], accents, capitalized)

    best = max(variants, key=score)
    return best if any(ch.isupper() for ch in best) else best.title()


class SellerDirectory:
    """Mapea cualquier variante del nombre de un vendedor a su nombre canónico."""

    def __init__(self, raw_names: list[str]) -> None:
        variants_by_key: dict[str, Counter[str]] = defaultdict(Counter)
        for raw in raw_names:
            if name := collapse_ws(raw):
                variants_by_key[fold(name)][name] += 1

        self._canonical: dict[str, str] = {
            key: _pick_display(variants)
            for key, variants in variants_by_key.items()
            if not _is_initial_form(key)
        }

        for key, variants in variants_by_key.items():
            if not _is_initial_form(key):
                continue
            initial, *surname = key.split()
            initial = initial.rstrip(".")
            matches = [
                full
                for full in self._canonical
                if full.split()[0].startswith(initial) and full.split()[1:] == surname
            ]
            if len(matches) == 1:
                self._canonical[key] = self._canonical[matches[0]]
            else:  # no se puede resolver sin adivinar: queda como vendedor propio
                self._canonical[key] = _pick_display(variants)

    @property
    def names(self) -> list[str]:
        return sorted(set(self._canonical.values()))

    def resolve(self, raw: str) -> str | None:
        name = collapse_ws(raw)
        return self._canonical.get(fold(name)) if name else None

    def infer_from_transcript(self, transcript: str) -> str | None:
        for speaker in seller_speaker_names(transcript):
            first = fold(speaker).split()[0]
            matches = [n for n in self.names if fold(n).split()[0] == first]
            if len(matches) == 1:
                return matches[0]
        return None


def _assign_sellers(drafts: list[_Draft]) -> SellerDirectory:
    directory = SellerDirectory([d.vendedor_raw for d in drafts])
    for draft in drafts:
        canonical = directory.resolve(draft.vendedor_raw)
        if canonical:
            draft.vendedor = canonical
            if draft.vendedor_raw != canonical:
                draft.issues.append(
                    make_issue(
                        IssueCode.VENDEDOR_VARIANTE,
                        "vendedor",
                        draft.vendedor_raw,
                        f"«{draft.vendedor_raw}» → «{canonical}»",
                    )
                )
            continue

        inferred = directory.infer_from_transcript(draft.transcripcion)
        if inferred:
            draft.vendedor = inferred
            draft.issues.append(
                make_issue(
                    IssueCode.VENDEDOR_INFERIDO,
                    "vendedor",
                    draft.vendedor_raw,
                    f"Vendedor vacío; en la transcripción habla «{inferred.split()[0]} (Webdox)» "
                    f"→ «{inferred}»",
                )
            )
        else:
            draft.issues.append(
                make_issue(IssueCode.VENDEDOR_FALTANTE, "vendedor", draft.vendedor_raw)
            )
    return directory


# -------------------------------------------------------------------------- 4. fechas


def _flag_suspicious_dates(drafts: list[_Draft], reference_date: date) -> None:
    dated = [d for d in drafts if d.fecha is not None]
    for draft in dated:
        assert draft.fecha is not None
        others = [o.fecha for o in dated if o is not draft and o.fecha is not None]
        reason = None
        if draft.fecha > reference_date:
            reason = f"es posterior a la fecha de referencia ({reference_date.isoformat()})"
        elif others:
            gap = min(abs((draft.fecha - o).days) for o in others)
            if gap > OUTLIER_GAP_DAYS:
                reason = f"está a {gap} días de la reunión más cercana"
        if reason:
            draft.issues.append(
                make_issue(
                    IssueCode.FECHA_SOSPECHOSA,
                    "fecha",
                    draft.fecha_raw,
                    f"{draft.fecha.isoformat()} {reason}; se deja sin fecha",
                )
            )
            draft.fecha = None


# ------------------------------------------------------------------ 5. por cliente


def _client_sequence(drafts: list[_Draft]) -> dict[str, tuple[int, int]]:
    """id de la reunión -> (n.º de reunión del cliente, total de reuniones del cliente)."""
    groups: dict[str, list[_Draft]] = defaultdict(list)
    for draft in drafts:
        groups[draft.cliente_id].append(draft)

    sequence: dict[str, tuple[int, int]] = {}
    for group in groups.values():
        group.sort(key=lambda d: (d.fecha or date.max, d.fila))
        for n, draft in enumerate(group, start=1):
            sequence[draft.id] = (n, len(group))
            if len(group) > 1:
                draft.issues.append(
                    make_issue(
                        IssueCode.CLIENTE_MULTIPLES_REUNIONES,
                        "cliente",
                        draft.cliente,
                        f"Reunión {n} de {len(group)} con {draft.cliente}",
                    )
                )
    return sequence


# --------------------------------------------------------------------- 6. reporte


def _build_report(
    total_rows: int, meetings: list[Meeting], dropped: list[DroppedRow]
) -> DataQualityReport:
    ids_by_code: dict[IssueCode, list[str]] = defaultdict(list)
    for meeting in meetings:
        for issue in meeting.issues:
            if meeting.id not in ids_by_code[issue.code]:
                ids_by_code[issue.code].append(meeting.id)

    summaries = [
        IssueSummary(
            code=code,
            severity=spec.severity,
            title=spec.title,
            decision=spec.decision,
            count=len(ids_by_code[code]),
            meeting_ids=ids_by_code[code],
        )
        for code, spec in CATALOG.items()
        if ids_by_code.get(code)
    ]
    return DataQualityReport(
        total_filas=total_rows,
        reuniones=len(meetings),
        reuniones_analizables=sum(m.analizable for m in meetings),
        reuniones_con_cierre_conocido=sum(m.cierre_conocido for m in meetings),
        filas_eliminadas=dropped,
        issues=summaries,
    )


# ---------------------------------------------------------------------- pipeline


def clean_rows(rows: list[RawRow], reference_date: date | None = None) -> CleanDataset:
    reference_date = reference_date or date.today()

    drafts = [_normalize_row(row) for row in rows]
    drafts, dropped = _drop_duplicates(drafts)
    _assign_sellers(drafts)
    _flag_suspicious_dates(drafts, reference_date)
    sequence = _client_sequence(drafts)

    meetings = [
        Meeting(
            id=d.id,
            fila=d.fila,
            cliente=d.cliente,
            cliente_id=d.cliente_id,
            n_reunion_cliente=sequence[d.id][0],
            total_reuniones_cliente=sequence[d.id][1],
            email=d.email,
            telefono=d.telefono,
            vendedor=d.vendedor,
            vendedor_raw=d.vendedor_raw,
            fecha=d.fecha,
            fecha_raw=d.fecha_raw,
            cierre=d.cierre,
            cierre_raw=d.cierre_raw,
            transcripcion=d.transcripcion,
            estado=MeetingStatus.VALIDA if has_dialogue(d.issues) else MeetingStatus.SIN_REUNION,
            issues=d.issues,
        )
        for d in drafts
    ]
    meetings.sort(key=lambda m: (m.fecha is None, m.fecha or date.min, m.fila))
    return CleanDataset(meetings=meetings, report=_build_report(len(rows), meetings, dropped))


def load_clean_dataset(path: Path, reference_date: date | None = None) -> CleanDataset:
    return clean_rows(read_raw_rows(path), reference_date)

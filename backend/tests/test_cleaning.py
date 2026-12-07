from datetime import date

import pytest

from app.core.config import BACKEND_DIR
from app.data.cleaning import SellerDirectory, clean_rows, load_clean_dataset
from app.data.loader import RawRow
from app.data.models import IssueCode, MeetingStatus

REFERENCE = date(2026, 12, 6)


def row(fila: int, **values: str) -> RawRow:
    base = {
        "cliente": "Acme SpA",
        "email": "contacto@acme.cl",
        "telefono": "+56911111111",
        "vendedor": "Ana Gómez",
        "fecha": "2026-07-01",
        "cierre": "1",
        "transcripcion": "Ana (Webdox): Hola\nPepe (Fiscal): Hola",
    }
    base.update(values)
    return RawRow(fila=fila, values=base)


def issue_codes(meeting) -> set[IssueCode]:
    return {issue.code for issue in meeting.issues}


# --------------------------------------------------------------- casos sintéticos


class TestSellerDirectory:
    def test_variants_initials_and_accents_are_unified(self):
        directory = SellerDirectory(
            [
                "Ana Gómez",
                "Ana Gómez",
                "Ana Gomez",
                "carlos mendoza ",
                "Carlos Mendoza",
                "C. Mendoza",
            ]
        )
        assert directory.names == ["Ana Gómez", "Carlos Mendoza"]
        assert directory.resolve("ANA GOMEZ") == "Ana Gómez"
        assert directory.resolve("C. Mendoza") == "Carlos Mendoza"

    def test_ambiguous_initial_is_not_guessed(self):
        directory = SellerDirectory(["Carlos Mendoza", "Camila Mendoza", "C. Mendoza"])
        assert directory.resolve("C. Mendoza") == "C. Mendoza"

    def test_lowercase_only_name_is_title_cased(self):
        assert SellerDirectory(["luis rojas"]).names == ["Luis Rojas"]

    def test_infer_from_transcript_requires_unique_first_name(self):
        directory = SellerDirectory(["Ana Gómez", "Luis Rojas"])
        assert (
            directory.infer_from_transcript("Luis (Webdox): Hola\nX (Fiscal): Hola") == "Luis Rojas"
        )
        assert directory.infer_from_transcript("Pedro (Webdox): Hola\nX (Fiscal): Hola") is None


def test_exact_duplicates_are_dropped_and_logged():
    dataset = clean_rows([row(1), row(2, cliente="Otro"), row(3)], REFERENCE)
    assert [m.fila for m in dataset.meetings] == [1, 2]
    assert dataset.report.filas_eliminadas[0].fila == 3
    assert dataset.report.filas_eliminadas[0].duplicado_de == "R001"


def test_same_client_different_meeting_is_kept_and_numbered():
    dataset = clean_rows(
        [row(1, cierre="1", fecha="2026-08-01"), row(2, cierre="0", fecha="2026-07-01")], REFERENCE
    )
    by_id = dataset.by_id()
    assert by_id["R002"].n_reunion_cliente == 1
    assert by_id["R001"].n_reunion_cliente == 2
    assert by_id["R001"].total_reuniones_cliente == 2


def test_future_date_is_cleared():
    dataset = clean_rows([row(1, fecha="2027-02-15")], REFERENCE)
    meeting = dataset.meetings[0]
    assert meeting.fecha is None
    assert meeting.fecha_raw == "2027-02-15"
    assert IssueCode.FECHA_SOSPECHOSA in issue_codes(meeting)


def test_isolated_date_is_cleared_even_if_not_future():
    rows = [row(i, cliente=f"C{i}", fecha=f"2026-07-{i:02d}") for i in range(1, 6)]
    rows.append(row(9, cliente="Lejano", fecha="2027-02-15"))
    dataset = clean_rows(rows, reference_date=date(2027, 6, 1))
    assert dataset.by_id()["R009"].fecha is None


def test_invalid_rows_never_break_the_pipeline():
    garbage = row(
        1,
        cliente="",
        email="??",
        telefono="abc",
        vendedor="",
        fecha="ayer",
        cierre="x",
        transcripcion="",
    )
    dataset = clean_rows([garbage], REFERENCE)
    meeting = dataset.meetings[0]
    assert meeting.estado is MeetingStatus.SIN_REUNION
    assert meeting.cierre is None
    assert meeting.vendedor is None
    assert IssueCode.VENDEDOR_FALTANTE in issue_codes(meeting)


def test_meetings_are_sorted_by_date_with_undated_last():
    dataset = clean_rows(
        [
            row(1, cliente="A", fecha="2026-08-01"),
            row(2, cliente="B", fecha="2026-02-30"),
            row(3, cliente="C", fecha="2026-07-01"),
        ],
        REFERENCE,
    )
    assert [m.id for m in dataset.meetings] == ["R003", "R001", "R002"]


# ------------------------------------------------------------- dataset real


@pytest.fixture(scope="module")
def real():
    return load_clean_dataset(BACKEND_DIR / "data" / "clientes.csv", REFERENCE)


def test_real_dataset_counts(real):
    report = real.report
    assert report.total_filas == 63
    assert report.reuniones == 62
    assert report.reuniones_analizables == 60
    assert len(report.filas_eliminadas) == 1


def test_real_dataset_sellers_are_canonical(real):
    sellers = {m.vendedor for m in real.meetings}
    assert sellers == {
        "Ana Gómez",
        "Carlos Mendoza",
        "Luis Rojas",
        "Martín Herrera",
        "Valentina Soto",
    }
    assert real.by_id()["R014"].vendedor == "Valentina Soto"
    assert IssueCode.VENDEDOR_INFERIDO in issue_codes(real.by_id()["R014"])


def test_real_dataset_outcomes(real):
    by_id = real.by_id()
    assert by_id["R001"].cierre == 1  # "1.0"
    assert by_id["R002"].cierre == 1  # "Sí"
    assert by_id["R012"].cierre is None  # "2"
    assert by_id["R018"].cierre is None  # vacío
    assert all(m.cierre in (0, 1, None) for m in real.meetings)


def test_real_dataset_dates(real):
    by_id = real.by_id()
    assert by_id["R003"].fecha == date(2026, 6, 9)
    assert by_id["R011"].fecha == date(2026, 6, 24)
    assert by_id["R013"].fecha is None  # 2026-02-30
    assert by_id["R007"].fecha is None  # 2027-02-15


def test_real_dataset_special_transcripts(real):
    by_id = real.by_id()
    assert by_id["R026"].estado is MeetingStatus.SIN_REUNION  # llamada no contestada
    assert by_id["R029"].estado is MeetingStatus.SIN_REUNION  # vacía
    assert IssueCode.POSIBLE_PROMPT_INJECTION in issue_codes(by_id["R027"])
    assert IssueCode.TRANSCRIPCION_EXTENSA in issue_codes(by_id["R051"])
    # inglés y portugués son reuniones válidas
    assert by_id["R025"].analizable
    assert by_id["R040"].analizable


def test_real_dataset_ciberguarda_has_two_meetings(real):
    ciber = sorted(
        (m for m in real.meetings if m.cliente == "Ciberguarda S.A."),
        key=lambda m: m.n_reunion_cliente,
    )
    assert [(m.n_reunion_cliente, m.cierre) for m in ciber] == [(1, 0), (2, 1)]

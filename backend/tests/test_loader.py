import pytest

from app.data.loader import DataLoadError, parse_csv_text, read_raw_rows

HEADER = (
    "Nombre del cliente,Correo electrónico,Número de teléfono,Vendedor Asignado,"
    "Fecha de la reunión de ventas,Cierre,Transcripción de la reunión de ventas"
)


def test_parses_rows_and_maps_headers():
    text = (
        HEADER
        + '\nAcme SpA,a@acme.cl,+56911111111,Ana Gómez,2026-06-01,1,"Ana (Webdox): Hola\nB (Fiscal): Hola"\n'
    )
    rows = parse_csv_text(text)
    assert len(rows) == 1
    assert rows[0].fila == 1
    assert rows[0].values["cliente"] == "Acme SpA"
    assert rows[0].values["transcripcion"].count("\n") == 1


def test_headers_without_accents_or_in_other_order():
    text = "cierre,cliente,email,telefono,vendedor,fecha,transcripcion\n1,Acme,,,,,\n"
    rows = parse_csv_text(text)
    assert rows[0].values["cierre"] == "1"
    assert rows[0].values["cliente"] == "Acme"


def test_short_rows_are_padded_and_blank_lines_skipped():
    text = HEADER + "\nAcme SpA,a@acme.cl\n,,,,,,\n"
    rows = parse_csv_text(text)
    assert len(rows) == 1
    assert rows[0].values["transcripcion"] == ""


def test_missing_columns_raise():
    with pytest.raises(DataLoadError, match="cierre"):
        parse_csv_text(
            "Nombre del cliente,Correo electrónico,Número de teléfono,Vendedor,Fecha,Transcripción\n"
        )


def test_empty_file_raises():
    with pytest.raises(DataLoadError):
        parse_csv_text("")


def test_bom_and_windows_encoding(tmp_path):
    utf8_bom = tmp_path / "bom.csv"
    utf8_bom.write_bytes(("﻿" + HEADER + "\nKódika,,,,,,\n").encode("utf-8"))
    assert read_raw_rows(utf8_bom)[0].values["cliente"] == "Kódika"

    latin = tmp_path / "latin.csv"
    latin.write_bytes((HEADER + "\nKódika,,,,,,\n").encode("cp1252"))
    assert read_raw_rows(latin)[0].values["cliente"] == "Kódika"


def test_missing_file_raises(tmp_path):
    with pytest.raises(DataLoadError):
        read_raw_rows(tmp_path / "no-existe.csv")

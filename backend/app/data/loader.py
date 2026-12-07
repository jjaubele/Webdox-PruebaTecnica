"""Lectura del CSV original, tolerante a variaciones de encabezados y codificación."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from app.data.normalizers import fold

# Encabezado normalizado (sin tildes, minúsculas) -> nombre interno de la columna.
COLUMN_ALIASES: dict[str, str] = {
    "nombre del cliente": "cliente",
    "nombre": "cliente",
    "cliente": "cliente",
    "correo electronico": "email",
    "email": "email",
    "correo": "email",
    "numero de telefono": "telefono",
    "telefono": "telefono",
    "vendedor asignado": "vendedor",
    "vendedor": "vendedor",
    "ejecutivo comercial": "vendedor",
    "fecha de la reunion de ventas": "fecha",
    "fecha": "fecha",
    "cierre": "cierre",
    "transcripcion de la reunion de ventas": "transcripcion",
    "transcripcion": "transcripcion",
}

REQUIRED_COLUMNS = ("cliente", "email", "telefono", "vendedor", "fecha", "cierre", "transcripcion")


class DataLoadError(Exception):
    """El archivo no existe, no se puede decodificar o le faltan columnas."""


@dataclass(frozen=True)
class RawRow:
    fila: int  # 1 = primera fila de datos
    values: dict[str, str]


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DataLoadError("No se pudo decodificar el CSV (se probó UTF-8 y Windows-1252).")


def parse_csv_text(text: str) -> list[RawRow]:
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration as exc:
        raise DataLoadError("El CSV está vacío.") from exc

    mapping: dict[int, str] = {}
    for index, name in enumerate(header):
        canonical = COLUMN_ALIASES.get(fold(name))
        if canonical and canonical not in mapping.values():
            mapping[index] = canonical

    missing = [col for col in REQUIRED_COLUMNS if col not in mapping.values()]
    if missing:
        raise DataLoadError(f"Faltan columnas obligatorias en el CSV: {', '.join(missing)}.")

    rows: list[RawRow] = []
    for fila, record in enumerate(reader, start=1):
        if not any(cell.strip() for cell in record):
            continue  # línea en blanco
        values = {col: "" for col in REQUIRED_COLUMNS}
        for index, col in mapping.items():
            if index < len(record):
                values[col] = record[index]
        rows.append(RawRow(fila=fila, values=values))
    return rows


def read_raw_rows(path: Path) -> list[RawRow]:
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise DataLoadError(f"No se pudo leer el archivo de datos: {path}") from exc
    return parse_csv_text(_decode(data))

"""Configuración de la aplicación, leída desde variables de entorno o `.env`."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    data_csv_path: Path = BACKEND_DIR / "data" / "clientes.csv"

    # Fecha contra la que se evalúa si una reunión está "en el futuro".
    # Vacío = hoy. Fijarla permite reproducir el reporte de calidad.
    reference_date: date | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()

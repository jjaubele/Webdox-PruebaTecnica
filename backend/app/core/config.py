"""Configuración de la aplicación, leída desde variables de entorno o `.env`."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # env_ignore_empty: `REFERENCE_DATE=` o `ANTHROPIC_API_KEY=` vacíos (como en
    # .env.example) cuentan como no definidos y toman el valor por defecto.
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", extra="ignore", env_ignore_empty=True
    )

    # ------------------------------------------------------------------ datos
    data_csv_path: Path = BACKEND_DIR / "data" / "clientes.csv"
    classifications_path: Path = BACKEND_DIR / "data" / "classifications.json"

    # Fecha contra la que se evalúa si una reunión está "en el futuro".
    # Vacío = hoy. Fijarla permite reproducir el reporte de calidad.
    reference_date: date | None = None

    # -------------------------------------------------------------------- LLM
    # Si está vacía, el SDK busca credenciales por su cuenta
    # (variable ANTHROPIC_API_KEY o un perfil de `ant auth login`).
    anthropic_api_key: SecretStr | None = None
    # Haiku por defecto: la tarea es elegir valores de enums cerrados sobre
    # transcripciones de plantilla, y cuesta ~40x menos que Opus. La elección se
    # valida contra el gold set (ver docs/VALIDATION.md); se cambia con LLM_MODEL.
    llm_model: str = "claude-haiku-5-5"
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    llm_max_tokens: int = 8000
    llm_timeout_seconds: float = 90.0
    # Reintentos automáticos del SDK ante 429, 5xx, timeouts y errores de red
    # (con backoff exponencial y respetando `retry-after`).
    llm_max_retries: int = 4
    # Reintentos adicionales cuando la respuesta no pasa la validación del schema.
    llm_validation_retries: int = 1
    # Reuniones que se clasifican en paralelo en el batch.
    llm_concurrency: int = 4
    # Si el modelo rechaza una reunión por sus filtros de seguridad, la API la
    # reintenta con otro modelo (solo en los modelos que lo admiten; Haiku no).
    llm_refusal_fallbacks: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()

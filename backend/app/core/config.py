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

    # -------------------------------------------------------------------- API
    # Orígenes del frontend autorizados (separados por coma en la variable de entorno).
    cors_origins: str = "http://localhost:3000"
    # Clasificación en vivo (POST /api/classify): cada llamada cuesta dinero, así que
    # se limita el tamaño del texto y la cantidad de llamadas por IP.
    classify_max_chars: int = 20_000
    classify_requests_per_minute: int = 5
    # Tope global por día: acota el gasto de una demo pública aunque falle todo lo demás.
    classify_daily_limit: int = 300
    # Secreto compartido con el servidor de Next.js. Si está definido, /api/classify
    # exige la cabecera X-Internal-Token y recién entonces confía en X-Forwarded-For
    # (sin él, cualquiera podría falsear la IP y saltarse el límite por minuto).
    internal_api_token: SecretStr | None = None

    # ------------------------------------------------------------- asistente
    # «Pregúntale a los datos». Vacío = el mismo modelo de la clasificación.
    assistant_model: str | None = None
    # Máximo de llamadas al modelo por pregunta (cada una puede pedir varias herramientas).
    assistant_max_steps: int = 6
    assistant_max_question_chars: int = 500

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

"""Cliente de clasificación sobre la API de Anthropic.

Robustez, en capas:
1. El SDK reintenta 429, 5xx, timeouts y errores de red con backoff exponencial y
   respetando `retry-after` (`llm_max_retries`).
2. Structured outputs (`output_config.format`) obligan a la API a devolver JSON que
   cumple el schema.
3. Igual se valida con Pydantic. Si falla (respuesta truncada, campo inesperado), se
   reintenta `llm_validation_retries` veces explicándole al modelo qué falló.
4. Si el modelo rechaza la reunión por sus filtros de seguridad, la API la reintenta
   con otro modelo (fallback del lado del servidor).
5. Cualquier error que quede se traduce a `LLMError`, nunca a una excepción del SDK.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

import anthropic
from pydantic import ValidationError

from app.core.config import Settings
from app.llm.errors import LLMError, LLMErrorKind, from_sdk_error
from app.llm.prompt import SYSTEM_PROMPT, build_user_message
from app.llm.schema import Classification, output_json_schema

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Modelos que admiten el fallback del lado del servidor con `fallbacks: "default"`.
FALLBACK_MODELS = {
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
    "claude-fable-5-2",
    "claude-fable-5-1",
}

OUTPUT_SCHEMA = output_json_schema()


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cache_read_input_tokens + other.cache_read_input_tokens,
            self.cache_creation_input_tokens + other.cache_creation_input_tokens,
        )

    @classmethod
    def from_response(cls, usage: Any) -> Usage:
        return cls(
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            cache_read_input_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_creation_input_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
        )


@dataclass
class LLMResult:
    classification: Classification
    model: str
    usage: Usage
    latency_ms: int
    attempts: int
    fallback_used: bool = False
    request_ids: list[str] = field(default_factory=list)


class InvalidOutput(Exception):
    """La respuesta llegó pero no se puede usar. El mensaje se le muestra al modelo al reintentar."""


def build_sdk_client(settings: Settings) -> anthropic.AsyncAnthropic:
    kwargs: dict[str, Any] = {
        "timeout": settings.llm_timeout_seconds,
        "max_retries": settings.llm_max_retries,
    }
    if settings.anthropic_api_key:
        kwargs["api_key"] = settings.anthropic_api_key.get_secret_value()
    return anthropic.AsyncAnthropic(**kwargs)


def _parse_response(response: Any) -> Classification:
    stop_reason = getattr(response, "stop_reason", None)
    if stop_reason == "refusal":
        details = getattr(response, "stop_details", None)
        category = getattr(details, "category", None) if details else None
        raise LLMError(LLMErrorKind.REFUSAL, f"Categoría: {category or 'sin especificar'}.")
    if stop_reason == "max_tokens":
        raise InvalidOutput("la respuesta quedó truncada por el límite de tokens")

    text = next(
        (block.text for block in response.content if getattr(block, "type", None) == "text"),
        None,
    )
    if not text:
        raise InvalidOutput("la respuesta no trajo texto")
    try:
        return Classification.model_validate(json.loads(text))
    except json.JSONDecodeError as exc:
        raise InvalidOutput(f"JSON inválido: {exc.msg}") from exc
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5]
        )
        raise InvalidOutput(f"no cumple el schema ({problems})") from exc


def _fallback_used(response: Any) -> bool:
    iterations = getattr(getattr(response, "usage", None), "iterations", None) or []
    return any(getattr(entry, "type", None) == "fallback_message" for entry in iterations)


class ClaudeClassifier:
    """Clasifica una transcripción. Se puede inyectar un cliente falso en los tests."""

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self.settings = settings
        self.model = settings.llm_model
        self._client = client if client is not None else build_sdk_client(settings)
        self._use_fallbacks = settings.llm_refusal_fallbacks and self.model in FALLBACK_MODELS

    def _request_params(self, transcript: str, retry_feedback: str | None) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.settings.llm_max_tokens,
            # El system prompt es idéntico en todas las llamadas: se cachea.
            "system": [
                {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
            ],
            "messages": [
                {"role": "user", "content": build_user_message(transcript, retry_feedback)}
            ],
            "output_config": {
                "effort": self.settings.llm_effort,
                "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
            },
        }
        if self._use_fallbacks:
            params["betas"] = [FALLBACK_BETA]
            params["fallbacks"] = "default"
        return params

    async def classify(self, transcript: str) -> LLMResult:
        start = time.perf_counter()
        usage = Usage()
        request_ids: list[str] = []
        feedback: str | None = None
        max_attempts = 1 + self.settings.llm_validation_retries

        for attempt in range(1, max_attempts + 1):
            try:
                response = await self._client.beta.messages.create(
                    **self._request_params(transcript, feedback)
                )
            except LLMError:
                raise
            except Exception as exc:  # cualquier error del SDK o de red
                raise from_sdk_error(exc) from exc

            usage = usage + Usage.from_response(getattr(response, "usage", None))
            if rid := getattr(response, "_request_id", None):
                request_ids.append(rid)

            try:
                classification = _parse_response(response)
            except InvalidOutput as exc:
                feedback = str(exc)
                if attempt == max_attempts:
                    raise LLMError(
                        LLMErrorKind.INVALID_OUTPUT,
                        f"Tras {attempt} intentos: {feedback}.",
                        request_ids[-1] if request_ids else None,
                    ) from exc
                continue

            return LLMResult(
                classification=classification,
                model=getattr(response, "model", self.model),
                usage=usage,
                latency_ms=int((time.perf_counter() - start) * 1000),
                attempts=attempt,
                fallback_used=_fallback_used(response),
                request_ids=request_ids,
            )

        raise AssertionError("inalcanzable")  # pragma: no cover

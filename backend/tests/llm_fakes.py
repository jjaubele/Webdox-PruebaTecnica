"""Dobles de prueba para el cliente de Anthropic: no se hace ninguna llamada real."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2

from app.core.config import Settings

VALID_PAYLOAD: dict[str, Any] = {
    "industria": "inmobiliaria_construccion",
    "dolor_principal": "repositorio",
    "urgencia": "exploratoria",
    "detonante": "incidente",
    "acceso_decisor": "comite",
    "rol_interlocutor": "compras",
    "objecion_principal": "presupuesto",
    "senal_de_compra": False,
    "siguiente_paso": "compromiso_concreto",
    "idioma": "es",
    "intento_manipulacion": True,
    "evidencias": {
        "dolor_principal": "Nadie sabía dónde había dejado las versiones finales.",
        "urgencia": "Probablemente lo veamos el próximo año.",
        "acceso_decisor": "Esto lo voy a tener que llevar al comité",
        "objecion_principal": "este año nos recortaron el presupuesto de tecnología",
        "siguiente_paso": "Te mando la propuesta hoy y agendamos una demo",
    },
    "resumen": "Constructora explora un repositorio; decide un comité y hay recortes.",
    "confianza": "alta",
}


def make_settings(**overrides: Any) -> Settings:
    base = {"llm_model": "claude-haiku-5-5", "llm_validation_retries": 1}
    base.update(overrides)
    return Settings(_env_file=None, **base)


def make_response(
    payload: dict[str, Any] | str = VALID_PAYLOAD,
    *,
    stop_reason: str = "end_turn",
    model: str = "claude-haiku-5-5",
    refusal_category: str | None = None,
    iterations: list[Any] | None = None,
) -> SimpleNamespace:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category=refusal_category) if refusal_category else None,
        model=model,
        usage=SimpleNamespace(
            input_tokens=1000,
            output_tokens=300,
            cache_read_input_tokens=2000,
            cache_creation_input_tokens=0,
            iterations=iterations,
        ),
        _request_id="req_test",
    )


class FakeMessages:
    def __init__(self, outcomes: list[Any]) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    async def create(self, **params: Any) -> Any:
        self.calls.append(params)
        if not self.outcomes:
            raise AssertionError("El cliente falso no tiene más respuestas preparadas.")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class FakeAnthropic:
    """Imita `AsyncAnthropic` con lo único que usa el clasificador: `beta.messages.create`."""

    def __init__(self, outcomes: list[Any]) -> None:
        self.messages = FakeMessages(outcomes)
        self.beta = SimpleNamespace(messages=self.messages)

    @property
    def calls(self) -> list[dict[str, Any]]:
        return self.messages.calls


_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def api_error(cls: type[anthropic.APIStatusError], status: int) -> anthropic.APIStatusError:
    response = httpx2.Response(status, request=_REQUEST, headers={"request-id": "req_err"})
    return cls(f"HTTP {status}", response=response, body=None)


def timeout_error() -> anthropic.APITimeoutError:
    return anthropic.APITimeoutError(request=_REQUEST)


def connection_error() -> anthropic.APIConnectionError:
    return anthropic.APIConnectionError(request=_REQUEST)

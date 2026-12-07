import asyncio
from types import SimpleNamespace

import anthropic
import pytest

from app.core.config import Settings
from app.llm.client import FALLBACK_BETA, ClaudeClassifier
from app.llm.errors import LLMError, LLMErrorKind
from tests.llm_fakes import (
    VALID_PAYLOAD,
    FakeAnthropic,
    api_error,
    connection_error,
    make_response,
    make_settings,
    timeout_error,
)

TRANSCRIPT = "Ana (Webdox): Hola\nDaniela (Compras): Hola"


def classify(outcomes, **settings):
    fake = FakeAnthropic(outcomes)
    classifier = ClaudeClassifier(make_settings(**settings), client=fake)
    return fake, asyncio.run(classifier.classify(TRANSCRIPT))


def classify_error(outcomes, **settings) -> tuple[FakeAnthropic, LLMError]:
    fake = FakeAnthropic(outcomes)
    classifier = ClaudeClassifier(make_settings(**settings), client=fake)
    with pytest.raises(LLMError) as info:
        asyncio.run(classifier.classify(TRANSCRIPT))
    return fake, info.value


# ------------------------------------------------------------------- éxito


def test_successful_classification_and_request_shape():
    fake, result = classify([make_response()])
    assert result.classification.acceso_decisor == "comite"
    assert result.attempts == 1
    assert result.usage.cache_read_input_tokens == 2000

    params = fake.calls[0]
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert params["output_config"]["effort"] == "medium"
    assert params["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "<transcripcion>" in params["messages"][0]["content"]
    # Se usan structured outputs, no herramientas forzadas (Opus/Sonnet 5.5 las rechazan).
    assert "tool_choice" not in params and "tools" not in params
    # El resultado de la venta nunca se envía al modelo.
    assert "cierre" not in params["messages"][0]["content"].lower()


def test_default_model_is_haiku():
    assert Settings(_env_file=None).llm_model == "claude-haiku-5-5"


def test_empty_env_values_fall_back_to_defaults(tmp_path):
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=\nREFERENCE_DATE=\n", encoding="utf-8")
    settings = Settings(_env_file=env)
    assert settings.reference_date is None
    assert settings.anthropic_api_key is None


def test_refusal_fallbacks_are_requested_on_supported_models():
    fake, _ = classify([make_response(model="claude-opus-5-5")], llm_model="claude-opus-5-5")
    assert fake.calls[0]["betas"] == [FALLBACK_BETA]
    assert fake.calls[0]["fallbacks"] == "default"


def test_no_fallbacks_on_models_without_support():
    fake, _ = classify([make_response(model="claude-haiku-5-5")], llm_model="claude-haiku-5-5")
    assert "fallbacks" not in fake.calls[0]
    assert "betas" not in fake.calls[0]


def test_fallback_usage_is_reported():
    iterations = [SimpleNamespace(type="message"), SimpleNamespace(type="fallback_message")]
    _, result = classify([make_response(model="claude-opus-4-8", iterations=iterations)])
    assert result.fallback_used
    assert result.model == "claude-opus-4-8"


# ------------------------------------------------- respuestas inválidas


def test_invalid_json_is_retried_with_feedback():
    fake, result = classify([make_response("{no es json"), make_response()])
    assert result.attempts == 2
    assert "no pasó la validación" in fake.calls[1]["messages"][0]["content"]
    assert result.usage.input_tokens == 2000  # se suman los dos intentos


def test_schema_violation_is_retried():
    bad = {**VALID_PAYLOAD, "urgencia": "altísima"}
    fake, result = classify([make_response(bad), make_response()])
    assert result.attempts == 2
    assert "urgencia" in fake.calls[1]["messages"][0]["content"]


def test_truncated_response_is_retried():
    _, result = classify([make_response("{", stop_reason="max_tokens"), make_response()])
    assert result.attempts == 2


def test_gives_up_after_validation_retries():
    fake, error = classify_error([make_response("{"), make_response("{")])
    assert error.kind is LLMErrorKind.INVALID_OUTPUT
    assert not error.fatal
    assert len(fake.calls) == 2


def test_refusal_is_not_retried():
    fake, error = classify_error(
        [make_response("", stop_reason="refusal", refusal_category="cyber")]
    )
    assert error.kind is LLMErrorKind.REFUSAL
    assert "cyber" in str(error)
    assert len(fake.calls) == 1


# --------------------------------------------------------- errores de la API


@pytest.mark.parametrize(
    ("exc", "kind", "fatal", "retryable"),
    [
        (api_error(anthropic.AuthenticationError, 401), LLMErrorKind.AUTH, True, False),
        (api_error(anthropic.PermissionDeniedError, 403), LLMErrorKind.PERMISSION, True, False),
        (api_error(anthropic.NotFoundError, 404), LLMErrorKind.CONFIG, True, False),
        (api_error(anthropic.BadRequestError, 400), LLMErrorKind.CONFIG, True, False),
        (api_error(anthropic.PaymentRequiredError, 402), LLMErrorKind.BILLING, True, False),
        (
            api_error(anthropic.EnforcedSpendLimitReachedError, 429),
            LLMErrorKind.BILLING,
            True,
            False,
        ),
        (api_error(anthropic.RateLimitError, 429), LLMErrorKind.RATE_LIMIT, False, True),
        (api_error(anthropic.OverloadedError, 529), LLMErrorKind.OVERLOADED, False, True),
        (api_error(anthropic.InternalServerError, 500), LLMErrorKind.SERVER, False, True),
        (api_error(anthropic.ServiceUnavailableError, 503), LLMErrorKind.SERVER, False, True),
        (timeout_error(), LLMErrorKind.TIMEOUT, False, True),
        (connection_error(), LLMErrorKind.CONNECTION, False, True),
        (anthropic.CredentialsError("sin credenciales"), LLMErrorKind.AUTH, True, False),
    ],
)
def test_sdk_errors_are_translated(exc, kind, fatal, retryable):
    fake, error = classify_error([exc])
    assert error.kind is kind
    assert error.fatal is fatal
    assert error.retryable is retryable
    assert error.user_message  # siempre hay un mensaje para mostrar
    assert len(fake.calls) == 1  # los reintentos de red son del SDK, no nuestros


def test_unexpected_exception_does_not_escape_as_sdk_error():
    _, error = classify_error([RuntimeError("algo raro")])
    assert error.kind is LLMErrorKind.SERVER

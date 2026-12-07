"""Errores del LLM traducidos a un tipo propio.

El resto de la aplicación no conoce las excepciones del SDK: solo ve `LLMError`,
que dice qué pasó (`kind`), si vale la pena reintentar más tarde (`retryable`) y si
hay que detener el batch completo (`fatal`).
"""

from __future__ import annotations

from enum import StrEnum

import anthropic


class LLMErrorKind(StrEnum):
    AUTH = "auth"
    PERMISSION = "permission"
    BILLING = "billing"
    CONFIG = "config"
    RATE_LIMIT = "rate_limit"
    OVERLOADED = "overloaded"
    SERVER = "server"
    TIMEOUT = "timeout"
    CONNECTION = "connection"
    REFUSAL = "refusal"
    INVALID_OUTPUT = "invalid_output"


# Errores que afectan a todas las llamadas: no tiene sentido seguir el batch.
FATAL_KINDS = {
    LLMErrorKind.AUTH,
    LLMErrorKind.PERMISSION,
    LLMErrorKind.BILLING,
    LLMErrorKind.CONFIG,
}

# Errores transitorios: el SDK ya reintentó; se pueden volver a intentar más tarde.
RETRYABLE_KINDS = {
    LLMErrorKind.RATE_LIMIT,
    LLMErrorKind.OVERLOADED,
    LLMErrorKind.SERVER,
    LLMErrorKind.TIMEOUT,
    LLMErrorKind.CONNECTION,
}

USER_MESSAGES: dict[LLMErrorKind, str] = {
    LLMErrorKind.AUTH: "No hay credenciales válidas para la API de Anthropic. Revisa "
    "ANTHROPIC_API_KEY o inicia sesión con `ant auth login`.",
    LLMErrorKind.PERMISSION: "La credencial no tiene permiso para usar este modelo.",
    LLMErrorKind.BILLING: "La cuenta de Anthropic alcanzó su límite de gasto o no tiene saldo.",
    LLMErrorKind.CONFIG: "La API rechazó la solicitud por un problema de configuración "
    "(modelo o parámetros).",
    LLMErrorKind.RATE_LIMIT: "Se alcanzó el límite de solicitudes de la API. Intenta de "
    "nuevo en unos minutos.",
    LLMErrorKind.OVERLOADED: "La API está sobrecargada. Intenta de nuevo en unos minutos.",
    LLMErrorKind.SERVER: "La API respondió con un error interno. Intenta de nuevo más tarde.",
    LLMErrorKind.TIMEOUT: "La API tardó demasiado en responder.",
    LLMErrorKind.CONNECTION: "No se pudo conectar con la API. Revisa la conexión a internet.",
    LLMErrorKind.REFUSAL: "El modelo no clasificó esta reunión por sus filtros de seguridad.",
    LLMErrorKind.INVALID_OUTPUT: "El modelo devolvió una respuesta que no cumple el formato "
    "esperado.",
}


class LLMError(Exception):
    def __init__(self, kind: LLMErrorKind, detail: str = "", request_id: str | None = None):
        self.kind = kind
        self.detail = detail
        self.request_id = request_id
        super().__init__(f"{USER_MESSAGES[kind]} {detail}".strip())

    @property
    def fatal(self) -> bool:
        return self.kind in FATAL_KINDS

    @property
    def retryable(self) -> bool:
        return self.kind in RETRYABLE_KINDS

    @property
    def user_message(self) -> str:
        return USER_MESSAGES[self.kind]


def _request_id(exc: anthropic.APIStatusError) -> str | None:
    return getattr(exc, "request_id", None)


def from_sdk_error(exc: Exception) -> LLMError:
    """Traduce una excepción del SDK. El orden va de la clase más específica a la más general."""
    if isinstance(exc, anthropic.CredentialsError):
        return LLMError(LLMErrorKind.AUTH, str(exc))
    if isinstance(exc, anthropic.APITimeoutError):  # subclase de APIConnectionError
        return LLMError(LLMErrorKind.TIMEOUT)
    if isinstance(exc, anthropic.APIConnectionError):
        return LLMError(LLMErrorKind.CONNECTION)
    if not isinstance(exc, anthropic.APIStatusError):
        return LLMError(LLMErrorKind.SERVER, f"{type(exc).__name__}: {exc}")

    rid = _request_id(exc)
    message = getattr(exc, "message", str(exc))
    if isinstance(exc, anthropic.AuthenticationError):
        return LLMError(LLMErrorKind.AUTH, request_id=rid)
    if isinstance(exc, anthropic.EnforcedSpendLimitReachedError):  # subclase de RateLimitError
        return LLMError(LLMErrorKind.BILLING, message, rid)
    if isinstance(exc, anthropic.PaymentRequiredError):
        return LLMError(LLMErrorKind.BILLING, message, rid)
    if isinstance(exc, anthropic.PermissionDeniedError):
        return LLMError(LLMErrorKind.PERMISSION, message, rid)
    if isinstance(exc, anthropic.RateLimitError):
        return LLMError(LLMErrorKind.RATE_LIMIT, request_id=rid)
    if isinstance(exc, anthropic.NotFoundError | anthropic.BadRequestError):
        return LLMError(LLMErrorKind.CONFIG, message, rid)
    if isinstance(exc, anthropic.OverloadedError):  # 529, subclase de InternalServerError
        return LLMError(LLMErrorKind.OVERLOADED, request_id=rid)
    if exc.status_code >= 500:
        return LLMError(LLMErrorKind.SERVER, f"HTTP {exc.status_code}", rid)
    return LLMError(LLMErrorKind.CONFIG, f"HTTP {exc.status_code}: {message}", rid)

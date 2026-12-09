"""Aplicación FastAPI.

Desarrollo (desde backend/):
    uvicorn app.main:app --reload
Documentación interactiva en http://localhost:8000/docs
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.ratelimit import RateLimiter
from app.api.routes import error_response, router
from app.core.config import Settings, get_settings
from app.data import DataLoadError
from app.services.repository import Repository

logger = logging.getLogger("webdox")


def create_app(
    settings: Settings | None = None,
    repository: Repository | None = None,
    classifier: Any | None = None,
    assistant: Any | None = None,
) -> FastAPI:
    """Arma la aplicación. Los tests inyectan datos y un clasificador falso."""
    settings = settings or get_settings()
    app = FastAPI(
        title="Webdox · Inteligencia de reuniones comerciales",
        version="1.0.0",
        description="Clasificación de reuniones con Claude y métricas de conversión.",
    )
    app.state.settings = settings
    app.state.repository = repository or Repository(settings)
    app.state.classifier = classifier
    app.state.assistant = assistant
    app.state.rate_limiter = RateLimiter(settings.classify_requests_per_minute)
    app.state.daily_limiter = RateLimiter(settings.classify_daily_limit, period_seconds=86_400)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Internal-Token"],
    )

    # Todas las respuestas de error usan el mismo formato: {error, mensaje, reintentable}.
    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return error_response(exc.status_code, f"http_{exc.status_code}", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'][1:]) or 'cuerpo'}: {e['msg']}"
            for e in exc.errors()[:5]
        )
        return error_response(422, "solicitud_invalida", f"Parámetros inválidos: {problems}")

    @app.exception_handler(DataLoadError)
    async def data_error(_: Request, exc: DataLoadError):
        logger.error("No se pudo cargar el dataset: %s", exc)
        return error_response(503, "datos_no_disponibles", f"No se pudo cargar el dataset: {exc}")

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception):
        logger.exception("Error no controlado", exc_info=exc)
        return error_response(500, "error_interno", "Ocurrió un error inesperado en el servidor.")

    app.include_router(router)
    return app


app = create_app()

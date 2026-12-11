"""Endpoints de la API."""

from __future__ import annotations

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from app.analytics.agenda import AgendaItem, build_agenda
from app.analytics.metrics import EVIDENCE_LABELS, METHODOLOGY, Metrics, compute_metrics
from app.analytics.momentum import LEVEL_LABELS, MAX_SCORE, POINTS, momentum
from app.api.filters import MeetingFilters, MeetingListParams
from app.api.ratelimit import RateLimiter
from app.api.schemas import (
    AskRequest,
    AskResponse,
    AskStep,
    ClassifyRequest,
    ClassifyResponse,
    ErrorBody,
    Health,
    MeetingDetail,
    MeetingList,
    MeetingSummary,
)
from app.assistant.agent import DataAssistant, Turn
from app.assistant.tools import Toolbox
from app.core.config import Settings
from app.data.models import DataQualityReport, IssueCode
from app.data.normalizers import normalize_transcript
from app.llm.client import ClaudeClassifier
from app.llm.errors import LLMError, LLMErrorKind
from app.llm.pricing import estimate_cost_usd
from app.llm.prompt import PROMPT_VERSION
from app.llm.schema import CATEGORY_GUIDE, CONFIDENCE_GUIDE
from app.services.repository import Repository

router = APIRouter()

Filters = Annotated[MeetingFilters, Query()]


def _repo(request: Request) -> Repository:
    return request.app.state.repository


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def error_response(
    status: int,
    error: str,
    message: str,
    *,
    retryable: bool = False,
    retry_after: int | None = None,
) -> JSONResponse:
    headers = {"Retry-After": str(retry_after)} if retry_after else None
    body = ErrorBody(error=error, mensaje=message, reintentable=retryable)
    return JSONResponse(status_code=status, content=body.model_dump(), headers=headers)


# ------------------------------------------------------------------ lectura


@router.get("/health", response_model=Health, tags=["sistema"])
def health(request: Request) -> Health:
    snapshot = _repo(request).snapshot()
    return Health(
        status="ok",
        reuniones=len(snapshot.views),
        clasificadas=sum(1 for v in snapshot.views if v.classification is not None),
        modelo=_settings(request).llm_model,
        prompt_version=PROMPT_VERSION,
    )


@router.get("/api/meetings", response_model=MeetingList, tags=["reuniones"])
def list_meetings(
    request: Request,
    params: Annotated[MeetingListParams, Query()],
) -> MeetingList:
    views = params.apply(_repo(request).snapshot().views)
    if params.orden == "cliente":
        views.sort(key=lambda v: (v.meeting.cliente.lower(), v.meeting.id))
    elif params.orden == "momentum":
        views.sort(key=lambda v: (-(v.momentum.puntaje if v.momentum else -1), v.meeting.id))
    else:  # Más recientes primero; sin fecha al final.
        views.sort(
            key=lambda v: (
                v.meeting.fecha is None,
                -(v.meeting.fecha.toordinal() if v.meeting.fecha else 0),
                v.meeting.id,
            )
        )
    return MeetingList(total=len(views), items=[MeetingSummary.from_view(v) for v in views])


@router.get(
    "/api/meetings/{meeting_id}",
    response_model=MeetingDetail,
    responses={404: {"model": ErrorBody}},
    tags=["reuniones"],
)
def get_meeting(request: Request, meeting_id: str) -> MeetingDetail:
    view = _repo(request).snapshot().by_id.get(meeting_id.upper())
    if view is None:
        raise HTTPException(404, f"No existe la reunión {meeting_id}.")
    return MeetingDetail.from_view(view)


@router.get("/api/metrics", response_model=Metrics, tags=["análisis"])
def get_metrics(request: Request, filters: Filters) -> Metrics:
    return compute_metrics(filters.apply(_repo(request).snapshot().views))


@router.get("/api/agenda", response_model=list[AgendaItem], tags=["análisis"])
def get_agenda(request: Request, filters: Filters) -> list[AgendaItem]:
    # La agenda mira a los clientes completos (quién ya compró), así que se arma con
    # todas las reuniones y después se filtra.
    snapshot = _repo(request).snapshot()
    allowed = {v.meeting.id for v in filters.apply(snapshot.views)}
    return [item for item in build_agenda(snapshot.views) if item.meeting_id in allowed]


@router.get("/api/data-quality", response_model=DataQualityReport, tags=["calidad"])
def data_quality(request: Request) -> DataQualityReport:
    return _repo(request).snapshot().quality


@router.get("/api/validation", responses={404: {"model": ErrorBody}}, tags=["calidad"])
def validation(request: Request) -> dict[str, Any]:
    report = _repo(request).validation_report()
    if report is None:
        raise HTTPException(
            404, "Aún no hay reporte de validación: corre scripts/validate.py --json."
        )
    return report


@router.get("/api/categories", tags=["sistema"])
def categories(request: Request) -> dict[str, Any]:
    """Etiquetas y definiciones de cada categoría, para que el frontend no las duplique."""
    snapshot = _repo(request).snapshot()
    return {
        "campos": [g.model_dump() for g in CATEGORY_GUIDE],
        "senal_de_compra": {"true": "Con señal de compra", "false": "Sin señal de compra"},
        "momentum": {
            "maximo": MAX_SCORE,
            "niveles": {lvl.value: lbl for lvl, lbl in LEVEL_LABELS.items()},
            "puntos": {f: {str(k): v for k, v in t.items()} for f, t in POINTS.items()},
        },
        "evidencia": {e.value: lbl for e, lbl in EVIDENCE_LABELS.items()},
        "confianza": {
            level.value: {"label": label, "description": text[0].upper() + text[1:]}
            for level, (label, text) in CONFIDENCE_GUIDE.items()
        },
        "metodologia": METHODOLOGY,
        "vendedores": sorted({v.meeting.vendedor for v in snapshot.views if v.meeting.vendedor}),
    }


# --------------------------------------------------------- clasificar en vivo

_ERROR_STATUS: dict[LLMErrorKind, int] = {
    LLMErrorKind.AUTH: 503,
    LLMErrorKind.PERMISSION: 503,
    LLMErrorKind.BILLING: 503,
    LLMErrorKind.CONFIG: 503,
    LLMErrorKind.RATE_LIMIT: 503,
    LLMErrorKind.OVERLOADED: 503,
    LLMErrorKind.SERVER: 503,
    LLMErrorKind.CONNECTION: 503,
    LLMErrorKind.TIMEOUT: 504,
    LLMErrorKind.REFUSAL: 422,
    LLMErrorKind.INVALID_OUTPUT: 502,
}
RETRY_AFTER_SECONDS = 30


def _authorized(request: Request, settings: Settings) -> bool:
    """Sin token configurado (desarrollo) se acepta todo; con token, solo quien lo trae."""
    if settings.internal_api_token is None:
        return True
    given = request.headers.get("x-internal-token", "")
    expected = settings.internal_api_token.get_secret_value()
    return hmac.compare_digest(given.encode(), expected.encode())


def _client_key(request: Request) -> str:
    # X-Forwarded-For lo pone el servidor de Next.js con la IP del usuario. Solo se
    # confía en él si la llamada pasó la verificación del token (o en desarrollo).
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "desconocido"


def _classifier(request: Request) -> ClaudeClassifier:
    state = request.app.state
    if state.classifier is None:
        state.classifier = ClaudeClassifier(state.settings)
    return state.classifier


# Barreras de los endpoints que gastan créditos del LLM. Orden: token, validación de la
# entrada (un texto inválido no consume cupo) y recién entonces los límites de uso.


def _check_token(request: Request, settings: Settings) -> JSONResponse | None:
    if _authorized(request, settings):
        return None
    return error_response(
        401, "no_autorizado", "Esta función solo se puede usar desde el dashboard."
    )


def _check_limits(request: Request) -> JSONResponse | None:
    limiter: RateLimiter = request.app.state.rate_limiter
    if (wait := limiter.check(_client_key(request))) is not None:
        seconds = max(1, int(wait) + 1)
        return error_response(
            429,
            "demasiadas_solicitudes",
            f"Alcanzaste el límite de {limiter.max_calls} consultas por minuto. "
            f"Intenta de nuevo en {seconds} s.",
            retryable=True,
            retry_after=seconds,
        )
    daily: RateLimiter = request.app.state.daily_limiter
    if daily.check("global") is not None:
        return error_response(
            429,
            "limite_diario",
            f"La demo alcanzó su límite de {daily.max_calls} consultas al modelo por día. "
            "Vuelve a intentarlo mañana; las vistas con el dataset siguen disponibles.",
            retryable=False,
        )
    return None


def _llm_error_response(error: LLMError) -> JSONResponse:
    retryable = error.retryable or error.kind is LLMErrorKind.INVALID_OUTPUT
    return error_response(
        _ERROR_STATUS[error.kind],
        f"llm_{error.kind.value}",
        error.user_message,
        retryable=retryable,
        retry_after=RETRY_AFTER_SECONDS if error.retryable else None,
    )


@router.post(
    "/api/classify",
    response_model=ClassifyResponse,
    responses={
        401: {"model": ErrorBody},
        413: {"model": ErrorBody},
        422: {"model": ErrorBody},
        429: {"model": ErrorBody},
        502: {"model": ErrorBody},
        503: {"model": ErrorBody},
        504: {"model": ErrorBody},
    },
    tags=["clasificación"],
)
async def classify(request: Request, body: ClassifyRequest) -> ClassifyResponse | JSONResponse:
    settings = _settings(request)
    if denied := _check_token(request, settings):
        return denied
    text = body.transcripcion
    if len(text) > settings.classify_max_chars:
        return error_response(
            413,
            "texto_muy_largo",
            f"La transcripción tiene {len(text):,} caracteres; el máximo es "
            f"{settings.classify_max_chars:,}.",
        )

    normalized = normalize_transcript(text)
    codes = {issue.code for issue in normalized.issues}
    if codes & {IssueCode.TRANSCRIPCION_VACIA, IssueCode.TRANSCRIPCION_SIN_DIALOGO}:
        return error_response(
            422,
            "sin_dialogo",
            "No hay una conversación que clasificar. Pega la transcripción con un hablante "
            "por línea, por ejemplo «Ana (Webdox): …» y «Pedro (Gerente Legal): …».",
        )

    if limited := _check_limits(request):
        return limited

    try:
        result = await _classifier(request).classify(normalized.value)
    except LLMError as error:
        return _llm_error_response(error)

    notices = []
    if IssueCode.POSIBLE_PROMPT_INJECTION in codes:
        notices.append(
            "La transcripción contiene instrucciones dirigidas a una IA. Se trataron como "
            "parte de la conversación y no se siguieron."
        )
    if IssueCode.TRANSCRIPCION_EXTENSA in codes:
        notices.append("Transcripción extensa: la clasificación resume la reunión completa.")

    return ClassifyResponse(
        clasificacion=result.classification,
        momentum=momentum(result.classification),
        modelo=result.model,
        latencia_ms=result.latency_ms,
        costo_estimado_usd=estimate_cost_usd(result.model, result.usage),
        avisos=notices,
    )


# ------------------------------------------------------- pregúntale a los datos


def _assistant(request: Request) -> DataAssistant:
    state = request.app.state
    if state.assistant is None:
        state.assistant = DataAssistant(state.settings, Toolbox(state.repository))
    return state.assistant


@router.post(
    "/api/ask",
    response_model=AskResponse,
    responses={
        401: {"model": ErrorBody},
        413: {"model": ErrorBody},
        422: {"model": ErrorBody},
        429: {"model": ErrorBody},
        502: {"model": ErrorBody},
        503: {"model": ErrorBody},
        504: {"model": ErrorBody},
    },
    tags=["asistente"],
)
async def ask(request: Request, body: AskRequest) -> AskResponse | JSONResponse:
    """Responde una pregunta sobre los datos con tool calling sobre las métricas."""
    settings = _settings(request)
    if denied := _check_token(request, settings):
        return denied
    question = body.pregunta.strip()
    if not question:
        return error_response(422, "pregunta_vacia", "Escribe una pregunta.")
    if len(question) > settings.assistant_max_question_chars:
        return error_response(
            413,
            "pregunta_muy_larga",
            f"La pregunta tiene {len(question)} caracteres; el máximo es "
            f"{settings.assistant_max_question_chars}.",
        )
    if limited := _check_limits(request):
        return limited

    history = [Turn(t.pregunta, t.respuesta) for t in body.historial]
    try:
        answer = await _assistant(request).ask(question, history)
    except LLMError as error:
        return _llm_error_response(error)

    return AskResponse(
        respuesta=answer.respuesta,
        pasos=[AskStep(**vars(step)) for step in answer.pasos],
        modelo=answer.modelo,
        latencia_ms=answer.latencia_ms,
        llamadas_al_modelo=answer.llamadas_al_modelo,
        costo_estimado_usd=estimate_cost_usd(answer.modelo, answer.usage),
    )

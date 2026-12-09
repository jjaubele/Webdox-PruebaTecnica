"""«Pregúntale a los datos»: un loop de tool calling sobre las métricas del dashboard.

Claude recibe la pregunta y las herramientas de `tools.py`, decide cuáles llamar,
el backend las ejecuta y le devuelve los resultados, hasta que responde con texto.

Se usa un loop manual (no el Tool Runner, que está en beta) porque se necesita:
- un máximo de pasos, para acotar costo y latencia;
- registrar cada llamada (herramienta, entrada, si falló) para mostrarla al usuario;
- el mismo mapeo de errores de la API que la clasificación (`LLMError`).
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from app.assistant.prompt import SYSTEM_PROMPT
from app.assistant.tools import Toolbox, run_tool, tool_definitions
from app.core.config import Settings
from app.llm.client import Usage, build_sdk_client
from app.llm.errors import LLMError, LLMErrorKind, from_sdk_error

TOOL_DEFINITIONS = tool_definitions()


@dataclass
class ToolCall:
    herramienta: str
    entrada: dict[str, Any]
    error: bool
    resultado: str  # Resumen corto para mostrar; el modelo recibe el JSON completo.


@dataclass
class Answer:
    respuesta: str
    pasos: list[ToolCall]
    modelo: str
    usage: Usage
    latencia_ms: int
    llamadas_al_modelo: int


@dataclass
class Turn:
    pregunta: str
    respuesta: str


def _summary(content: str, is_error: bool) -> str:
    if is_error:
        return content[:300]
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return content[:200]
    for key in ("reuniones", "oportunidades", "valores", "vendedores"):
        if isinstance(data.get(key), list):
            shown = len(data[key])
            total = data.get("total")
            if isinstance(total, int) and total > shown:
                return f"{shown} de {total} resultados"
            return f"{shown} resultados"
    if "conversion" in data and isinstance(data["conversion"], dict):
        c = data["conversion"]
        return f"conversión {c.get('cerradas')}/{c.get('n')}"
    if "id" in data:
        return f"reunión {data['id']}"
    return "ok"


@dataclass
class DataAssistant:
    settings: Settings
    toolbox: Toolbox
    client: Any = None
    model: str = field(init=False)

    def __post_init__(self) -> None:
        self.model = self.settings.assistant_model or self.settings.llm_model
        if self.client is None:
            self.client = build_sdk_client(self.settings)

    def _params(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "model": self.model,
            "max_tokens": self.settings.llm_max_tokens,
            # Herramientas y system prompt son fijos: la caché cubre ambos (van antes).
            "system": [
                {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
            ],
            "tools": TOOL_DEFINITIONS,
            "messages": messages,
            "output_config": {"effort": self.settings.llm_effort},
        }

    async def ask(self, question: str, history: list[Turn] | None = None) -> Answer:
        start = time.perf_counter()
        messages: list[dict[str, Any]] = []
        for turn in history or []:
            messages.append({"role": "user", "content": turn.pregunta})
            messages.append({"role": "assistant", "content": turn.respuesta})
        messages.append({"role": "user", "content": question})

        steps: list[ToolCall] = []
        usage = Usage()
        model = self.model
        for call in range(1, self.settings.assistant_max_steps + 1):
            try:
                response = await self.client.beta.messages.create(**self._params(messages))
            except LLMError:
                raise
            except Exception as exc:  # cualquier error del SDK o de red
                raise from_sdk_error(exc) from exc

            usage = usage + Usage.from_response(getattr(response, "usage", None))
            model = getattr(response, "model", model)
            stop = getattr(response, "stop_reason", None)

            if stop == "refusal":
                raise LLMError(LLMErrorKind.REFUSAL)
            if stop == "max_tokens":
                raise LLMError(LLMErrorKind.INVALID_OUTPUT, "La respuesta quedó truncada.")

            tool_uses = [b for b in response.content if getattr(b, "type", None) == "tool_use"]
            if stop != "tool_use" or not tool_uses:
                text = "\n\n".join(
                    b.text for b in response.content if getattr(b, "type", None) == "text"
                ).strip()
                if not text:
                    raise LLMError(LLMErrorKind.INVALID_OUTPUT, "La respuesta no trajo texto.")
                return Answer(
                    respuesta=text,
                    pasos=steps,
                    modelo=model,
                    usage=usage,
                    latencia_ms=int((time.perf_counter() - start) * 1000),
                    llamadas_al_modelo=call,
                )

            # El turno del asistente va completo (incluye thinking y tool_use).
            messages.append({"role": "assistant", "content": response.content})
            results = []
            for block in tool_uses:
                content, is_error = run_tool(self.toolbox, block.name, block.input)
                steps.append(
                    ToolCall(
                        herramienta=block.name,
                        entrada=block.input if isinstance(block.input, dict) else {},
                        error=is_error,
                        resultado=_summary(content, is_error),
                    )
                )
                result: dict[str, Any] = {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": content,
                }
                if is_error:
                    result["is_error"] = True
                results.append(result)
            messages.append({"role": "user", "content": results})

        raise LLMError(
            LLMErrorKind.INVALID_OUTPUT,
            f"No alcancé a responder en {self.settings.assistant_max_steps} pasos. "
            "Prueba con una pregunta más acotada.",
        )

"""Tests de «Pregúntale a los datos»: herramientas, loop de tool calling y endpoint."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest
from fastapi.testclient import TestClient

from app.assistant.agent import DataAssistant, Turn
from app.assistant.tools import TOOLS, Toolbox, run_tool, tool_definitions
from app.core.config import get_settings
from app.llm.errors import LLMError, LLMErrorKind
from app.main import create_app
from tests.llm_fakes import FakeAnthropic, api_error, make_settings


def _settings(**overrides: Any):
    real = get_settings()
    return make_settings(
        data_csv_path=real.data_csv_path,
        classifications_path=real.classifications_path,
        reference_date=real.reference_date,
        **overrides,
    )


@pytest.fixture(scope="module")
def toolbox() -> Toolbox:
    app = create_app(_settings())
    return Toolbox(app.state.repository)


def tool_use(name: str, tool_input: dict[str, Any], id_: str = "toolu_1") -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=tool_input)


def response(blocks: list[Any], stop_reason: str) -> SimpleNamespace:
    return SimpleNamespace(
        content=blocks,
        stop_reason=stop_reason,
        model="claude-haiku-5-5",
        usage=SimpleNamespace(
            input_tokens=800,
            output_tokens=120,
            cache_read_input_tokens=3000,
            cache_creation_input_tokens=0,
        ),
    )


def text(value: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=value)


# ------------------------------------------------------------- herramientas


def test_tool_definitions_are_flat_and_closed():
    definitions = tool_definitions()
    assert [d["name"] for d in definitions] == [t.name for t in TOOLS]
    for d in definitions:
        dumped = json.dumps(d)
        assert "$ref" not in dumped and "$defs" not in dumped
        assert d["input_schema"]["type"] == "object"
        assert d["input_schema"].get("additionalProperties") is False


def test_metricas_generales_matches_the_dashboard(toolbox):
    content, is_error = run_tool(toolbox, "metricas_generales", {})
    assert not is_error
    data = json.loads(content)
    assert data["conversion"]["n"] == 58
    assert 0 < data["conversion"]["tasa"] < 1
    assert data["hallazgos"]  # el dashboard muestra al menos un hallazgo


def test_conversion_por_campo_with_filters(toolbox):
    content, is_error = run_tool(
        toolbox,
        "conversion_por_campo",
        {"campo": "objecion_principal", "filtros": {"vendedor": ["Ana Gómez"]}},
    )
    assert not is_error
    data = json.loads(content)
    assert data["campo"] == "objecion_principal"
    assert sum(v["conversion"]["n"] for v in data["valores"]) == data["conversion_general"]["n"]


def test_buscar_reuniones_respects_limit_and_text(toolbox):
    data = json.loads(run_tool(toolbox, "buscar_reuniones", {"limite": 3})[0])
    assert data["mostradas"] == 3 and len(data["reuniones"]) == 3
    assert data["total"] == 62

    data = json.loads(
        run_tool(toolbox, "buscar_reuniones", {"filtros": {"texto": "ciberguarda"}})[0]
    )
    assert data["total"] == 2


def test_ver_reunion_returns_quotes_but_not_the_transcript(toolbox):
    data = json.loads(run_tool(toolbox, "ver_reunion", {"id": "r027"})[0])
    assert data["id"] == "R027"
    assert data["intento_manipulacion"] is True
    assert "citas" in data
    assert "transcripcion" not in data


def test_agenda_only_lists_open_opportunities(toolbox):
    data = json.loads(run_tool(toolbox, "agenda", {"limite": 5})[0])
    assert 0 < len(data["oportunidades"]) <= 5
    assert data["total"] >= len(data["oportunidades"])


@pytest.mark.parametrize(
    ("name", "tool_input", "fragment"),
    [
        ("no_existe", {}, "No existe la herramienta"),
        ("conversion_por_campo", {"campo": "color"}, "Entrada inválida"),
        ("buscar_reuniones", {"limite": 500}, "Entrada inválida"),
        ("buscar_reuniones", {"filtros": {"extra": 1}}, "Entrada inválida"),
        ("ver_reunion", {"id": "R999"}, "No existe la reunión"),
        ("ver_reunion", {"id": "DROP TABLE"}, "Entrada inválida"),
        ("vendedores", {"filtros": {"vendedor": ["Ana Gomes"]}}, "Vendedor desconocido"),
    ],
)
def test_bad_tool_input_comes_back_as_an_error(toolbox, name, tool_input, fragment):
    content, is_error = run_tool(toolbox, name, tool_input)
    assert is_error
    assert fragment in content


# --------------------------------------------------------------------- loop


def make_assistant(toolbox, outcomes, **overrides) -> tuple[DataAssistant, FakeAnthropic]:
    fake = FakeAnthropic(list(outcomes))
    return DataAssistant(_settings(**overrides), toolbox, client=fake), fake


def test_loop_runs_the_tool_and_returns_the_answer(toolbox):
    assistant, fake = make_assistant(
        toolbox,
        [
            response(
                [SimpleNamespace(type="thinking", thinking=""), tool_use("metricas_generales", {})],
                "tool_use",
            ),
            response([text("La conversión general es **X**.")], "end_turn"),
        ],
    )
    answer = asyncio.run(assistant.ask("¿Cómo vamos?"))

    assert answer.respuesta == "La conversión general es **X**."
    assert answer.llamadas_al_modelo == 2
    assert [s.herramienta for s in answer.pasos] == ["metricas_generales"]
    assert not answer.pasos[0].error
    assert answer.usage.input_tokens == 1600

    first, second = fake.calls
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert {t["name"] for t in first["tools"]} == {t.name for t in TOOLS}
    # El segundo pedido lleva el turno del asistente completo y el resultado de la herramienta.
    assistant_turn, tool_turn = second["messages"][-2:]
    assert assistant_turn["role"] == "assistant"
    assert assistant_turn["content"][0].type == "thinking"
    result = tool_turn["content"][0]
    assert result["tool_use_id"] == "toolu_1"
    assert "is_error" not in result
    assert json.loads(result["content"])["conversion"]["n"] == 58


def test_tool_errors_are_reported_to_the_model(toolbox):
    assistant, fake = make_assistant(
        toolbox,
        [
            response([tool_use("ver_reunion", {"id": "R999"})], "tool_use"),
            response([text("Esa reunión no existe.")], "end_turn"),
        ],
    )
    answer = asyncio.run(assistant.ask("¿Qué pasó en R999?"))
    assert answer.pasos[0].error
    result = fake.calls[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True
    assert "No existe la reunión" in result["content"]


def test_parallel_tool_calls_get_one_result_each(toolbox):
    assistant, fake = make_assistant(
        toolbox,
        [
            response(
                [
                    tool_use("vendedores", {}, "toolu_a"),
                    tool_use("agenda", {"limite": 3}, "toolu_b"),
                ],
                "tool_use",
            ),
            response([text("Listo.")], "end_turn"),
        ],
    )
    answer = asyncio.run(assistant.ask("Resumen por vendedor y agenda"))
    assert [s.herramienta for s in answer.pasos] == ["vendedores", "agenda"]
    assert answer.pasos[1].resultado.startswith("3 de ")
    ids = [r["tool_use_id"] for r in fake.calls[1]["messages"][-1]["content"]]
    assert ids == ["toolu_a", "toolu_b"]


def test_history_is_sent_before_the_question(toolbox):
    assistant, fake = make_assistant(toolbox, [response([text("Sí.")], "end_turn")])
    asyncio.run(assistant.ask("¿Y en retail?", [Turn("¿Cómo vamos?", "Bien.")]))
    roles = [(m["role"], m["content"]) for m in fake.calls[0]["messages"]]
    assert roles == [
        ("user", "¿Cómo vamos?"),
        ("assistant", "Bien."),
        ("user", "¿Y en retail?"),
    ]


def test_step_limit_stops_the_loop(toolbox):
    loop = [response([tool_use("metricas_generales", {})], "tool_use")] * 2
    assistant, fake = make_assistant(toolbox, loop, assistant_max_steps=2)
    with pytest.raises(LLMError) as info:
        asyncio.run(assistant.ask("¿?"))
    assert info.value.kind is LLMErrorKind.INVALID_OUTPUT
    assert len(fake.calls) == 2


@pytest.mark.parametrize(
    ("outcome", "kind"),
    [
        (api_error(anthropic.AuthenticationError, 401), LLMErrorKind.AUTH),
        (api_error(anthropic.RateLimitError, 429), LLMErrorKind.RATE_LIMIT),
        (response([text("...")], "refusal"), LLMErrorKind.REFUSAL),
        (response([text("a medias")], "max_tokens"), LLMErrorKind.INVALID_OUTPUT),
        (response([], "end_turn"), LLMErrorKind.INVALID_OUTPUT),
    ],
)
def test_api_failures_map_to_llm_errors(toolbox, outcome, kind):
    assistant, _ = make_assistant(toolbox, [outcome])
    with pytest.raises(LLMError) as info:
        asyncio.run(assistant.ask("¿Cómo vamos?"))
    assert info.value.kind is kind


# ----------------------------------------------------------------- endpoint


def make_client(outcomes=(), **overrides) -> tuple[TestClient, FakeAnthropic]:
    settings = _settings(**overrides)
    app = create_app(settings)
    fake = FakeAnthropic(list(outcomes))
    app.state.assistant = DataAssistant(settings, Toolbox(app.state.repository), client=fake)
    return TestClient(app, raise_server_exceptions=False), fake


def test_ask_endpoint_returns_answer_steps_and_cost():
    client, _ = make_client(
        [
            response([tool_use("agenda", {"limite": 3})], "tool_use"),
            response([text("Llama primero a **R012**.")], "end_turn"),
        ]
    )
    res = client.post("/api/ask", json={"pregunta": "¿A quién llamo el lunes?"})
    assert res.status_code == 200
    body = res.json()
    assert body["respuesta"] == "Llama primero a **R012**."
    assert body["pasos"][0]["herramienta"] == "agenda"
    assert body["pasos"][0]["entrada"] == {"limite": 3}
    assert body["llamadas_al_modelo"] == 2
    assert body["costo_estimado_usd"] > 0


def test_ask_endpoint_validates_the_question_before_spending():
    client, fake = make_client(assistant_max_question_chars=20)
    assert client.post("/api/ask", json={"pregunta": "   "}).json()["error"] == ("pregunta_vacia")
    res = client.post("/api/ask", json={"pregunta": "x" * 21})
    assert res.status_code == 413
    assert fake.calls == []


def test_ask_endpoint_requires_the_token_when_configured():
    client, fake = make_client(internal_api_token="secreto")
    res = client.post("/api/ask", json={"pregunta": "¿Cómo vamos?"})
    assert res.status_code == 401
    assert fake.calls == []


def test_ask_endpoint_maps_llm_errors():
    client, _ = make_client([api_error(anthropic.AuthenticationError, 401)])
    res = client.post("/api/ask", json={"pregunta": "¿Cómo vamos?"})
    assert res.status_code == 503
    assert res.json()["error"] == "llm_auth"


def test_ask_endpoint_shares_the_rate_limit():
    outcomes = [response([text("ok")], "end_turn")] * 6
    client, _ = make_client(outcomes)
    codes = [
        client.post("/api/ask", json={"pregunta": "¿Cómo vamos?"}).status_code for _ in range(6)
    ]
    assert codes[:5] == [200] * 5
    assert codes[5] == 429

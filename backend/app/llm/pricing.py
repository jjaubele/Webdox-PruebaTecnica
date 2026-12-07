"""Precios de referencia (USD por millón de tokens) para estimar el costo de un batch.

Son tarifas de lista de la API de Anthropic a noviembre de 2026; el costo real se ve
en la consola de Anthropic. Escribir en la caché cuesta 1,25 veces el precio de entrada.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.llm.client import Usage


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cache_read: float

    @property
    def cache_write(self) -> float:
        return self.input * 1.25


PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(input=4.00, output=20.00, cache_read=0.20),
    "claude-sonnet-5-5": Price(input=2.00, output=10.00, cache_read=0.10),
    "claude-haiku-5-5": Price(input=0.10, output=0.50, cache_read=0.01),
}


def estimate_cost_usd(model: str, usage: Usage) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    per_token = 1 / 1_000_000
    return per_token * (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cache_read_input_tokens * price.cache_read
        + usage.cache_creation_input_tokens * price.cache_write
    )

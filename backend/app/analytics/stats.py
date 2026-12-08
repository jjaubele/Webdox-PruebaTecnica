"""Estadística para muestras chicas.

Con ~58 reuniones con resultado conocido, cualquier tasa de conversión por
categoría descansa en pocos casos. Estas funciones existen para decir qué tan
seguros podemos estar, no solo cuál es el porcentaje:

- `wilson_interval`: intervalo de confianza de una proporción que se porta bien
  con n chico y con proporciones cercanas a 0 o 1.
- `fisher_exact`: ¿la conversión de un grupo difiere de la del resto más de lo que
  explicaría el azar? Exacto, sin aproximación normal (que no vale con n chico).
- `benjamini_hochberg`: al probar decenas de categorías a la vez, algunas darán
  p < 0,05 por azar. Esta corrección controla la proporción de falsos hallazgos.

Implementadas a mano para no agregar scipy como dependencia; los tests las
comparan contra valores de referencia.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

Z_95 = 1.959963984540054


def wilson_interval(successes: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Intervalo de confianza de Wilson para una proporción.

    Con n chico (n=20) el intervalo normal clásico se sale de [0, 1] y subestima
    la incertidumbre cerca de 0 % o 100 %; Wilson no.
    """
    if n <= 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def fisher_exact(a: int, b: int, c: int, d: int) -> float:
    """p-valor bilateral del test exacto de Fisher para la tabla [[a, b], [c, d]].

    Filas: en el grupo / fuera del grupo. Columnas: cerrada / no cerrada.
    El p-valor suma la probabilidad de todas las tablas con los mismos totales
    que son tan o menos probables que la observada.
    """
    if min(a, b, c, d) < 0:
        raise ValueError("Las celdas de la tabla no pueden ser negativas.")
    row1, col1, n = a + b, a + c, a + b + c + d
    if n == 0:
        return 1.0
    denom = math.comb(n, col1)

    def prob(x: int) -> float:
        return math.comb(row1, x) * math.comb(n - row1, col1 - x) / denom

    lo, hi = max(0, col1 - (n - row1)), min(row1, col1)
    observed = prob(a)
    # Tolerancia relativa para no excluir tablas igual de probables por redondeo.
    p = sum(q for x in range(lo, hi + 1) if (q := prob(x)) <= observed * (1 + 1e-7))
    return min(1.0, p)


def benjamini_hochberg(p_values: Sequence[float]) -> list[float]:
    """q-valores de Benjamini-Hochberg, en el mismo orden que `p_values`."""
    m = len(p_values)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: p_values[i])
    q = [0.0] * m
    running = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        running = min(running, p_values[i] * m / rank)
        q[i] = min(1.0, running)
    return q

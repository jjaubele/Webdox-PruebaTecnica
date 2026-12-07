"""Estadística para muestras chicas."""

from __future__ import annotations

import math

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

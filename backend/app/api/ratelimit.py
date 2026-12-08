"""Límite de llamadas por cliente para el endpoint que gasta dinero (clasificar en vivo).

Ventana deslizante en memoria: suficiente para una sola instancia. Con varias
instancias habría que moverlo a un almacenamiento compartido (por ejemplo, Redis).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable


class RateLimiter:
    def __init__(
        self,
        max_calls: int,
        period_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_calls = max_calls
        self.period = period_seconds
        self._clock = clock
        self._calls: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> float | None:
        """Registra la llamada si cabe. Si no, devuelve los segundos que faltan."""
        now = self._clock()
        with self._lock:
            calls = self._calls[key]
            while calls and now - calls[0] >= self.period:
                calls.popleft()
            if len(calls) >= self.max_calls:
                return self.period - (now - calls[0])
            calls.append(now)
            return None

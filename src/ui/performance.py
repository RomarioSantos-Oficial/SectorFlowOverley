"""Orçamento de FPS e diagnóstico de performance (lógica pura)."""
from __future__ import annotations

import time
from collections import deque

FPS_OPTIONS = (30, 60, 120)
# Widgets caros que o modo leve atualiza com metade da frequência.
EXPENSIVE_WIDGETS = {"standings", "map", "relative", "delta"}


def normalize_fps(value: object) -> int:
    try:
        fps = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 60
    return fps if fps in FPS_OPTIONS else 60


def effective_interval(
    base_interval_s: float,
    fps_budget: object = 60,
    low_consumption: bool = False,
    widget_id: str = "",
) -> float:
    """Intervalo real de atualização respeitando o orçamento de FPS.

    O orçamento limita a frequência máxima (30 FPS = no mínimo 33 ms entre
    atualizações); widgets já mais lentos que o orçamento não mudam. No modo
    leve, widgets caros atualizam com metade da frequência.
    """
    interval = max(0.0, float(base_interval_s))
    floor = 1.0 / normalize_fps(fps_budget)
    interval = max(interval, floor) if interval > 0 else floor
    if low_consumption and widget_id in EXPENSIVE_WIDGETS:
        interval *= 2.0
    return interval


class Diagnostics:
    """Hz de telemetria, frames e tempo médio de atualização por widget."""

    def __init__(self, window_s: float = 2.0) -> None:
        self.window_s = max(0.5, float(window_s))
        self._session_times: deque[float] = deque()
        self._render_ms: dict[str, deque[float]] = {}
        self.frames = 0

    def record_session(self, now: float | None = None) -> None:
        stamp = time.monotonic() if now is None else float(now)
        self._session_times.append(stamp)
        self.frames += 1
        self._prune(stamp)

    def record_render(self, widget_id: str, duration_ms: float) -> None:
        samples = self._render_ms.setdefault(str(widget_id), deque(maxlen=60))
        samples.append(max(0.0, float(duration_ms)))

    def _prune(self, now: float) -> None:
        while self._session_times and now - self._session_times[0] > self.window_s:
            self._session_times.popleft()

    def telemetry_hz(self, now: float | None = None) -> float:
        stamp = time.monotonic() if now is None else float(now)
        self._prune(stamp)
        if len(self._session_times) < 2:
            return 0.0
        span = self._session_times[-1] - self._session_times[0]
        return (len(self._session_times) - 1) / span if span > 0 else 0.0

    def average_render_ms(self, widget_id: str) -> float:
        samples = self._render_ms.get(str(widget_id))
        return sum(samples) / len(samples) if samples else 0.0

    def summary(self, now: float | None = None) -> str:
        slowest = ""
        if self._render_ms:
            widget_id = max(self._render_ms, key=self.average_render_ms)
            slowest = (
                f" · mais pesado: {widget_id} "
                f"{self.average_render_ms(widget_id):.1f} ms"
            )
        return (
            f"Telemetria {self.telemetry_hz(now):.0f} Hz · "
            f"{self.frames} quadros{slowest}"
        )

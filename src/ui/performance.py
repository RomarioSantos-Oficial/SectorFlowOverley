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


def budget_scaled_interval(base_interval_s: float, fps_budget: object = 60) -> float:
    """Intervalo de um processo isolado/driver sob o orçamento de FPS.

    Os intervalos-base dos isolados (50–100 ms) já são mais lentos que o
    teto de qualquer orçamento (30 FPS = 33 ms), então aplicar só o teto
    de ``effective_interval`` tornava o FPS do menu um no-op para eles.
    Aqui o orçamento escala o intervalo em relação à referência de
    60 FPS: 30 FPS dobra o intervalo (metade das atualizações), 120 FPS
    corta pela metade, e 60 FPS — o padrão — não muda nada.
    """
    interval = max(0.0, float(base_interval_s))
    return interval * (60.0 / normalize_fps(fps_budget))


class UpdateGate:
    """Limitador de frequência por widget, não-consumível dentro do tick.

    O mesmo tick de sessão consulta ``due`` duas vezes para widgets que
    também são fonte URL (atualização local em
    ``_update_session_widgets`` e depois ``_update_url_sources``, com o
    mesmo ``now``). Se a primeira consulta consumisse o orçamento, a
    segunda sempre falharia e a fonte URL congelaria. Por isso chamadas
    repetidas com o mesmo ``now`` devolvem o mesmo resultado sem
    consumir de novo; só um ``now`` novo pode consumir.
    """

    def __init__(self) -> None:
        self._last_update: dict[str, float] = {}
        self._tick_result: dict[str, tuple[float, bool]] = {}

    def due(self, widget_id: str, now: float, interval_s: float) -> bool:
        stamp = float(now)
        cached = self._tick_result.get(widget_id)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        interval = max(0.0, float(interval_s))
        previous = self._last_update.get(widget_id)
        tolerance = min(0.005, interval * 0.10)
        result = previous is None or stamp - previous >= interval - tolerance
        if result:
            self._last_update[widget_id] = stamp
        self._tick_result[widget_id] = (stamp, result)
        return result

    def clear(self) -> None:
        self._last_update.clear()
        self._tick_result.clear()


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


def weather_should_update(
    *,
    enabled: bool,
    visible: bool,
    url_client_active: bool,
    edit_mode: bool,
) -> bool:
    """Clima atualiza igual aos outros widgets, inclusive em edicao.

    Antes o clima era o unico widget de sessao alimentado so quando
    visivel na tela local: publicado no compartilhamento de rede mas
    oculto/desligado localmente (tipico no modo editar), ele congelava
    na pagina URL/OBS enquanto radar/bateria/flags/mapa -- alimentados
    por estarem habilitados -- seguiam mudando. Agora vale o mesmo
    criterio dos demais: habilitado, visivel, com cliente de rede
    ativo ou em modo de edicao.
    """
    return bool(enabled or visible or url_client_active or edit_mode)

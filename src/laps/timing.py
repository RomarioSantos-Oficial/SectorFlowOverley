from __future__ import annotations

import math
from typing import Any


def resolve_live_lap_elapsed(
    time_into_lap_s: float,
    current_event_time_s: float,
    lap_start_event_time_s: float,
) -> float:
    """Resolve current lap time using a matching event-clock pair when available."""
    try:
        elapsed = float(time_into_lap_s)
        current_event = float(current_event_time_s)
        lap_start = float(lap_start_event_time_s)
    except (TypeError, ValueError, OverflowError):
        return 0.0

    if not math.isfinite(elapsed) or elapsed < 0.0:
        elapsed = 0.0
    if not math.isfinite(current_event) or not math.isfinite(lap_start):
        return elapsed

    event_elapsed = current_event - lap_start
    if event_elapsed > 0.0 and math.isfinite(event_elapsed):
        tolerance = max(0.75, event_elapsed * 0.04)
        if elapsed <= 0.0 or abs(elapsed - event_elapsed) > tolerance:
            return event_elapsed
    return elapsed


def _number(source: Any, name: str) -> float:
    try:
        value = float(getattr(source, name, 0.0) or 0.0)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return value if math.isfinite(value) else 0.0


def current_lap_elapsed_s(driver: Any, session: Any) -> float:
    """Tempo da volta atual pelo par de relógio da telemetria.

    Método do TinyPedal no LMU: ``mElapsedTime - mLapStartET`` da
    telemetria do veículo, sempre a mesma fonte ao gravar a volta de
    referência e ao comparar ao vivo. ``mTimeIntoLap`` do scoring é
    uma estimativa e o par do scoring (``mCurrentET`` menos o
    ``mLapStartET`` do scoring) pode divergir do par da telemetria;
    escolher entre eles por tolerância fazia o relógio trocar de
    origem no meio da volta (salto no delta e traço rejeitado ou
    deslocado). Sem o par da telemetria, cai para a resolução antiga.
    """
    live = getattr(driver, "live_scoring", None)
    live = live if isinstance(live, dict) else {}

    def live_or_field(name: str) -> float:
        try:
            value = float(live.get(name) or 0.0)
        except (TypeError, ValueError, OverflowError):
            value = 0.0
        if math.isfinite(value) and value > 0.0:
            return value
        return _number(driver, name)

    vehicle_elapsed = live_or_field("vehicle_elapsed_time_s")
    telemetry_start = live_or_field("telemetry_lap_start_event_time_s")
    if vehicle_elapsed > 0.0 and telemetry_start > 0.0:
        elapsed = vehicle_elapsed - telemetry_start
        if math.isfinite(elapsed) and elapsed >= 0.0:
            return elapsed

    raw_elapsed = live_or_field("time_into_lap_s")
    lap_start = live_or_field("lap_start_event_time_s")
    event_time = _number(session, "current_time_s") or _number(
        session, "current_event_time_s"
    )
    return resolve_live_lap_elapsed(raw_elapsed, event_time, lap_start)

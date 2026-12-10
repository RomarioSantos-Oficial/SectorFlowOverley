# SectorFlow is an open-source overlay application for racing simulation.
# Copyright (C) 2022-2026 SectorFlow developers
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.


"""Regra pura da célula de pit do Standings/Relative.

A célula mostra o tempo da parada e, se a pessoa ativar, a volta em
que a parada aconteceu (``V 10``), alternando entre os dois a cada
``alternate_seconds``. Tempo e volta da parada têm durações
independentes em voltas depois da saída do pit: no exemplo da Joana,
tempo por 2 voltas e volta da parada por 3 — alterna nas duas
primeiras e na terceira fica só a volta da parada.
"""

from __future__ import annotations

import math


def _clamp_seconds(value: object, default: float = 3.0) -> float:
    try:
        seconds = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if not math.isfinite(seconds):
        return default
    return max(0.5, min(30.0, seconds))


def _laps(value: object, default: int) -> int:
    try:
        return max(0, min(50, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def pit_cell_text(
    *,
    now: float,
    anchor: float | None,
    active_pit: bool,
    label: str,
    pit_time_s: float,
    stop_lap: int | None,
    exit_lap: int | None,
    completed_laps: int,
    show_stop_lap: bool,
    alternate_seconds: object = 3.0,
    pit_time_laps: object = 2,
    stop_lap_laps: object = 3,
) -> str:
    """Texto da célula de pit, ou ``""`` quando nada deve aparecer.

    ``label`` (GAR/DNF) tem prioridade, como sempre. Sem parada
    registrada, nenhum tempo/volta é inventado.
    """
    if label:
        return label
    if stop_lap is None and not active_pit:
        return ""

    if active_pit:
        time_visible = True
        stop_visible = bool(show_stop_lap and stop_lap)
    else:
        if exit_lap is None:
            return ""
        elapsed_laps = int(completed_laps) - int(exit_lap)
        if elapsed_laps < 0:
            return ""
        time_visible = elapsed_laps < _laps(pit_time_laps, 2)
        stop_visible = bool(
            show_stop_lap
            and stop_lap
            and elapsed_laps < _laps(stop_lap_laps, 3)
        )

    time_text = f"{max(0.0, float(pit_time_s or 0.0)):.0f} s"
    stop_text = f"V {int(stop_lap)}" if stop_lap else ""
    if time_visible and stop_visible:
        interval = _clamp_seconds(alternate_seconds)
        start = float(anchor) if anchor is not None else float(now)
        phase = int(max(0.0, float(now) - start) // interval) % 2
        return time_text if phase == 0 else stop_text
    if time_visible:
        return time_text
    if stop_visible:
        return stop_text
    return ""

# SectorFlow is an open-source overlay application for racing simulation.
# Copyright (C) 2022-2026 SectorFlow developers
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.


"""Regra pura da célula de pit do Standings/Relative.

Em corrida, a volta da parada e o tempo de pit aparecem juntos numa
célula grande dividida em duas partes coladas (``L33`` e ``1:11``):
a volta à esquerda ocupa 100% dos seus 40% com o fundo dela e o
tempo na frente ocupa 100% dos seus 60% com o fundo dele, sem
separador e sem margem de um ao redor do outro,
sem alternar. Em practice e
quali aparece apenas o tempo de pit.

Tempo e volta da parada continuam com durações independentes em
voltas depois da saída do pit. No exemplo anterior da Joana, tempo
por 2 voltas e volta da parada por 3: nas duas primeiras os dois
aparecem juntos e na terceira fica só a volta da parada. Se a volta
expirar antes, fica só o tempo.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


def _laps(value: object, default: int) -> int:
    try:
        return max(0, min(50, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def format_pit_time(pit_time_s: object) -> str:
    """Tempo de pit como ``m:ss`` (ou ``h:mm:ss``), sem inventar sinal."""

    try:
        seconds = float(pit_time_s)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        seconds = 0.0
    if not math.isfinite(seconds):
        seconds = 0.0
    total = int(round(max(0.0, seconds)))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


@dataclass(frozen=True)
class PitCellParts:
    """Partes desenháveis da célula, já separadas por significado."""

    label: str = ""
    stop_lap_text: str = ""
    pit_time_text: str = ""

    @property
    def text(self) -> str:
        if self.label:
            return self.label
        return " ".join(
            part
            for part in (self.stop_lap_text, self.pit_time_text)
            if part
        )

    def __bool__(self) -> bool:
        return bool(self.text)


def pit_cell_parts(
    *,
    active_pit: bool,
    label: str,
    pit_time_s: float,
    stop_lap: int | None,
    exit_lap: int | None,
    completed_laps: int,
    show_stop_lap: bool,
    is_race: bool = True,
    pit_time_laps: object = 2,
    stop_lap_laps: object = 3,
) -> PitCellParts:
    """Partes da célula de pit, vazias quando nada deve aparecer.

    ``label`` (GAR/DNF) tem prioridade, como sempre. Sem parada
    registrada, nenhum tempo/volta é inventado.
    """

    if label:
        return PitCellParts(label=label)
    if not active_pit and exit_lap is None:
        return PitCellParts()

    # A volta da parada é só de corrida: em practice/quali a célula
    # mostra apenas o tempo de pit, mesmo com a opção ligada.
    stop_allowed = bool(is_race and show_stop_lap and stop_lap)
    if active_pit:
        time_visible = True
        stop_visible = stop_allowed
    else:
        elapsed_laps = int(completed_laps) - int(exit_lap)  # type: ignore[arg-type]
        if elapsed_laps < 0:
            return PitCellParts()
        time_visible = elapsed_laps < _laps(pit_time_laps, 2)
        stop_visible = bool(
            stop_allowed and elapsed_laps < _laps(stop_lap_laps, 3)
        )

    # Um digito ganha espaco ("L 6") para alinhar com "L33".
    stop_text = ""
    if stop_visible and stop_lap:
        lap_number = int(stop_lap)
        stop_text = f"L{lap_number}" if lap_number >= 10 else f"L {lap_number}"
    return PitCellParts(
        stop_lap_text=stop_text,
        pit_time_text=format_pit_time(pit_time_s) if time_visible else "",
    )


def pit_cell_text(**kwargs: object) -> str:
    """Texto completo da célula (``L33 1:11``, sem separador).

    Aceita e ignora os parâmetros antigos de alternância
    (``now``/``anchor``/``alternate_seconds``) para configurações e
    chamadores antigos não quebrarem: volta e tempo agora ficam
    juntos, sem alternar.
    """

    for legacy in ("now", "anchor", "alternate_seconds"):
        kwargs.pop(legacy, None)
    return pit_cell_parts(**kwargs).text  # type: ignore[arg-type]

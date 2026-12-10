"""Calculadora de estratégia de pit (lógica pura, testável).

Combina combustível, energia virtual e desgaste de pneu projetados para
sugerir em quantas voltas parar e quantas paradas faltam. Sem dados
suficientes retorna ``None`` nos campos, nunca chuta.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class PitStrategy:
    laps_until_pit: float | None
    limiting_factor: str
    stops_needed: int | None
    fuel_to_add_l: float | None


def _laps_available(amount: float | None, per_lap: float | None) -> float | None:
    if amount is None or per_lap is None or per_lap <= 0:
        return None
    return max(0.0, float(amount)) / float(per_lap)


def pit_strategy(
    *,
    fuel_l: float | None,
    fuel_per_lap_l: float | None,
    laps_remaining: float | None,
    energy_pct: float | None = None,
    energy_per_lap_pct: float | None = None,
    tyre_wear_pct: float | None = None,
    tyre_wear_per_lap_pct: float | None = None,
    tyre_limit_pct: float = 100.0,
    reserve_laps: float = 1.0,
    tank_capacity_l: float | None = None,
) -> PitStrategy:
    candidates: dict[str, float] = {}
    fuel_laps = _laps_available(fuel_l, fuel_per_lap_l)
    if fuel_laps is not None:
        candidates["combustível"] = fuel_laps
    energy_laps = _laps_available(energy_pct, energy_per_lap_pct)
    if energy_laps is not None:
        candidates["energia"] = energy_laps
    if (
        tyre_wear_pct is not None
        and tyre_wear_per_lap_pct is not None
        and tyre_wear_per_lap_pct > 0
    ):
        candidates["pneus"] = max(
            0.0, (float(tyre_limit_pct) - float(tyre_wear_pct))
        ) / float(tyre_wear_per_lap_pct)

    if not candidates:
        return PitStrategy(None, "", None, None)

    limiting = min(candidates, key=candidates.get)
    laps_until = max(0.0, candidates[limiting] - max(0.0, reserve_laps))

    stops = None
    fuel_to_add = None
    if laps_remaining is not None and fuel_per_lap_l:
        needed = float(fuel_per_lap_l) * (float(laps_remaining) + reserve_laps)
        fuel_to_add = max(0.0, needed - float(fuel_l or 0.0))
        stint = candidates[limiting]
        if stint > 0 and laps_remaining > laps_until:
            stops = max(1, math.ceil((float(laps_remaining) - laps_until) / stint))
        else:
            stops = 0
        if tank_capacity_l and fuel_to_add > tank_capacity_l:
            # Mais de um tanque: paradas adicionais pelo combustível.
            stops = max(stops or 0, math.ceil(fuel_to_add / tank_capacity_l))

    return PitStrategy(laps_until, limiting, stops, fuel_to_add)

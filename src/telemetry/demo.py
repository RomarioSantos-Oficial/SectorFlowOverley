"""Modo demonstração: telemetria falsa determinística, sem LMU.

Gera uma sessão plausível (grid multiclasse, tempos, clima) para montar o
layout sem abrir o jogo. A sessão é marcada com ``error="DEMO"`` e nome de
pista "DEMONSTRAÇÃO" para nunca ser confundida com dados reais.
"""
from __future__ import annotations

import math

from .models import DriverData, PlayerData, SessionData

_CARS = [
    ("Toyota #7", "Toyota GR010", "Hypercar", 205.4),
    ("Porsche #6", "Porsche 963", "Hypercar", 205.9),
    ("Ferrari #51", "Ferrari 499P", "Hypercar", 206.3),
    ("Oreca #22", "Oreca 07", "LMP2", 215.8),
    ("Oreca #48", "Oreca 07", "LMP2", 216.4),
    ("BMW #46", "BMW M4 GT3", "LMGT3", 228.1),
    ("Ferrari #54", "Ferrari 296 GT3", "LMGT3", 228.6),
    ("Porsche #92", "Porsche 911 GT3 R", "LMGT3", 229.0),
]


def demo_session(tick: int = 0) -> SessionData:
    """Sessão falsa no instante ``tick`` (0,1s por tick, determinística)."""
    elapsed = max(0, int(tick)) * 0.1
    lap = 18 + int(elapsed // 210)
    drivers: list[DriverData] = []
    for index, (name, model, vehicle_class, pace) in enumerate(_CARS):
        gap = index * 1.7 + math.sin(elapsed / 9.0 + index) * 0.4
        drivers.append(
            DriverData(
                slot_id=index + 1,
                driver_name=name,
                vehicle_model=model,
                vehicle_class=vehicle_class,
                position=index + 1,
                laps=lap,
                best_lap_s=pace,
                last_lap_s=pace + 0.6 + (index % 3) * 0.2,
                estimated_lap_s=pace + 0.3,
            )
        )
    player = PlayerData()
    for attr, value in {
        "speed_kmh": 248.0 + math.sin(elapsed / 3.0) * 40.0,
        "rpm": 7200.0,
        "gear": 5,
        "throttle": 0.92,
        "brake": 0.0,
        "fuel_liters": max(4.0, 42.6 - elapsed * 0.02),
        "battery_fraction": 0.78,
        "virtual_energy": 0.82,
        "max_rpm": 9000.0,
        "lap": lap,
    }.items():
        if hasattr(player, attr):
            try:
                setattr(player, attr, value)
            except Exception:
                pass
    return SessionData(
        connected=True,
        track_name="DEMONSTRAÇÃO — Le Mans",
        player_name="Porsche #6",
        session=10,
        current_time_s=elapsed,
        remaining_time_s=max(0.0, 3600.0 - elapsed),
        max_laps=40,
        track_length_m=13626.0,
        in_realtime=True,
        application_location=3,
        player_has_vehicle=True,
        player_synced=True,
        telemetry_paused=False,
        ambient_temp_c=24.0,
        track_temp_c=31.0,
        raining=0.0,
        player=player,
        drivers=drivers,
        error="DEMO",
    )


def needs_welcome(config: dict) -> bool:
    """Primeira abertura: sem marca de boas-vindas na configuração."""
    return not bool((config or {}).get("welcome_done"))

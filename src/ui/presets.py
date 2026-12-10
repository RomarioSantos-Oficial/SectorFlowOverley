"""Presets de layout: conjuntos de widgets + tema, sem apagar personalizações.

Aplicar um preset só liga/desliga widgets e troca o tema (que já preserva
cores manuais pela linha de base). Posições, tamanhos e cores do usuário
não são tocados.
"""
from __future__ import annotations

PRESETS: dict[str, dict] = {
    "treino": {
        "name": "Treino",
        "theme": "alto_contraste",
        "widgets": ["delta", "lap_timer", "tires", "driver_panel", "weather"],
    },
    "corrida": {
        "name": "Corrida",
        "theme": "alto_contraste",
        "widgets": [
            "standings", "relative", "delta", "radar", "flags",
            "fuel_time", "driver_panel", "map",
        ],
    },
    "streamer": {
        "name": "Streamer",
        "theme": "broadcast",
        "widgets": [
            "standings", "relative", "delta", "driver_panel",
            "weather", "flags", "url",
        ],
    },
    "minimalista": {
        "name": "Minimalista",
        "theme": "minimalista",
        "widgets": ["delta", "relative", "flags"],
    },
}

ALL_WIDGET_IDS = (
    "standings", "relative", "delta", "map", "driver_panel", "battery",
    "fuel_time", "lap_timer", "tires", "damage", "url", "weather",
    "flags", "radar",
)


def preset_items() -> list[tuple[str, str]]:
    return [(preset_id, str(p["name"])) for preset_id, p in PRESETS.items()]


def preset_widget_states(preset_id: str) -> dict[str, bool]:
    preset = PRESETS.get(str(preset_id))
    if preset is None:
        return {}
    enabled = set(preset["widgets"])
    return {widget_id: widget_id in enabled for widget_id in ALL_WIDGET_IDS}


def preset_theme(preset_id: str) -> str:
    preset = PRESETS.get(str(preset_id))
    return str(preset["theme"]) if preset else ""

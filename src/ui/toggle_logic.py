"""Lógica pura da chavinha animada verde/amarelo (sem Qt).

Regra da Joana: interruptor que desliza com animação suave —
ativado para um lado em verde, desativado para o outro em amarelo.
"""
from __future__ import annotations

# Verde = ativado, amarelo = desativado (cores semânticas do programa).
TOGGLE_ON_COLOR = "#2EE6A8"
TOGGLE_OFF_COLOR = "#FFD21F"
TOGGLE_ANIMATION_MS = 180
TRACK_WIDTH = 42
TRACK_HEIGHT = 22
KNOB_DIAMETER = 18
KNOB_MARGIN = 2


def target_position(checked: bool) -> float:
    """Posição do botão deslizante: 1.0 ativado, 0.0 desativado."""
    return 1.0 if checked else 0.0


def clamp_position(position: float) -> float:
    return max(0.0, min(1.0, float(position)))


def knob_x(position: float, track_width: float = TRACK_WIDTH) -> float:
    """X do botão dentro da trilha para uma posição 0..1."""
    travel = track_width - KNOB_DIAMETER - 2 * KNOB_MARGIN
    return KNOB_MARGIN + clamp_position(position) * travel


def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def track_color(position: float) -> str:
    """Cor da trilha interpolada amarelo→verde conforme o deslize."""
    pos = clamp_position(position)
    off, on = _rgb(TOGGLE_OFF_COLOR), _rgb(TOGGLE_ON_COLOR)
    mixed = tuple(round(off[i] + (on[i] - off[i]) * pos) for i in range(3))
    return "#{:02X}{:02X}{:02X}".format(*mixed)

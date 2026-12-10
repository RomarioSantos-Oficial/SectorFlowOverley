from __future__ import annotations

import math
from typing import Any, Sequence


def tc_highlight_enabled(config: Any) -> bool:
    """Destaque amarelo do TC no histórico de pedais (ligado por padrão)."""
    if not isinstance(config, dict):
        return True
    return bool(config.get("graph_tc_highlight", True))


def graph_plot_rect(
    left: float,
    top: float,
    width: float,
    height: float,
    line_width: float,
) -> tuple[float, float, float, float]:
    """Área útil do gráfico com margem interna para a linha não cortar.

    A curva em 100% ficava exatamente na borda superior e a em 0% na
    inferior; com a espessura da linha (e o recorte do gráfico),
    metade dela sumia — parecia que a linha tinha desaparecido no
    pedal todo pressionado ou solto. A margem vertical comporta a
    linha inteira mais o realce suave; a horizontal comporta as
    pontas arredondadas. Retorna (left, top, width, height) da área
    onde 0% é a base e 100% é o topo.
    """
    try:
        width_value = max(0.0, float(width))
        height_value = max(0.0, float(height))
        stroke = float(line_width)
    except (TypeError, ValueError, OverflowError):
        return float(left), float(top), 0.0, 0.0
    if not math.isfinite(stroke) or stroke <= 0.0:
        stroke = 1.0
    # Realce (glow) tem 2,4x a espessura; margem de 1,2x cobre a
    # linha e o realce sem encolher demais a escala.
    pad_y = min(height_value * 0.25, max(3.0, stroke * 1.2 + 1.0))
    pad_x = min(width_value * 0.25, max(2.0, stroke * 0.75 + 1.0))
    return (
        float(left) + pad_x,
        float(top) + pad_y,
        max(0.0, width_value - pad_x * 2.0),
        max(0.0, height_value - pad_y * 2.0),
    )


def graph_point(
    plot: tuple[float, float, float, float],
    x_ratio: float,
    value: float,
) -> tuple[float, float]:
    """Ponto da curva: 0% na base da área útil, 100% no topo dela."""
    left, top, width, height = plot
    try:
        x = max(0.0, min(1.0, float(x_ratio)))
        y_value = max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError, OverflowError):
        x, y_value = 0.0, 0.0
    return (left + width * x, top + height * (1.0 - y_value))


def _sample_value(raw: Any) -> float:
    if isinstance(raw, (tuple, list)) and len(raw) >= 2:
        raw = raw[1]
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return max(0.0, min(1.0, value)) if math.isfinite(value) else 0.0


def tc_segment_indexes(
    values: Sequence[Any],
    tc_active: Sequence[Any],
    pressed_threshold: float = 0.02,
) -> list[tuple[int, int]]:
    """Segmentos (i, i+1) da linha do pedal para pintar de amarelo.

    Um segmento é do TC quando o controle de tração estava atuando
    numa das pontas e aquele pedal estava pressionado nela — o
    histórico guarda por amostra se o TC estava ativo, então o
    trecho amarelo fica no lugar certo mesmo depois que ele desliga.
    Pedal solto não ganha destaque: TC atuando sem o pedal
    pressionado não é trecho daquela linha.
    """
    if len(values) < 2 or len(tc_active) != len(values):
        return []
    segments: list[tuple[int, int]] = []
    for index in range(len(values) - 1):
        for endpoint in (index, index + 1):
            if bool(tc_active[endpoint]) and (
                _sample_value(values[endpoint]) > pressed_threshold
            ):
                segments.append((index, index + 1))
                break
    return segments

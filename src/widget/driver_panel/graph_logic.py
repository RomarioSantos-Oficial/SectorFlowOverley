from __future__ import annotations

import math
from typing import Any, Sequence


def _highlight_enabled(config: Any, key: str) -> bool:
    if not isinstance(config, dict):
        return True
    value = config.get(key, True)
    if isinstance(value, str):
        return value.strip().casefold() not in {
            "false", "0", "no", "nao", "não", "off", "",
        }
    return bool(value)


def tc_highlight_enabled(config: Any) -> bool:
    """Destaque amarelo do TC no histórico de pedais (ligado por padrão)."""
    return _highlight_enabled(config, "graph_tc_highlight")


def abs_highlight_enabled(config: Any) -> bool:
    """Destaque do ABS na linha do freio (ligado por padrão)."""
    return _highlight_enabled(config, "graph_abs_highlight")


# O trecho com TC/ABS atuando é desenhado mais grosso que as outras
# linhas do histórico, para ser lido de relance sem depender só da cor.
HIGHLIGHT_WIDTH_FACTOR = 1.9
HIGHLIGHT_MIN_EXTRA_PX = 2.0


def stable_line_width(line_width: float, step: float = 0.5) -> float:
    """Espessura quantizada em degraus de 0,5 px.

    A largura era proporcional a escala responsiva recalculada a cada
    quadro; qualquer tremida de escala/tamanho mudava a espessura em
    fracoes de pixel e, com antialiasing, o trecho TC/ABS parecia
    piscar/variar de grossura entre quadros. Quantizar mantem a
    espessura constante ate a escala mudar de verdade.
    """
    try:
        width = float(line_width)
    except (TypeError, ValueError, OverflowError):
        width = 1.0
    if not math.isfinite(width) or width <= 0.0:
        width = 1.0
    return max(step, round(width / step) * step)


def highlight_line_width(line_width: float) -> float:
    """Espessura do trecho destacado: maior que a linha e estavel."""
    width = stable_line_width(line_width)
    raw = max(width * HIGHLIGHT_WIDTH_FACTOR, width + HIGHLIGHT_MIN_EXTRA_PX)
    # Arredonda para cima no degrau: nunca abaixo do minimo prometido.
    return math.ceil(raw / 0.5) * 0.5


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


def active_segment_indexes(
    values: Sequence[Any],
    active: Sequence[Any],
    pressed_threshold: float = 0.02,
) -> list[tuple[int, int]]:
    """Segmentos (i, i+1) da linha do pedal para destacar (TC/ABS).

    Um segmento é do sistema quando ele estava atuando numa das
    pontas e aquele pedal estava pressionado nela — o histórico
    guarda por amostra se estava ativo, então o trecho destacado
    fica no lugar certo mesmo depois que ele desliga. Pedal solto
    não ganha destaque: sistema atuando sem o pedal pressionado não
    é trecho daquela linha.
    """
    if len(values) < 2 or len(active) != len(values):
        return []
    # Deterministico: mesma amostra gravada = mesmo segmento em todo
    # redesenho. O debounce acontece na captura (HighlightDebouncer),
    # nunca retroativamente sobre o historico ja desenhado — senao
    # amostra nova mudava segmento antigo e a linha piscava.
    segments: list[tuple[int, int]] = []
    for index in range(len(values) - 1):
        for endpoint in (index, index + 1):
            if bool(active[endpoint]) and (
                _sample_value(values[endpoint]) > pressed_threshold
            ):
                segments.append((index, index + 1))
                break
    return segments


# Nome histórico (trecho amarelo do TC).
tc_segment_indexes = active_segment_indexes


class HighlightDebouncer:
    """Debounce causal do estado TC/ABS, aplicado na captura.

    Liga na hora em que o sistema atua e segura ligado por
    ``hold_samples`` amostras apos o ultimo sinal ativo (hangover):
    oscilacao rapida do sinal vira um trecho continuo, sem piscar.
    Como o valor gravado no historico nunca e reescrito, segmento
    antigo nao muda de aparencia quando amostra nova chega — o
    desenho do historico e deterministico.
    """

    def __init__(self, hold_samples: int = 4) -> None:
        self.hold_samples = max(0, int(hold_samples))
        self._hold_left = 0
        self.state = False

    def reset(self) -> None:
        self._hold_left = 0
        self.state = False

    def feed(self, active: Any) -> bool:
        if bool(active):
            self._hold_left = self.hold_samples
            self.state = True
        elif self._hold_left > 0:
            self._hold_left -= 1
            self.state = True
        else:
            self.state = False
        return self.state


# O grafico exibe no maximo 6000 pontos decimados; guardar 432 mil
# amostras (Sessao a 120 Hz) custava >100 MB e copias integrais por
# amostra sem mudar um pixel. O teto mantem a cobertura temporal
# inteira reduzindo a densidade de amostragem nos intervalos longos.
MAX_HISTORY_SAMPLES = 12000


def history_plan(seconds: float, sample_rate_hz: float) -> tuple[int, float]:
    """(maxlen, intervalo_s) cobrindo `seconds` com teto de amostras."""
    rate = min(120.0, max(1.0, float(sample_rate_hz or 60)))
    duration = max(1.0, float(seconds or 10))
    size = max(30, min(MAX_HISTORY_SAMPLES, int(rate * duration)))
    interval = max(1.0 / rate, duration / size)
    return size, interval

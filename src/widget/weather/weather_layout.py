"""Layout unificado do widget de clima (puro, testável sem Qt).

Pedido da Joana: um painel único contínuo atrás de todos os blocos
(atual, previsão e indicadores), blocos mais próximos uns dos outros
e alinhados em grade — em vez de cada bloco com seu fundo cinza solto
e espaçado. As cores atuais são mantidas pelo widget; aqui só moram
as medidas de espaçamento/respiro.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Mapping

# Cinza-azulado dos blocos do clima (screenshot da Joana): e a cor
# principal/geral do painel unificado.
DEFAULT_WEATHER_PANEL_COLOR = "#556270"

_FALSE_WORDS = {"false", "0", "no", "nao", "não", "off", ""}
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")


def weather_background_enabled(config: Mapping[str, Any]) -> bool:
    """Pano de fundo ligado? Aceita bool e texto salvo ("false" etc.).

    Ligado por padrao. Desligado significa SEM fundo nenhum: nem o
    painel unico, nem fundo nos blocos/rotulos/icones individuais.
    """
    raw = config.get("show_background", True)
    if isinstance(raw, str):
        return raw.strip().casefold() not in _FALSE_WORDS
    if raw is None:
        return True
    return bool(raw)


def weather_panel_color(
    colors: Mapping[str, Any],
    fallback: str = DEFAULT_WEATHER_PANEL_COLOR,
) -> str:
    """Cor principal do painel unico: a cor do fundo dos blocos.

    ``colors.background`` e a cor que o editor chama de fundo dos
    blocos e que a Joana quer como cor geral do conjunto; ``panel``
    e legado. Sem cor valida, usa o cinza-azulado padrao.
    """
    for key in ("background", "panel"):
        value = colors.get(key)
        if isinstance(value, str) and _HEX_COLOR.match(value.strip()):
            return value.strip()
    return fallback


@dataclass(frozen=True, slots=True)
class WeatherLayoutMetrics:
    """Medidas do conjunto unificado, já escaladas."""

    gap: int          # espaço entre blocos vizinhos
    padding: int      # respiro interno do painel único
    card_padding: int  # respiro dentro de cada célula da previsão
    current_spacing: int  # espaço entre ícone/temperatura atuais


def unified_weather_layout(
    scale: float,
    bar_gap: float = 4.0,
) -> WeatherLayoutMetrics:
    """Espaçamentos pequenos e consistentes para o painel único.

    ``bar_gap`` continua respeitado como teto: quem configurou um gap
    menor mantém o menor; gap grande é limitado para os blocos não
    voltarem a ficar soltos e separados.
    """
    try:
        s = float(scale)
    except (TypeError, ValueError, OverflowError):
        s = 1.0
    if not math.isfinite(s) or s <= 0.0:
        s = 1.0
    try:
        configured = float(bar_gap)
    except (TypeError, ValueError, OverflowError):
        configured = 4.0
    if not math.isfinite(configured) or configured < 0.0:
        configured = 4.0
    gap = max(1, round(min(configured, 3.0) * s))
    return WeatherLayoutMetrics(
        gap=gap,
        padding=max(4, round(8 * s)),
        card_padding=max(1, round(2 * s)),
        current_spacing=max(4, round(8 * s)),
    )

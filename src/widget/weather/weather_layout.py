"""Layout unificado do widget de clima (puro, testável sem Qt).

Pedido da Joana: um painel único contínuo atrás de todos os blocos
(atual, previsão e indicadores), blocos mais próximos uns dos outros
e alinhados em grade — em vez de cada bloco com seu fundo cinza solto
e espaçado. As cores atuais são mantidas pelo widget; aqui só moram
as medidas de espaçamento/respiro.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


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

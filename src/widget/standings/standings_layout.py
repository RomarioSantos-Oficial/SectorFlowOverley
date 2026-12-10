# SectorFlow is an open-source overlay application for racing simulation.
# Copyright (C) 2022-2026 SectorFlow developers
#
# This file is part of SectorFlow.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Lógica pura de largura das colunas do Standings/Relative (sem Qt).

Garantia de nenhum dado cortado ao redimensionar:

1. Com largura de sobra, o excedente vai para o nome do piloto.
2. Faltando largura, as colunas encolhem por prioridade: primeiro o
   nome do piloto (que trunca com reticências no desenho), depois as
   colunas de imagem (bandeira, badge, marca, pneu). Colunas numéricas
   (posição, tempos, gaps, energia...) nunca ficam abaixo da largura
   medida do conteúdo — número cortado é pior que nome truncado.
3. Se nem os mínimos couberem (painel extremamente compacto), todas as
   colunas e a fonte encolhem proporcionalmente pelo mesmo fator
   (``layout_factor``), sem recorte independente de nenhuma célula.

A largura mínima do painel é calculada pelo conteúdo das colunas
visíveis (soma dos mínimos), não um número fixo.
"""

from __future__ import annotations

import math
from typing import Sequence

# (chave, largura preferida, largura mínima) na escala 1.0 do widget.
ColumnSpec = tuple[str, float, float]

# Ordem de encolhimento: menor número cede espaço primeiro. Colunas fora
# da tabela são numéricas e só encolhem no modo proporcional (fator).
SHRINK_PRIORITY: dict[str, int] = {
    "driver": 0,
    "brand": 1,
    "badge": 1,
    "flag": 1,
    "tyre": 1,
}


def _clean_specs(specs: Sequence[ColumnSpec]) -> list[ColumnSpec]:
    cleaned: list[ColumnSpec] = []
    for key, preferred, minimum in specs:
        preferred = max(1.0, float(preferred))
        minimum = max(1.0, min(preferred, float(minimum)))
        cleaned.append((str(key), preferred, minimum))
    return cleaned


def allocate_column_widths(
    specs: Sequence[ColumnSpec],
    usable_width: float,
) -> tuple[list[float], float]:
    """Larguras finais das colunas e fator proporcional da fonte.

    ``specs`` e ``usable_width`` já estão na mesma escala (o widget
    multiplica as larguras pela escala interna antes de chamar).
    Retorna ``(larguras, fator)``: fator 1.0 quando os mínimos couberam
    (fonte no tamanho configurado); abaixo de 1.0, a fonte deve ser
    multiplicada pelo fator para acompanhar as colunas.
    """
    columns = _clean_specs(specs)
    if not columns:
        return [], 1.0
    usable = max(1.0, float(usable_width))
    preferred_total = sum(preferred for _k, preferred, _m in columns)
    minimum_total = sum(minimum for _k, _p, minimum in columns)

    if usable >= preferred_total:
        widths = [preferred for _k, preferred, _m in columns]
        extra = usable - preferred_total
        driver_index = next(
            (i for i, (key, _p, _m) in enumerate(columns) if key == "driver"),
            len(columns) - 1,
        )
        widths[driver_index] += extra
        return widths, 1.0

    if usable < minimum_total:
        factor = usable / minimum_total
        return [minimum * factor for _k, _p, minimum in columns], factor

    widths = [preferred for _k, preferred, _m in columns]
    shrink_needed = preferred_total - usable
    # Cede por prioridade: nome inteiro até o mínimo antes de tocar nas
    # imagens; numéricas (sem prioridade) nunca cedem neste ramo.
    tiers = sorted({SHRINK_PRIORITY[key] for key, _p, _m in columns
                    if key in SHRINK_PRIORITY})
    for tier in tiers:
        if shrink_needed <= 0.0:
            break
        indexes = [
            i for i, (key, _p, _m) in enumerate(columns)
            if SHRINK_PRIORITY.get(key) == tier
        ]
        capacities = [widths[i] - columns[i][2] for i in indexes]
        capacity_total = sum(capacities)
        if capacity_total <= 0.0:
            continue
        taken = min(shrink_needed, capacity_total)
        for index, capacity in zip(indexes, capacities):
            widths[index] -= taken * capacity / capacity_total
        shrink_needed -= taken
    if shrink_needed > 0.0:
        # Sem capacidade nas colunas flexíveis (configuração incomum):
        # cai no proporcional para nunca estourar a largura disponível.
        factor = usable / sum(widths)
        return [width * factor for width in widths], factor
    return widths, 1.0


def minimum_content_width(specs: Sequence[ColumnSpec]) -> float:
    """Soma dos mínimos: menor largura sem cortar nenhum dado."""
    return sum(minimum for _k, _p, minimum in _clean_specs(specs))


def preferred_content_width(specs: Sequence[ColumnSpec]) -> float:
    """Soma das larguras preferidas (layout completo, nome inteiro)."""
    return sum(preferred for _k, preferred, _m in _clean_specs(specs))


def minimum_panel_width(
    specs: Sequence[ColumnSpec],
    *,
    scale: float = 1.0,
    margin: float = 0.0,
    reserve: float = 0.0,
    floor: float = 320.0,
) -> int:
    """Largura mínima do painel calculada pelo conteúdo visível.

    ``margin`` é a margem de um lado (já escalada); ``reserve`` é a
    coluna externa de avisos (popup de penalidade), quando presente.
    """
    factor = max(0.05, float(scale)) if math.isfinite(float(scale)) else 1.0
    content = minimum_content_width(specs) * factor
    total = content + 2.0 * max(0.0, float(margin)) + max(0.0, float(reserve)) + 2.0
    return max(int(floor), round(total))


def proportional_widths(
    needs: Sequence[float],
    available: float,
    *,
    gap: float = 0.0,
) -> list[float]:
    """Divide ``available`` proporcionalmente à largura que cada bloco pede.

    Usado no cabeçalho de classe (classe/contagem/volta): blocos iguais
    cortavam o nome da classe em painel estreito e desperdiçavam espaço
    nos demais. Proporcional à necessidade, nenhum bloco sobrepõe o
    vizinho e a fonte uniforme é reduzida pelo chamador até caber.
    """
    values = [max(1.0, float(need)) for need in needs]
    if not values:
        return []
    usable = max(float(len(values)), float(available) - gap * (len(values) - 1))
    total = sum(values)
    widths = [usable * value / total for value in values]
    # Ajuste de arredondamento: a soma fecha exatamente no disponível.
    widths[-1] += usable - sum(widths)
    return widths

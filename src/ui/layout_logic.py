"""Regras puras de responsividade do menu (testáveis sem Qt)."""
from __future__ import annotations


def columns_for_width(
    width: int,
    min_card_width: int = 232,
    spacing: int = 10,
    max_columns: int = 4,
) -> int:
    """Colunas da grade de widgets para uma largura útil.

    Janela larga: 4 cartões por fileira (Corrida, com 7 overlays,
    fica 4 + 3). Conforme a largura útil cai (janela menor ou escala
    do Windows maior), reduz para 3, 2 e 1 sem apertar nome, estado,
    toggle nem o botão Editar abaixo da largura mínima do cartão.
    """
    if width <= 0:
        return 1
    fit = (width + spacing) // (min_card_width + spacing)
    return max(1, min(max_columns, fit))

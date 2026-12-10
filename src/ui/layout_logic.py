"""Regras puras de responsividade do menu (testáveis sem Qt)."""
from __future__ import annotations


def columns_for_width(width: int, min_card_width: int = 340) -> int:
    """Colunas da grade de widgets para uma largura útil."""
    if width < min_card_width * 2 + 24:
        return 1
    return 2

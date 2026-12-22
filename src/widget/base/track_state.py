"""Estado da pista: classificacao unica de standings, relative e delta.

Fonte unica para os widgets nao divergirem: antes cada um tinha os
seus limiares sobre os mesmos dados do LMU (``raining`` e
``avg_path_wetness``) -- o standings virava "Wet" com 22% de agua na
trajetoria e o delta so com 28%, entao os dois mostravam Wet e DAMP
ao mesmo tempo na mesma sessao (print da Joana, 2026-12-22).

Os limiares sao os que o standings ja usava, que e a referencia: os
outros widgets passam a concordar com ele, sem tocar nas fontes de
dados. O Weather nao classifica Dry/Damp/Wet: mostra chuva e agua em
% com limiar de aviso editavel no editor dele.
"""

from __future__ import annotations

from typing import Any

# Chuva instantanea (0..1) e agua acumulada na trajetoria (0..1).
WET_RAIN = 0.25
WET_WETNESS = 0.22
DAMP_RAIN = 0.02
DAMP_WETNESS = 0.035


def _float(obj: Any, name: str) -> float:
    try:
        return float(getattr(obj, name, 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def track_state(session: Any) -> str:
    """Dry, Damp ou Wet, igual em todo widget que mostrar a pista."""
    rain = _float(session, "raining")
    wet = _float(session, "avg_path_wetness")
    if rain >= WET_RAIN or wet >= WET_WETNESS:
        return "Wet"
    if rain >= DAMP_RAIN or wet >= DAMP_WETNESS:
        return "Damp"
    return "Dry"

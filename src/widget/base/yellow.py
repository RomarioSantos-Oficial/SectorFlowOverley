"""Bandeira amarela: regra unica de standings, flags e mapa.

Fonte unica para os tres widgets nao divergirem: o standings sempre
identificou a amarela melhor que o Flags porque tinha o fallback do
TinyPedal (carro muito lento fora do pit/garagem e o causador), que o
Flags nao tinha -- alem de janela e limiar mais estreitos no Flags,
que perdiam casos dentro das regras da amarela.

- ``yellow_marked``: o LMU marcou o carro (``under_yellow``/``flag``
  1 ou 2). Marcado significa estar na ZONA da amarela, nao ser o
  causador (todos reduzem na zona).
- ``is_yellow_causer``: carro em ritmo de perigo (abaixo de
  28,8 km/h, fora de pit/garagem, sessao em andamento, nao
  terminou), marcado ou nao. Em FCY (fase 6) todos reduzem, entao o
  causador precisa tambem estar marcado.
- ``standings_under_yellow``: marcado OU causador -- exatamente o
  criterio que o standings ja usava.
"""

from __future__ import annotations

from typing import Any

SLOW_CAUSER_KMH = 28.8


def _int(obj: Any, name: str) -> int:
    try:
        return int(getattr(obj, name, 0) or 0)
    except (TypeError, ValueError):
        return 0


def _float(obj: Any, name: str) -> float:
    try:
        return float(getattr(obj, name, 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def yellow_marked(driver: Any) -> bool:
    return bool(getattr(driver, "under_yellow", False)) or _int(
        driver, "flag"
    ) in {1, 2}


def _slow_hazard(driver: Any, session: Any) -> bool:
    """Fallback do TinyPedal usado pelo standings, sem excecao."""
    return (
        _int(session, "game_phase") >= 5
        and _int(driver, "finish_status") == 0
        and not bool(getattr(driver, "in_pits", False))
        and not bool(getattr(driver, "pitting", False))
        and not bool(getattr(driver, "in_garage", False))
        and _float(driver, "speed_kmh") < SLOW_CAUSER_KMH
    )


def is_yellow_causer(driver: Any, session: Any) -> bool:
    if not _slow_hazard(driver, session):
        return False
    # Em FCY todos reduzem: sem marca individual nao da para apontar
    # o causador, entao a fila inteira nao vira "causadora".
    if _int(session, "game_phase") == 6 and not yellow_marked(driver):
        return False
    return True


def standings_under_yellow(driver: Any, session: Any) -> bool:
    return yellow_marked(driver) or _slow_hazard(driver, session)

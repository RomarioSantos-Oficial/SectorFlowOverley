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

# Janela da amarela definida pela Joana: o causador so aparece
# (radar do Flags e bolinha amarela no mapa) se estiver entre
# 2 s atras e 10 s a frente do jogador.
YELLOW_WINDOW_BEHIND_S = 2.0
YELLOW_WINDOW_AHEAD_S = 10.0
# Velocidade de referencia minima para converter distancia em
# tempo quando o jogador esta parado/muito lento (evita janela
# infinita): 36 km/h.
_MIN_REFERENCE_SPEED_MS = 10.0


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


def signed_time_gap_s(session: Any, player: Any, driver: Any) -> float:
    """Tempo assinado do carro em relacao ao jogador, em segundos.

    Positivo = a frente do jogador (tempo para o jogador chegar
    nele na velocidade atual); negativo = atras (tempo desde que o
    jogador passou por aquele ponto). Distancia ao longo da pista
    com volta circular, igual ao gap usado pelo Flags.
    """
    gap_m = _float(driver, "lap_distance_m") - _float(
        player, "lap_distance_m"
    )
    track_length = max(0.0, _float(session, "track_length_m"))
    if track_length > 100.0:
        half = track_length / 2.0
        gap_m = (gap_m + half) % track_length - half
    reference_ms = max(
        _float(player, "speed_kmh") / 3.6, _MIN_REFERENCE_SPEED_MS
    )
    return gap_m / reference_ms


def yellow_causer_in_window(
    driver: Any, session: Any, player: Any
) -> bool:
    """Causador da amarela dentro da janela -2 s a +10 s."""
    if player is None or not is_yellow_causer(driver, session):
        return False
    gap_s = signed_time_gap_s(session, player, driver)
    return -YELLOW_WINDOW_BEHIND_S <= gap_s <= YELLOW_WINDOW_AHEAD_S

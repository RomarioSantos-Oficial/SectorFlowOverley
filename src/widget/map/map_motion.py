#  SectorFlow is an open-source overlay application for racing simulation.
#  Copyright (C) 2022-2026 SectorFlow developers
#  Based on TinyPedal - Copyright (C) 2022-2026 TinyPedal developers
#
#  This file is part of SectorFlow.
#
#  This program is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.

"""Lógica pura de movimento e redesenho do mapa (sem Qt, testável).

Concentra o que antes vivia espalhado no ``paintEvent`` do widget:

* interpolação entre amostras de telemetria com clamp de progresso e
  detecção de teleporte/pit (salto grande não desliza pelo mapa);
* limite de FPS próprio do mapa e decisão de redesenho (sem redesenhar
  quando nada se moveu além de um epsilon);
* chave de invalidação da camada estática (fundo + cabeçalho + traçado
  renderizados num pixmap e reusados entre quadros);
* escolha do emblema do líder: o padrão é vetorial, desenhado em código;
  os emojis legados salvos em configs antigas (👑/🏆) viram o emblema
  vetorial em vez de depender da fonte de emoji do sistema.
"""

from __future__ import annotations

import hashlib
import json
import math
from bisect import bisect_left
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from src.widget.base.classes import canonical_class
from src.widget.base.config_defaults import config_bool

# Opções do editor; 30 FPS é o padrão seguro: a telemetria do mapa chega
# a ~20 Hz, então 30 quadros interpolados já são suaves e custam metade
# da rasterização dos 60 FPS fixos anteriores.
MAP_FPS_OPTIONS = (15, 20, 30, 60)
DEFAULT_MAP_FPS = 30

# Velocidade máxima plausível de um carro (m/s) para decidir se um salto
# entre amostras é movimento ou teleporte (pit, garagem, reset, troca de
# sessão). A margem absorve jitter da memória compartilhada.
MAX_PLAUSIBLE_SPEED_MPS = 120.0
TELEPORT_MARGIN_M = 40.0

# Emojis que eram o padrão antigo dos emblemas de líder. Configs salvas
# os contêm; tratá-los como "sem símbolo personalizado" troca o emoji
# pelo emblema vetorial sem apagar uma escolha real do usuário.
LEGACY_LEADER_TEXTS = frozenset({"👑", "🏆"})


def normalize_map_fps(value: object) -> int:
    try:
        fps = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_MAP_FPS
    return fps if fps in MAP_FPS_OPTIONS else DEFAULT_MAP_FPS


def wrapped_distance_delta(
    start_m: float,
    target_m: float,
    track_length_m: float,
) -> float:
    """Delta de distância na volta, com wrap na linha de chegada."""
    delta = float(target_m) - float(start_m)
    length = max(0.0, float(track_length_m or 0.0))
    if length > 0.0:
        if delta < -length * 0.5:
            delta += length
        elif delta > length * 0.5:
            delta -= length
    return delta


def is_teleport(
    start: tuple[float, float, float],
    target: tuple[float, float, float],
    interval_s: float,
    track_length_m: float = 0.0,
) -> bool:
    """True se o salto entre amostras não pode ser movimento real.

    ``start``/``target`` são (world_x, world_z, lap_distance_m). Um
    teleporte para o pit/garagem ou um reset move o carro centenas de
    metros entre duas amostras; interpolar isso faria o marcador
    deslizar pelo circuito. Nesses casos o marcador salta direto.
    """
    interval = max(0.0, float(interval_s or 0.0))
    limit = MAX_PLAUSIBLE_SPEED_MPS * interval + TELEPORT_MARGIN_M
    world_jump = math.hypot(target[0] - start[0], target[1] - start[1])
    if world_jump > limit:
        return True
    distance_jump = abs(
        wrapped_distance_delta(start[2], target[2], track_length_m)
    )
    return distance_jump > limit


def interpolate_position(
    start: tuple[float, float, float],
    target: tuple[float, float, float],
    progress: float,
    track_length_m: float = 0.0,
) -> tuple[float, float, float]:
    """Posição entre duas amostras; progresso clampado em [0, 1].

    Nunca extrapola além da amostra mais recente: inventar posição à
    frente da telemetria faria o marcador passar do carro real e voltar.
    """
    ratio = max(0.0, min(1.0, float(progress or 0.0)))
    if ratio <= 0.0:
        return start
    if ratio >= 1.0:
        return target
    delta = wrapped_distance_delta(start[2], target[2], track_length_m)
    distance = start[2] + delta * ratio
    length = max(0.0, float(track_length_m or 0.0))
    if length > 0.0:
        distance %= length
    return (
        start[0] + (target[0] - start[0]) * ratio,
        start[1] + (target[1] - start[1]) * ratio,
        distance,
    )


class RepaintGate:
    """Decide se um pedido de redesenho do mapa vira quadro agora.

    Regras: no máximo ``fps`` quadros por segundo; assinatura igual à do
    último quadro (nada se moveu além do epsilon embutido nela) não
    redesenha; pedido dentro da janela do FPS é adiado (``"defer"``),
    não descartado, para o estado final sempre aparecer.
    """

    def __init__(self, fps: object = DEFAULT_MAP_FPS) -> None:
        self._min_interval = 1.0 / normalize_map_fps(fps)
        self._last_paint_at: float | None = None
        self._last_signature: Any = None
        self._has_signature = False

    def set_fps(self, fps: object) -> None:
        self._min_interval = 1.0 / normalize_map_fps(fps)

    @property
    def min_interval_s(self) -> float:
        return self._min_interval

    def request(
        self,
        now: float,
        signature: Any = None,
        *,
        force: bool = False,
    ) -> str:
        """Retorna ``"paint"``, ``"defer"`` ou ``"skip"``."""
        if (
            not force
            and signature is not None
            and self._has_signature
            and signature == self._last_signature
        ):
            return "skip"
        if (
            not force
            and self._last_paint_at is not None
            and now - self._last_paint_at < self._min_interval
        ):
            return "defer"
        self._last_paint_at = float(now)
        if signature is not None:
            self._last_signature = signature
            self._has_signature = True
        return "paint"

    def defer_delay_s(self, now: float) -> float:
        if self._last_paint_at is None:
            return 0.0
        return max(0.0, self._min_interval - (now - self._last_paint_at))

    def invalidate(self) -> None:
        """Esquece assinatura/relógio (resize, troca de tema, reset)."""
        self._last_paint_at = None
        self._last_signature = None
        self._has_signature = False


def config_fingerprint(config: Mapping[str, Any] | None) -> str:
    """Hash estável da config que afeta o desenho (tema, cores, flags).

    Calculado só quando a config é aplicada, nunca por quadro. Chaves de
    geometria da janela (posição/tamanho na tela) ficam fora: mover o
    widget não muda o desenho interno.
    """
    cfg = dict(config or {})
    for volatile in ("position", "size", "monitor", "enabled"):
        cfg.pop(volatile, None)
    payload = json.dumps(cfg, sort_keys=True, default=str)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def static_layer_key(
    *,
    width: int,
    height: int,
    device_pixel_ratio: float,
    responsive_scale: float,
    edit_mode: bool,
    config_fingerprint_value: str,
    track_key: str,
    track_name: str,
    complete: bool,
    loaded_from_cache: bool,
    coverage_percent: int,
    points_id: int,
    points_count: int,
    sector_points_count: int,
) -> tuple[Any, ...]:
    """Chave da camada estática: muda só quando o desenho estático muda.

    Inclui tamanho/DPR (resize), fingerprint da config (tema, cores,
    larguras, flags de exibição) e identidade do traçado (pista nova,
    mapa concluído, cobertura do cabeçalho enquanto grava). Posições dos
    carros NÃO entram: eles são a camada dinâmica, desenhada por quadro.
    """
    return (
        int(width),
        int(height),
        round(float(device_pixel_ratio or 1.0), 3),
        round(float(responsive_scale or 1.0), 4),
        bool(edit_mode),
        str(config_fingerprint_value),
        str(track_key or ""),
        str(track_name or ""),
        bool(complete),
        bool(loaded_from_cache),
        int(coverage_percent),
        int(points_id),
        int(points_count),
        int(sector_points_count),
    )


def kept_point_indices(count: int, skip: int) -> list[int]:
    """Índices do traçado que viram vértices do path no nível de detalhe.

    Antes todos os pontos eram projetados para a tela e só depois a
    maioria era descartada; agora só os vértices mantidos são projetados.
    """
    total = max(0, int(count))
    if total == 0:
        return []
    step = max(1, int(skip))
    indices = list(range(0, total, step))
    if indices[-1] != total - 1:
        indices.append(total - 1)
    return indices


def nearest_index_by_distance(
    distances: Sequence[float],
    distance_m: float,
) -> int:
    """Índice do ponto mais perto de ``distance_m`` (busca binária).

    Substitui a varredura linear O(N) que rodava por linha de setor a
    cada quadro; ``distances`` já está ordenado (gravação monotônica).
    """
    if not distances:
        return 0
    index = bisect_left(distances, float(distance_m))
    if index <= 0:
        return 0
    if index >= len(distances):
        return len(distances) - 1
    before = distances[index - 1]
    after = distances[index]
    return index - 1 if distance_m - before <= after - distance_m else index


def leader_marker_kind(text: object, image: object) -> str:
    """``"image"``, ``"text"`` ou ``"vector"`` para o emblema do líder.

    Imagem personalizada vence; símbolo personalizado (diferente dos
    emojis legados padrão) é respeitado; o padrão é o emblema vetorial
    desenhado em código, sem depender de fonte de emoji.
    """
    if str(image or "").strip():
        return "image"
    symbol = str(text or "").strip()
    if symbol and symbol not in LEGACY_LEADER_TEXTS:
        return "text"
    return "vector"


def normalized_leader_text(text: object) -> str:
    """Texto do emblema a desenhar; legado/vazio vira "" (vetorial)."""
    symbol = str(text or "").strip()
    return "" if symbol in LEGACY_LEADER_TEXTS else symbol


@dataclass(frozen=True)
class MarkerColors:
    """Cores de um marcador do mapa, com significados separados.

    Regra única: preenchimento E contorno da bolinha são sempre a cor
    da categoria do carro (a mesma do standings), igual para todos os
    carros da mesma categoria. Nenhum estado recolore a bolinha:
    jogador ganha anel/mira próprios, líder ganha coroa, e diferença
    de volta, bandeira e pit viram indicadores pequenos e separados
    (``*_indicator``), sem tocar na cor da categoria.
    """

    fill: str
    outline: str
    number_color: str | None = None
    player_ring: str | None = None
    lap_indicator: str | None = None
    flag_indicator: str | None = None
    pit_indicator: str | None = None


def marker_colors(
    class_name: str,
    config: Mapping[str, Any] | None,
    *,
    is_player: bool = False,
    lap_difference: int = 0,
    in_pit: bool = False,
    flag: int = 0,
    under_yellow: bool = False,
    yellow_causer: bool = False,
    pit_exit_blue: bool = False,
) -> MarkerColors:
    """Resolve as cores do marcador sem misturar significados.

    Com cores por categoria desligadas, todos os carros usam a mesma
    cor única (``vehicle_same_lap``): continua uniforme, só não separa
    categorias. O indicador de diferença de volta é opt-in
    (``show_lap_difference_outline``) e nasce desligado; mesmo ligado,
    ele é um marcadorzinho separado, nunca o contorno da bolinha.
    """
    cfg: Mapping[str, Any] = config or {}
    raw_colors = cfg.get("colors", {})
    colors: Mapping[str, Any] = (
        raw_colors if isinstance(raw_colors, Mapping) else {}
    )

    if config_bool(cfg.get("enable_multi_class_styling", True), True):
        fill = canonical_class(class_name, dict(cfg))[2]
    else:
        fill = str(colors.get("vehicle_same_lap", "#2196F3"))

    # Causador da amarela: a bolinha inteira fica amarela enquanto
    # for o causador (regra central base/yellow.py, a do standings).
    if yellow_causer:
        fill = str(colors.get("vehicle_yellow", "#FFD21F"))

    # Saindo do box: so o NUMERO fica azul, a bolinha mantem a cor
    # da categoria (ou amarela, se tambem for o causador).
    number_color = (
        str(colors.get("vehicle_blue", "#1E88E5")) if pit_exit_blue else None
    )

    lap_indicator = None
    if (
        not is_player
        and lap_difference != 0
        and config_bool(cfg.get("show_lap_difference_outline", False), False)
    ):
        lap_indicator = str(
            colors.get(
                "vehicle_outline_laps_ahead"
                if lap_difference > 0
                else "vehicle_outline_laps_behind",
                "#8B4DFF" if lap_difference > 0 else "#757575",
            )
        )

    # Pontinhos indicadores sao opt-in e nascem desligados: mapa limpo,
    # so a bolinha na cor da categoria. Config antiga sem as chaves
    # tambem fica sem pontinhos (padrao desligado na leitura).
    flag_indicator = None
    if not in_pit and config_bool(cfg.get("show_flag_indicator", False), False):
        if under_yellow or flag in {1, 2}:
            flag_indicator = str(colors.get("vehicle_yellow", "#FFD21F"))
        elif flag == 6:
            flag_indicator = str(colors.get("vehicle_blue", "#1E88E5"))

    return MarkerColors(
        fill=fill,
        outline=fill,
        number_color=number_color,
        player_ring=(
            str(colors.get("vehicle_player_marker", "#FFD21F"))
            if is_player
            else None
        ),
        lap_indicator=lap_indicator,
        flag_indicator=flag_indicator,
        pit_indicator=(
            str(colors.get("vehicle_in_pit", "#E8E8E8"))
            if in_pit
            and config_bool(cfg.get("show_pit_indicator", False), False)
            else None
        ),
    )


class PitExitTracker:
    """Numero azul por N voltas apos sair do box (regra pura).

    Registra a volta em que cada carro saiu do box (transicao
    dentro -> fora). O numero fica azul enquanto
    ``laps - volta_de_saida < voltas_configuradas`` e volta ao normal
    depois. Carro visto pela primeira vez ja fora do box nao ganha
    azul (saida nao observada); voltar ao box reinicia o ciclo.
    """

    def __init__(self) -> None:
        self._in_pit: dict[Any, bool] = {}
        self._exit_lap: dict[Any, int] = {}

    def reset(self) -> None:
        self._in_pit.clear()
        self._exit_lap.clear()

    def update(self, key: Any, in_pit: bool, laps: int) -> None:
        was_in_pit = self._in_pit.get(key)
        if in_pit:
            self._exit_lap.pop(key, None)
        elif was_in_pit:
            self._exit_lap[key] = int(laps or 0)
        self._in_pit[key] = bool(in_pit)

    def is_blue(self, key: Any, laps: int, blue_laps: int) -> bool:
        exit_lap = self._exit_lap.get(key)
        if exit_lap is None or blue_laps <= 0:
            return False
        return 0 <= int(laps or 0) - exit_lap < blue_laps


def pit_exit_blue_number(
    config: Mapping[str, Any] | None,
    tracker: PitExitTracker,
    key: Any,
    laps: int,
) -> bool:
    """Azul ligado no editor (padrao ligado, 2 voltas) e dentro do prazo."""
    cfg: Mapping[str, Any] = config or {}
    if not config_bool(cfg.get("show_pit_exit_blue_number", True), True):
        return False
    try:
        blue_laps = int(cfg.get("pit_exit_blue_laps", 2) or 0)
    except (TypeError, ValueError):
        blue_laps = 2
    return tracker.is_blue(key, laps, max(0, min(10, blue_laps)))

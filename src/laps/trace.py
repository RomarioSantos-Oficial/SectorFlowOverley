from __future__ import annotations

import math
from typing import Any, Sequence


def clean_trace_points(
    trace: Sequence[Any],
) -> list[tuple[float, float]]:
    """Extrai (distância 0..1, tempo) válidos de um traço salvo/amostras."""
    samples: list[tuple[float, float]] = []
    for point in trace or []:
        if isinstance(point, dict):
            raw_distance = point.get("distance", float("nan"))
            raw_elapsed = point.get("elapsed_s", float("nan"))
        elif isinstance(point, (tuple, list)) and len(point) >= 2:
            raw_distance, raw_elapsed = point[0], point[1]
        else:
            continue
        try:
            distance = float(raw_distance)
            elapsed = float(raw_elapsed)
        except (TypeError, ValueError, OverflowError):
            continue
        if (
            not math.isfinite(distance)
            or not math.isfinite(elapsed)
            or not 0.0 <= distance <= 1.0
            or elapsed < 0.0
        ):
            continue
        samples.append((distance, elapsed))
    samples.sort(key=lambda item: item[0])
    unique: list[tuple[float, float]] = []
    for sample in samples:
        if unique and sample[0] - unique[-1][0] <= 1e-9:
            unique[-1] = sample
        else:
            unique.append(sample)
    return unique


def _edge_slope(points: list[tuple[float, float]]) -> float | None:
    """Ritmo (s por fração de pista) perto da borda, numa janela curta.

    Um único segmento de ~5 m pode ser o trecho de interpolação que
    encosta na última amostra gravada (dt quase zero) e subestimar o
    ritmo em várias vezes; a janela de ~0,8% da pista evita isso sem
    misturar o ritmo de outra parte do circuito.
    """
    d0, t0 = points[0]
    for distance, elapsed in points[1:]:
        span_d = distance - d0
        span_t = elapsed - t0
        if (span_d >= 0.008 and span_t >= 0.25) or span_d >= 0.05:
            if span_d > 0.0 and span_t > 0.0:
                return span_t / span_d
            return None
    distance, elapsed = points[-1]
    if distance > d0 and elapsed > t0:
        return (elapsed - t0) / (distance - d0)
    return None


def reconstruct_trace(
    trace: Sequence[Any],
    lap_seconds: float | None = None,
    *,
    min_factor: float = 0.9,
    max_factor: float = 1.1,
) -> list[tuple[float, float]] | None:
    """Reconstrói o tempo da volta de referência em cada distância.

    O delta ao vivo é ``tempo_atual - tempo_referência(distância)``;
    qualquer deslocamento da referência vira ganho/perda falso naquela
    posição. Três formatos chegam aqui:

    1. Traço limpo (gravado pela versão atual): nasce em (0, 0) e
       termina em (1, tempo oficial) — usado como está.
    2. Amostras cruas da volta: a primeira pode vir metros depois da
       linha e a última metros antes dela, mas o relógio é o tempo
       real da volta. O interior NÃO pode ser reescalado: só ancoramos
       as pontas em (0, 0) e (1, oficial). Reescalar proporcionalmente
       (o comportamento antigo) distorcia a volta inteira em "S":
       referência rápida demais no começo (delta mostrava perda mesmo
       andando igual/mais rápido no setor) e lenta demais no fim.
    3. Traço legado reamostrado pela versão antiga: cabeça plana
       (tempo da primeira amostra repetido desde a distância 0),
       cauda plana no tempo oficial e interior multiplicado pelo
       fator ``oficial / tempo_da_última_amostra``. A cabeça/cauda
       planas denunciam o formato; removendo-as, a extrapolação das
       bordas recupera a escala original.

    Relógio com origem deslocada (amostras começando com o cronômetro
    já andando, origem extrapolada longe de zero) é corrigido por
    mapeamento afim entre as bordas extrapoladas e [0, oficial].

    Traço contaminado (tempo regredindo, buraco grande, ritmo
    impossível de pit/teleporte/corte, escala incompatível com o
    tempo oficial) retorna ``None``: sem referência é melhor que
    número errado. O arquivo salvo nunca é apagado por esta validação.
    """
    unique = clean_trace_points(trace)
    if len(unique) < 2:
        return None
    if unique[0][0] > 0.05 or unique[-1][0] < 0.95:
        return None
    for (_, prev_elapsed), (_, elapsed) in zip(unique, unique[1:]):
        if elapsed < prev_elapsed - 0.05:
            return None
    if len(unique) >= 30 and max(
        b[0] - a[0] for a, b in zip(unique, unique[1:])
    ) > 0.12:
        return None

    # Trechos planos (tempo constante com a distância andando) são o
    # artefato da reamostragem antiga, nunca ritmo real de volta.
    legacy_flat = False
    trimmed: list[tuple[float, float]] = []
    index = 0
    while index < len(unique):
        end = index
        while (
            end + 1 < len(unique)
            and unique[end + 1][1] <= unique[index][1] + 1e-9
        ):
            end += 1
        if end == index:
            trimmed.append(unique[index])
        else:
            legacy_flat = True
            if index == 0 or end == len(unique) - 1:
                # Cabeca/cauda plana da reamostragem antiga: descarta o
                # trecho inteiro. O primeiro ponto que volta a subir
                # (ou o ultimo antes de achatar) e a amostra real mais
                # proxima; manter a borda do trecho plano deslocava a
                # extrapolacao da origem/fim em metros.
                pass
            elif unique[end][0] <= 0.10:
                trimmed.append(unique[end])
            elif unique[index][0] >= 0.90:
                trimmed.append(unique[index])
            else:
                trimmed.extend((unique[index], unique[end]))
        index = end + 1
    points = trimmed
    if len(points) < 2:
        return None
    if points[0][0] > 0.05 or points[-1][0] < 0.95:
        return None

    slope_start = _edge_slope(points)
    slope_end = _edge_slope(
        [(1.0 - d, -t) for d, t in reversed(points)]
    )
    if slope_start is None or slope_end is None:
        return None
    origin = points[0][1] - slope_start * points[0][0]
    end_estimate = points[-1][1] + slope_end * (1.0 - points[-1][0])
    span = end_estimate - origin
    if not math.isfinite(span) or span <= 0.0:
        return None
    if abs(origin) > 0.5 * span:
        return None

    try:
        official = float(lap_seconds) if lap_seconds is not None else 0.0
    except (TypeError, ValueError, OverflowError):
        official = 0.0
    if not (math.isfinite(official) and 1.0 < official < 3600.0):
        official = 0.0
    target = official if official > 0.0 else span

    # Ritmo impossível num trecho relevante: pit/parada (tempo anda,
    # distância não), corte/teleporte (distância anda, tempo não).
    for (d_a, t_a), (d_b, t_b) in zip(points, points[1:]):
        span_d = d_b - d_a
        span_t = t_b - t_a
        if span_d > 1e-9 and (span_t > 1.0 or span_d >= 0.01):
            pace_ratio = (span_t / span_d) / span
            if pace_ratio > 10.0 or pace_ratio < 0.08:
                return None

    discrepancy = abs(span - target) / target if target > 0.0 else 0.0
    if legacy_flat or abs(origin) > 0.2 or discrepancy > 0.025:
        # Escala/origem precisam de correção afim entre as bordas
        # extrapoladas e [0, oficial]. Fora da faixa plausível, o
        # traço não corresponde a este tempo de volta: descarta.
        factor = target / span
        if not min_factor <= factor <= max_factor:
            return None
        mapped = [
            (distance, (elapsed - origin) * factor)
            for distance, elapsed in points
            if 0.0 < distance < 1.0
        ]
    else:
        # Relógio real da volta, só faltam amostras nas pontas:
        # interior intacto, pontas ancoradas. É isto que mantém o
        # delta zerado andando igual à referência em qualquer setor.
        if discrepancy > 0.04:
            return None
        mapped = [
            (distance, elapsed)
            for distance, elapsed in points
            if 0.0 < distance < 1.0
        ]

    result: list[tuple[float, float]] = [(0.0, 0.0)]
    for distance, elapsed in mapped:
        elapsed = max(0.0, min(target, elapsed))
        if elapsed < result[-1][1]:
            elapsed = result[-1][1]
        result.append((distance, elapsed))
    result.append((1.0, target))
    return result

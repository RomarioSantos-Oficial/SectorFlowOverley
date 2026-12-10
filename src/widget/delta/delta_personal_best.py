from __future__ import annotations

from bisect import bisect_left
import math
from typing import Any, Sequence


def _clean_samples(
    trace: Sequence[dict[str, Any]],
) -> list[tuple[float, float]]:
    samples: list[tuple[float, float]] = []
    for point in trace or []:
        if not isinstance(point, dict):
            continue
        try:
            distance = float(point.get("distance", float("nan")))
            elapsed = float(point.get("elapsed_s", float("nan")))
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


def normalize_trace(
    trace: Sequence[dict[str, Any]],
    lap_seconds: float | None = None,
) -> list[tuple[float, float]] | None:
    """Normaliza o traço da volta de referência para comparar por distância.

    Método (conceito do TinyPedal): a referência é o tempo decorrido da
    melhor volta em cada distância da pista; o delta ao vivo é o tempo
    atual menos o tempo da referência interpolado na MESMA distância.

    Para isso o traço precisa ter origem e escala certas, e era aí que
    nascia o erro "naquela posição da pista": as amostras gravadas nem
    sempre começam em distância 0 / tempo 0 (o primeiro quadro pode vir
    metros depois da linha, com o relógio já andando) e o último quadro
    pode chegar antes da linha. Comparar o tempo ao vivo (que nasce em
    0 na linha) com um traço deslocado mostra ganho/perda errado na
    posição, mesmo dirigindo igual à referência.

    Normalização aplicada:
    - exige cobertura quase completa da volta (início <= 5% e fim >= 95%);
    - rejeita traço com tempo regredindo de forma relevante (teleporte,
      pit, amostra de outra volta misturada);
    - extrapola o tempo na distância 0 a partir do primeiro trecho e
      desloca o traço para nascer em 0;
    - escala proporcionalmente para o tempo na distância 1 ser o tempo
      oficial da volta, quando ele é conhecido.
    """
    unique = _clean_samples(trace)
    if len(unique) < 2:
        return None
    if unique[0][0] > 0.05 or unique[-1][0] < 0.95:
        return None
    # Tempo tem que crescer com a distância. Queda relevante = traço
    # contaminado (pit/teleporte/volta misturada): melhor não mostrar
    # delta do que mostrar número errado.
    for (_, prev_elapsed), (_, elapsed) in zip(unique, unique[1:]):
        if elapsed < prev_elapsed - 0.05:
            return None

    # Origem: tempo estimado exatamente na linha (distância 0).
    (d0, t0), (d1, t1) = unique[0], unique[1]
    if d1 > d0 and t1 > t0:
        origin = t0 - (t1 - t0) * (d0 / (d1 - d0))
    else:
        origin = t0
    origin = max(0.0, min(origin, t0))

    points = [(0.0, 0.0)]
    for distance, elapsed in unique:
        if distance <= 0.0:
            continue
        points.append((distance, max(0.0, elapsed - origin)))
    if points[-1][0] < 1.0:
        # Extrapola o fechamento até a linha com o ritmo do último trecho.
        (da, ta), (db, tb) = points[-2], points[-1]
        slope = (tb - ta) / (db - da) if db > da and tb > ta else 0.0
        points.append((1.0, tb + slope * (1.0 - db)))

    total = points[-1][1]
    if total <= 0.0:
        return None
    try:
        official = float(lap_seconds) if lap_seconds is not None else 0.0
    except (TypeError, ValueError, OverflowError):
        official = 0.0
    if math.isfinite(official) and 1.0 < official < 3600.0:
        # Escala proporcional: distribui a diferença entre o relógio das
        # amostras e o tempo oficial ao longo da volta inteira.
        factor = official / total
        if 0.9 <= factor <= 1.1:
            points = [(d, t * factor) for d, t in points]
            points[-1] = (1.0, official)
    # Monotonicidade final garantida (sem degrau para trás).
    normalized: list[tuple[float, float]] = []
    for distance, elapsed in points:
        if normalized and elapsed < normalized[-1][1]:
            elapsed = normalized[-1][1]
        normalized.append((distance, elapsed))
    return normalized


def interpolate_trace_elapsed(
    trace: Sequence[dict[str, Any]],
    distance_fraction: float,
    lap_seconds: float | None = None,
) -> float | None:
    """Tempo da referência interpolado na mesma distância da pista."""
    try:
        fraction = float(distance_fraction)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(fraction):
        return None
    fraction = max(0.0, min(1.0, fraction))

    points = normalize_trace(trace, lap_seconds)
    if points is None:
        return None
    distances = [point[0] for point in points]
    right_index = bisect_left(distances, fraction)
    if right_index <= 0:
        return points[0][1]
    if right_index >= len(points):
        return points[-1][1]
    left_distance, left_elapsed = points[right_index - 1]
    right_distance, right_elapsed = points[right_index]
    span = right_distance - left_distance
    if span <= 1e-9:
        return right_elapsed
    ratio = (fraction - left_distance) / span
    result = left_elapsed + (right_elapsed - left_elapsed) * ratio
    return result if math.isfinite(result) else None


def reference_delta(
    trace: Sequence[dict[str, Any]],
    distance_fraction: float,
    elapsed_s: float,
    lap_seconds: float | None = None,
) -> float | None:
    """Ganho/perda acumulado contra a referência na mesma posição.

    Positivo = tempo perdido; negativo = tempo ganho. ``None`` quando
    não há referência válida — quem chama deve mostrar estado sem
    referência, nunca cair para outro delta.
    """
    try:
        elapsed = float(elapsed_s)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(elapsed) or elapsed < 0.0:
        return None
    reference = interpolate_trace_elapsed(trace, distance_fraction, lap_seconds)
    if reference is None:
        return None
    return elapsed - reference


def completed_lap_delta(
    last_lap_seconds: float,
    personal_best_seconds: float,
    *,
    invalidated: bool = False,
) -> float | None:
    """Return completed lap time minus the archived personal-best lap time."""
    if invalidated:
        return None
    try:
        current = float(last_lap_seconds)
        reference = float(personal_best_seconds)
    except (TypeError, ValueError, OverflowError):
        return None
    if (
        not math.isfinite(current)
        or not math.isfinite(reference)
        or not 1.0 < current < 3600.0
        or not 1.0 < reference < 3600.0
    ):
        return None
    return current - reference


class DeltaPositionSynchronizer:
    """Keep lap distance monotonic through small Shared Memory position jitters."""

    def __init__(self, max_backward_m: float = 200.0, max_desync: int = 20) -> None:
        self.max_backward_m = max(1.0, float(max_backward_m))
        self.max_desync = max(1, int(max_desync))
        self.reset()

    def reset(self) -> None:
        self._lap_marker: int | None = None
        self._last_raw_distance: float | None = None
        self._last_elapsed: float | None = None
        self._last_speed_kmh = 0.0
        self._estimated_distance = 0.0
        self._synced_distance = 0.0
        self._desync_count = 0
        self._frozen_seconds = 0.0

    def _restart(self, raw: float, elapsed: float, speed: float, marker: int | None) -> float:
        self._lap_marker = marker
        self._last_raw_distance = raw
        self._last_elapsed = elapsed
        self._last_speed_kmh = speed
        self._estimated_distance = raw
        self._synced_distance = raw
        self._desync_count = 0
        self._frozen_seconds = 0.0
        return raw

    def update(
        self,
        raw_distance_m: float,
        elapsed_s: float,
        speed_kmh: float,
        lap_marker: int | None = None,
        track_length_m: float | None = None,
    ) -> float | None:
        try:
            raw = float(raw_distance_m)
            elapsed = float(elapsed_s)
            speed = max(0.0, float(speed_kmh))
            marker = int(lap_marker) if lap_marker is not None else None
            track_length = float(track_length_m) if track_length_m else 0.0
        except (TypeError, ValueError, OverflowError):
            return None
        if not all(math.isfinite(value) for value in (raw, elapsed, speed)):
            return None
        if raw < 0.0 or elapsed < 0.0:
            return None
        if track_length > 0.0:
            raw = min(raw, track_length)

        if self._last_elapsed is None or (
            marker is not None and marker != self._lap_marker
        ):
            return self._restart(raw, elapsed, speed, marker)

        # Volta nova detectada pelo relógio/distância, mesmo se o contador
        # de voltas ainda não mudou: sem isso a distância sincronizada
        # ficava presa perto do fim da pista enquanto o tempo já tinha
        # reiniciado, e o delta no começo da volta saía totalmente errado.
        elapsed_reset = elapsed < self._last_elapsed - 1.0
        wrapped = (
            track_length > 0.0
            and self._synced_distance > track_length * 0.75
            and raw < track_length * 0.25
        )
        if elapsed_reset or wrapped:
            return self._restart(raw, elapsed, speed, marker)

        delta_elapsed = elapsed - self._last_elapsed
        delta_distance = 0.0
        if 0.0 < delta_elapsed < 1.0:
            average_speed_ms = (speed + self._last_speed_kmh) / 7.2
            delta_distance = average_speed_ms * delta_elapsed

        if self._last_raw_distance is None or raw != self._last_raw_distance:
            estimated = raw
            self._frozen_seconds = 0.0
        else:
            # Distância congelada na fonte: estima pela velocidade só por
            # um instante; depois aceita o valor da fonte em vez de
            # inventar posição andando sozinha (pausa/garagem).
            self._frozen_seconds += max(0.0, delta_elapsed)
            if self._frozen_seconds <= 0.5:
                estimated = self._estimated_distance + delta_distance
            else:
                estimated = raw

        synced = self._synced_distance
        if synced > estimated:
            backwards = synced - estimated
            if backwards > self.max_backward_m or self._desync_count > self.max_desync:
                synced = estimated
                self._desync_count = 0
            else:
                self._desync_count += 1
        elif synced < estimated:
            synced = estimated
            self._desync_count = 0

        self._last_raw_distance = raw
        self._last_elapsed = elapsed
        self._last_speed_kmh = speed
        self._estimated_distance = estimated
        self._synced_distance = max(0.0, synced)
        if track_length > 0.0:
            self._synced_distance = min(self._synced_distance, track_length)
        return self._synced_distance

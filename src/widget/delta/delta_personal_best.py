from __future__ import annotations

from bisect import bisect_left
import math
from typing import Any, Sequence


try:
    from src.laps.trace import reconstruct_trace
except ImportError:  # carregado direto do arquivo, sem o pacote src
    import importlib.util as _importlib_util
    import pathlib as _pathlib

    _spec = _importlib_util.spec_from_file_location(
        "sectorflow_lap_trace",
        _pathlib.Path(__file__).resolve().parents[2] / "laps" / "trace.py",
    )
    _trace_module = _importlib_util.module_from_spec(_spec)
    _spec.loader.exec_module(_trace_module)
    reconstruct_trace = _trace_module.reconstruct_trace


def normalize_trace(
    trace: Sequence[dict[str, Any]],
    lap_seconds: float | None = None,
) -> list[tuple[float, float]] | None:
    """Tempo da volta de referência por distância, pronto p/ comparar.

    Método (conceito do TinyPedal): o delta ao vivo é o tempo atual
    menos o tempo da melhor volta interpolado na MESMA distância.
    A reconstrução (pontas ancoradas sem reescalar o interior,
    traço legado de cabeça/cauda planas recuperado, traço
    contaminado descartado) vive em ``src/laps/trace.py`` e é a
    mesma usada ao gravar a volta, para gravação e leitura nunca
    discordarem sobre a referência.
    """
    return reconstruct_trace(trace, lap_seconds)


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

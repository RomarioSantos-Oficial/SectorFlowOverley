"""Gráfico de inputs: buffer puro de acelerador/freio/embreagem.

A telemetria já expõe os pedais (PlayerData e FastPlayerFrame); este buffer
guarda a janela recente para o widget desenhar as curvas sem custo extra.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class InputSample:
    throttle: float
    brake: float
    clutch: float = 0.0
    steering: float = 0.0


def _clamp01(value: object) -> float:
    try:
        return max(0.0, min(1.0, float(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


class InputTrace:
    def __init__(self, max_samples: int = 600) -> None:
        self._samples: deque[InputSample] = deque(maxlen=max(10, int(max_samples)))

    def add(self, throttle: object, brake: object, clutch: object = 0.0,
            steering: object = 0.0) -> InputSample:
        sample = InputSample(
            _clamp01(throttle), _clamp01(brake), _clamp01(clutch),
            max(-1.0, min(1.0, float(steering or 0.0))),
        )
        self._samples.append(sample)
        return sample

    def add_from_player(self, player: object) -> InputSample:
        return self.add(
            getattr(player, "throttle", 0.0),
            getattr(player, "brake", 0.0),
            getattr(player, "clutch", 0.0),
            getattr(player, "steering", 0.0),
        )

    @property
    def samples(self) -> list[InputSample]:
        return list(self._samples)

    def overlap_pct(self) -> float:
        """% de amostras com acelerador e freio pressionados juntos."""
        if not self._samples:
            return 0.0
        both = sum(
            1 for s in self._samples if s.throttle > 0.05 and s.brake > 0.05
        )
        return 100.0 * both / len(self._samples)

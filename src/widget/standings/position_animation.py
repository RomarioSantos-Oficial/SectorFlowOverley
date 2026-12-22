"""Animação de troca de posição do Standings (lógica pura, sem Qt).

Quando um carro ganha ou perde posição dentro da própria classe, a
linha inteira desliza em escadinha da posição antiga para a nova
(quem ganha sobe, quem perde desce, passando um pelo outro) e o
bloco de posição muda de cor por alguns segundos (ganho/perda) com
transição suave, voltando à cor da classe. Este módulo só detecta a
troca e calcula deslocamento/intensidade; quem desenha é o widget.

Regras para não piscar à toa:
- a primeira leitura da sessão (e qualquer troca de sessão/perfil,
  via ``reset`` ou mudança da chave de sessão) só semeia as posições;
- uma troca só dispara depois de confirmada em amostras consecutivas
  na mesma posição nova (a linha de cronometragem faz carros lado a
  lado alternarem de posição por um quadro);
- carro que aparece, some e volta, ou muda de classe, é semeado de
  novo sem animar;
- posições inválidas (<= 0) são ignoradas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

# Entrada de uma amostra: (identidade do carro, classe, posição na classe)
PositionEntry = tuple[str, str, int]

FADE_IN_SECONDS = 0.20
FADE_OUT_SECONDS = 0.80
# A cor de ganho/perda cobre o bloco de posição por inteiro.
MAX_BLEND = 1.0
# Deslocamento máximo da escadinha, em alturas de linha: trocas de
# muitas posições de uma vez (pit em massa) não fazem a linha voar
# por cima da categoria inteira.
MAX_ROW_OFFSET = 3.0


def stair_draw_order(offsets: Iterable[float]) -> list[int]:
    """Ordem de desenho das linhas animando, da de baixo para a de cima.

    Quem perde posição (deslocamento negativo, descendo) desenha
    primeiro e quem ganha (deslocamento positivo, subindo) desenha
    por último, passando POR CIMA de quem está perdendo — nunca por
    baixo. Empates mantêm a ordem da classificação.
    """
    values = list(offsets)
    return sorted(
        range(len(values)),
        key=lambda index: (values[index] > 0.0, index),
    )


def _smoothstep(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)


def animation_intensity(elapsed: float, duration: float) -> float:
    """Intensidade 0..1 da cor de ganho/perda ``elapsed`` s após a troca."""
    duration = max(0.5, float(duration))
    if elapsed < 0.0 or elapsed >= duration:
        return 0.0
    fade_in = _smoothstep(elapsed / FADE_IN_SECONDS)
    fade_out_start = max(FADE_IN_SECONDS, duration - FADE_OUT_SECONDS)
    if elapsed <= fade_out_start:
        return fade_in
    return fade_in * _smoothstep(
        (duration - elapsed) / max(0.01, duration - fade_out_start)
    )


def blend_hex(base: str, target: str, amount: float) -> str:
    """Mistura duas cores ``#RRGGBB``; cor inválida devolve a base."""

    def parse(value: str) -> tuple[int, int, int] | None:
        text = str(value or "").strip().lstrip("#")
        if len(text) != 6:
            return None
        try:
            return (
                int(text[0:2], 16),
                int(text[2:4], 16),
                int(text[4:6], 16),
            )
        except ValueError:
            return None

    base_rgb = parse(base)
    target_rgb = parse(target)
    if base_rgb is None or target_rgb is None:
        return str(base)
    amount = max(0.0, min(1.0, float(amount)))
    mixed = tuple(
        round(start + (end - start) * amount)
        for start, end in zip(base_rgb, target_rgb)
    )
    return "#{:02X}{:02X}{:02X}".format(*mixed)


@dataclass(slots=True)
class _CarState:
    class_key: str
    position: int
    pending_position: int = 0
    pending_samples: int = 0
    direction: int = 0  # +1 ganhou posição, -1 perdeu
    started_at: float = -1e18
    from_position: int = 0


class PositionChangeTracker:
    """Detecta trocas de posição confirmadas e expõe a transição."""

    def __init__(
        self,
        duration_seconds: float = 3.0,
        confirm_samples: int = 2,
    ) -> None:
        self.duration_seconds = max(0.5, min(10.0, float(duration_seconds)))
        self.confirm_samples = max(1, int(confirm_samples))
        self._session_key: str | None = None
        self._cars: dict[str, _CarState] = {}

    def reset(self) -> None:
        """Troca de perfil/configuração: próxima leitura só semeia."""
        self._session_key = None
        self._cars = {}

    def observe(
        self,
        session_key: str,
        entries: Iterable[PositionEntry],
        now: float,
    ) -> None:
        entries = [
            (str(identity), str(class_key), int(position))
            for identity, class_key, position in entries
            if identity and int(position) > 0
        ]
        if not entries:
            return
        if session_key != self._session_key:
            # Primeira leitura ou troca de sessão: sem animação.
            self._session_key = session_key
            self._cars = {
                identity: _CarState(class_key, position)
                for identity, class_key, position in entries
            }
            return

        seen: set[str] = set()
        for identity, class_key, position in entries:
            seen.add(identity)
            state = self._cars.get(identity)
            if state is None or state.class_key != class_key:
                # Carro novo (ou que trocou de classe): só semeia.
                self._cars[identity] = _CarState(class_key, position)
                continue
            if position == state.position:
                state.pending_position = 0
                state.pending_samples = 0
                continue
            if position == state.pending_position:
                state.pending_samples += 1
            else:
                state.pending_position = position
                state.pending_samples = 1
            if state.pending_samples >= self.confirm_samples:
                state.direction = 1 if position < state.position else -1
                state.started_at = float(now)
                state.from_position = state.position
                state.position = position
                state.pending_position = 0
                state.pending_samples = 0
        # Quem sumiu da leitura é esquecido: se voltar, semeia de novo
        # em vez de animar uma "troca" que ninguém viu acontecer.
        for identity in list(self._cars):
            if identity not in seen:
                del self._cars[identity]

    def highlight(self, identity: str, now: float) -> tuple[int, float]:
        """(direção, intensidade) da animação do carro; (0, 0) se nenhuma."""
        state = self._cars.get(str(identity))
        if state is None or state.direction == 0:
            return 0, 0.0
        intensity = animation_intensity(
            float(now) - state.started_at,
            self.duration_seconds,
        )
        if intensity <= 0.0:
            return 0, 0.0
        return state.direction, intensity

    def row_offset(self, identity: str, now: float) -> float:
        """Deslocamento vertical da linha, em alturas de linha.

        Começa na posição antiga e desliza até a nova: quem ganhou
        (ex. 4 -> 3) começa uma linha abaixo e sobe; quem perdeu
        começa uma linha acima e desce. O movimento dura no máximo
        0,9 s (ou a duração configurada, se menor); a cor de
        ganho/perda continua pelo restante da duração.
        """
        state = self._cars.get(str(identity))
        if state is None or state.direction == 0 or not state.from_position:
            return 0.0
        elapsed = float(now) - state.started_at
        move_seconds = min(0.9, self.duration_seconds)
        if elapsed < 0.0 or elapsed >= move_seconds:
            return 0.0
        progress = _smoothstep(elapsed / move_seconds)
        rows = max(
            -MAX_ROW_OFFSET,
            min(MAX_ROW_OFFSET, float(state.from_position - state.position)),
        )
        return rows * (1.0 - progress)

    def any_active(self, now: float) -> bool:
        return any(
            state.direction != 0
            and animation_intensity(
                float(now) - state.started_at,
                self.duration_seconds,
            )
            > 0.0
            for state in self._cars.values()
        )

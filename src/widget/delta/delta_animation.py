from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any

try:
    from ..base.config_defaults import (
        config_bool,
        delta_bar_enabled,
        delta_element_enabled,
    )
except ImportError:  # carregado direto do arquivo pelos testes puros
    import importlib.util as _ilu
    from pathlib import Path as _Path

    _spec = _ilu.spec_from_file_location(
        "sectorflow_config_defaults",
        _Path(__file__).resolve().parents[1] / "base" / "config_defaults.py",
    )
    _defaults = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_defaults)
    config_bool = _defaults.config_bool
    delta_element_enabled = _defaults.delta_element_enabled
    delta_bar_enabled = _defaults.delta_bar_enabled

__all__ = [
    "FastestAnnouncementQueue",
    "SmoothValue",
    "TimedFade",
    "config_bool",
    "delta_bar_enabled",
    "delta_element_enabled",
    "fastest_lap_enabled",
    "sector_visible_until",
]


def fastest_lap_enabled(config: Any) -> bool:
    """O anúncio de melhor volta está ligado nos elementos do Delta?

    Sem a chave, vale a tabela única de defaults (ligado, como o editor
    sempre mostrou); ``enabled`` falso — inclusive como texto
    ``"false"`` — desliga.
    """
    if not isinstance(config, dict):
        return True
    return delta_element_enabled(config.get("elements", {}), "fastest_lap")


def sector_visible_until(
    now: float,
    current_until: float,
    applied_seconds: float,
    configured_seconds: float,
) -> float:
    """Expiração do anúncio de setor após mudança no editor.

    Como o ``TimedFade.reconfigure`` da melhor volta: se o tempo mudou
    com o anúncio na tela, a janela recomeça agora com o tempo novo, em
    vez de o anúncio seguir preso ao tempo antigo até expirar. Sem
    anúncio ativo ou sem mudança, mantém a expiração atual.
    """
    if current_until <= now:
        return current_until
    new_seconds = max(0.5, float(configured_seconds))
    if new_seconds == max(0.5, float(applied_seconds)):
        return current_until
    return now + new_seconds


@dataclass(slots=True)
class SmoothValue:
    value: float = 0.0
    target: float = 0.0
    response: float = 12.0

    def set_target(self, target: float) -> None:
        self.target = float(target)

    def reset(self, value: float = 0.0) -> None:
        self.value = float(value)
        self.target = float(value)

    def step(self, dt: float) -> float:
        dt = max(0.0, min(0.25, float(dt)))
        if dt <= 0:
            return self.value

        alpha = 1.0 - math.exp(-self.response * dt)
        self.value += (self.target - self.value) * alpha
        return self.value


class TimedFade:
    """Controla anúncio temporário com fade de entrada e saída.

    A configuração pode mudar com o anúncio na tela (a usuária desliga o
    "sempre visível" ou altera o tempo no editor): ``reconfigure`` aplica
    o ajuste novo ao temporizador em andamento. Antes, o fade guardava o
    ``always_visible`` do momento em que começou e nunca mais expirava,
    mesmo depois de a opção ser desligada — o anúncio ficava direto.
    """

    def __init__(self) -> None:
        self._started_at = 0.0
        self._visible_seconds = 5.0
        self._fade_seconds = 0.25
        self._always_visible = False
        self._active = False

    def start(
        self,
        visible_seconds: float,
        fade_seconds: float,
        always_visible: bool,
        now: float | None = None,
    ) -> None:
        self._started_at = time.monotonic() if now is None else float(now)
        self._visible_seconds = max(0.1, float(visible_seconds))
        self._fade_seconds = max(0.01, float(fade_seconds))
        self._always_visible = bool(always_visible)
        self._active = True

    def reconfigure(
        self,
        visible_seconds: float,
        fade_seconds: float,
        always_visible: bool,
        now: float | None = None,
    ) -> None:
        """Aplica ajustes novos a um anúncio já em exibição.

        - Ligar "sempre visível": passa a ficar direto.
        - Desligar "sempre visível" ou mudar o tempo: a janela de
          exibição recomeça agora com o tempo configurado e depois some
          (com fade), em vez de ficar preso no ajuste antigo.
        Sem anúncio ativo, só guarda os ajustes para o próximo.
        """
        visible = max(0.1, float(visible_seconds))
        fade = max(0.01, float(fade_seconds))
        always = bool(always_visible)
        if not self._active:
            self._visible_seconds = visible
            self._fade_seconds = fade
            self._always_visible = always
            return
        if always:
            self._visible_seconds = visible
            self._fade_seconds = fade
            self._always_visible = True
            return
        changed = (
            self._always_visible
            or visible != self._visible_seconds
            or fade != self._fade_seconds
        )
        self._visible_seconds = visible
        self._fade_seconds = fade
        self._always_visible = False
        if changed:
            # Janela nova a partir de agora: o tempo que a usuária acabou
            # de configurar é o tempo que o anúncio ainda fica na tela.
            self._started_at = time.monotonic() if now is None else float(now)

    def stop(self) -> None:
        self._active = False
        self._always_visible = False

    def reset(self) -> None:
        self._active = False
        self._always_visible = False
        self._started_at = 0.0

    @property
    def active(self) -> bool:
        return self._active

    @property
    def always_visible(self) -> bool:
        return self._always_visible

    def alpha(self, now: float | None = None) -> float:
        if not self._active:
            return 0.0

        if self._always_visible:
            return 1.0

        current = time.monotonic() if now is None else float(now)
        elapsed = current - self._started_at
        fade = self._fade_seconds
        hold_end = self._visible_seconds
        end = hold_end + fade

        if elapsed < fade:
            return max(0.0, min(1.0, elapsed / fade))

        if elapsed <= hold_end:
            return 1.0

        if elapsed < end:
            return max(0.0, min(1.0, 1.0 - (elapsed - hold_end) / fade))

        self._active = False
        return 0.0


class FastestAnnouncementQueue:
    """Fila de anuncios de volta mais rapida, um por categoria.

    Duas categorias podem baixar a volta quase juntas: sem fila, a
    segunda sobrescrevia a primeira (ou nem disparava, quando as duas
    caiam na mesma atualizacao e so a primeira era anunciada). Aqui
    cada anuncio espera a vez e fica o tempo configurado na tela.

    Com "sempre visivel", cada anuncio da fila tambem fica o tempo
    configurado e o ultimo permanece na tela; sem fila, nada expira.
    """

    def __init__(self) -> None:
        self._fade = TimedFade()
        self._current: Any = None
        self._pending: list[Any] = []
        self._started_at = 0.0

    @property
    def current(self) -> Any:
        return self._current

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    @property
    def active(self) -> bool:
        return self._current is not None

    def enqueue(
        self,
        items: Any,
        visible_seconds: float,
        fade_seconds: float,
        always_visible: bool,
        now: float | None = None,
    ) -> None:
        current = time.monotonic() if now is None else float(now)
        for item in items or []:
            if item is not None:
                self._pending.append(item)
        if self._current is None and self._pending:
            self._advance(visible_seconds, fade_seconds, always_visible, current)

    def _advance(
        self,
        visible_seconds: float,
        fade_seconds: float,
        always_visible: bool,
        now: float,
    ) -> None:
        self._current = self._pending.pop(0) if self._pending else None
        self._started_at = now
        if self._current is None:
            self._fade.stop()
        else:
            self._fade.start(
                visible_seconds=visible_seconds,
                fade_seconds=fade_seconds,
                always_visible=always_visible,
                now=now,
            )

    def reconfigure(
        self,
        visible_seconds: float,
        fade_seconds: float,
        always_visible: bool,
        now: float | None = None,
    ) -> None:
        self._fade.reconfigure(
            visible_seconds=visible_seconds,
            fade_seconds=fade_seconds,
            always_visible=always_visible,
            now=now,
        )

    def tick(
        self,
        visible_seconds: float,
        fade_seconds: float,
        always_visible: bool,
        now: float | None = None,
    ) -> tuple[Any, float]:
        """Avanca a fila quando o anuncio atual termina; retorna (item, alpha)."""
        current = time.monotonic() if now is None else float(now)
        if self._current is None:
            if self._pending:
                self._advance(
                    visible_seconds, fade_seconds, always_visible, current
                )
            else:
                return None, 0.0
        # Ajustes do editor valem para o anuncio em exibicao.
        self._fade.reconfigure(
            visible_seconds=visible_seconds,
            fade_seconds=fade_seconds,
            always_visible=always_visible,
            now=current,
        )
        if always_visible:
            if self._pending and current - self._started_at >= max(
                0.1, float(visible_seconds)
            ):
                self._advance(
                    visible_seconds, fade_seconds, always_visible, current
                )
            return self._current, 1.0
        alpha = self._fade.alpha(current)
        if alpha <= 0.0:
            self._advance(
                visible_seconds, fade_seconds, always_visible, current
            )
            if self._current is None:
                return None, 0.0
            alpha = self._fade.alpha(current)
        return self._current, alpha

    def clear(self) -> None:
        self._current = None
        self._pending.clear()
        self._fade.stop()

    def reset(self) -> None:
        self._current = None
        self._pending.clear()
        self._fade.reset()

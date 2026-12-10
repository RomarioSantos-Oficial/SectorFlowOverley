from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any


def config_bool(value: Any, default: bool = False) -> bool:
    """Interpreta booleanos de configuração sem cair na armadilha do texto.

    Configurações antigas/migradas podem guardar ``"false"`` como texto;
    ``bool("false")`` é ``True`` em Python e fazia opções desligadas pela
    usuária continuarem ligadas. Valores reconhecidos são convertidos;
    qualquer outra coisa cai no padrão informado.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"true", "1", "yes", "sim", "on"}:
            return True
        if normalized in {"false", "0", "no", "nao", "não", "off", ""}:
            return False
    return bool(default)


def fastest_lap_enabled(config: Any) -> bool:
    """O anúncio de melhor volta está ligado nos elementos do Delta?

    Sem a chave, o elemento nasce ligado (padrão histórico do editor);
    ``enabled`` falso — inclusive como texto ``"false"`` — desliga.
    """
    if not isinstance(config, dict):
        return True
    elements = config.get("elements", {})
    if not isinstance(elements, dict) or "fastest_lap" not in elements:
        return True
    value = elements.get("fastest_lap", {})
    if isinstance(value, dict):
        return config_bool(value.get("enabled", True), True)
    return config_bool(value, True)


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

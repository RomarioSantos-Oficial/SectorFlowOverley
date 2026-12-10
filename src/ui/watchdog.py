"""Vigia dos widgets isolados: religar processo caido sem loop.

Logica pura (sem Qt, sem processo real) para ser testavel: quem chama
observa o processo, pergunta a politica e agenda o religamento.

Regras:
- religamento com backoff exponencial (1s, 2s, 4s... ate o teto);
- limite de religamentos dentro de uma janela: estourou, desiste
  (``give_up``) em vez de entrar em loop de queda/religamento;
- processo que ficou estavel por tempo suficiente zera o historico:
  uma queda isolada depois de horas nao herda punicao antiga.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RestartDecision:
    should_restart: bool
    delay_s: float
    attempt: int
    give_up: bool
    reason: str


class RestartPolicy:
    def __init__(
        self,
        *,
        max_restarts: int = 5,
        window_s: float = 300.0,
        base_delay_s: float = 1.0,
        max_delay_s: float = 30.0,
        stable_after_s: float = 120.0,
    ) -> None:
        self.max_restarts = max(1, int(max_restarts))
        self.window_s = max(1.0, float(window_s))
        self.base_delay_s = max(0.0, float(base_delay_s))
        self.max_delay_s = max(self.base_delay_s, float(max_delay_s))
        self.stable_after_s = max(0.0, float(stable_after_s))
        self._restart_times: list[float] = []
        self.gave_up = False

    @property
    def restart_count(self) -> int:
        return len(self._restart_times)

    def reset(self) -> None:
        self._restart_times.clear()
        self.gave_up = False

    def note_stable(self, *, started_at: float, now: float) -> bool:
        """Processo vivo ha tempo suficiente: zera o historico."""
        if self._restart_times and now - started_at >= self.stable_after_s:
            self.reset()
            return True
        return False

    def decide(
        self,
        *,
        now: float,
        started_at: float,
        exit_code: int | None,
    ) -> RestartDecision:
        """Decide o religamento apos uma queda observada em ``now``."""
        uptime = max(0.0, float(now) - float(started_at))
        if uptime >= self.stable_after_s:
            # Ficou estavel antes de cair: nao e loop, comeca do zero.
            self._restart_times.clear()
            self.gave_up = False
        cutoff = float(now) - self.window_s
        self._restart_times = [
            stamp for stamp in self._restart_times if stamp >= cutoff
        ]
        exit_text = (
            f"codigo de saida {exit_code}"
            if exit_code is not None
            else "sem codigo de saida"
        )
        if self.gave_up or len(self._restart_times) >= self.max_restarts:
            self.gave_up = True
            return RestartDecision(
                should_restart=False,
                delay_s=0.0,
                attempt=len(self._restart_times),
                give_up=True,
                reason=(
                    f"caiu de novo ({exit_text}, ficou {uptime:.0f}s no ar) "
                    f"apos {len(self._restart_times)} religamentos em "
                    f"{self.window_s:.0f}s; nao religa mais para nao "
                    "entrar em loop"
                ),
            )
        attempt = len(self._restart_times) + 1
        delay = min(
            self.max_delay_s,
            self.base_delay_s * (2.0 ** (attempt - 1)),
        )
        self._restart_times.append(float(now))
        return RestartDecision(
            should_restart=True,
            delay_s=delay,
            attempt=attempt,
            give_up=False,
            reason=(
                f"caiu ({exit_text}, ficou {uptime:.0f}s no ar); "
                f"religamento {attempt}/{self.max_restarts} "
                f"em {delay:.0f}s"
            ),
        )

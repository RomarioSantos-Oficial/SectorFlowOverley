"""Spotter: regras puras que geram mensagens de aviso.

A entrega é visual por padrão; a voz (TTS do Windows) fica atrás de uma
função defensiva que só age no Windows e nunca derruba o programa.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class SpotterMessage:
    kind: str
    text: str
    priority: int = 1


def spotter_messages(
    *,
    car_left: bool = False,
    car_right: bool = False,
    yellow_flag: bool = False,
    blue_flag: bool = False,
    gap_behind_s: float | None = None,
    faster_class_behind: bool = False,
    fuel_laps: float | None = None,
    pit_window_open: bool = False,
) -> list[SpotterMessage]:
    messages: list[SpotterMessage] = []
    if car_left and car_right:
        messages.append(SpotterMessage("traffic", "Carros dos dois lados!", 3))
    elif car_left:
        messages.append(SpotterMessage("traffic", "Carro à esquerda", 2))
    elif car_right:
        messages.append(SpotterMessage("traffic", "Carro à direita", 2))
    if yellow_flag:
        messages.append(SpotterMessage("flag", "Bandeira amarela, reduza", 3))
    if blue_flag:
        messages.append(SpotterMessage("flag", "Bandeira azul, deixe passar", 2))
    if faster_class_behind and gap_behind_s is not None and gap_behind_s < 3.0:
        messages.append(
            SpotterMessage("traffic", "Classe rápida chegando atrás", 2)
        )
    if fuel_laps is not None and fuel_laps < 2.0:
        messages.append(SpotterMessage("fuel", "Combustível crítico, box agora", 3))
    elif pit_window_open:
        messages.append(SpotterMessage("pit", "Janela de pit aberta", 1))
    return sorted(messages, key=lambda m: -m.priority)


class SpotterVoice:
    """TTS do Windows via SAPI, somente se disponível e habilitado."""

    def __init__(self, enabled: bool = False) -> None:
        self.enabled = bool(enabled) and sys.platform == "win32"
        self._last_text = ""

    def speak(self, message: SpotterMessage) -> bool:
        if not self.enabled or message.text == self._last_text:
            return False
        self._last_text = message.text
        try:  # pragma: no cover - só roda no Windows
            import threading

            def _speak() -> None:
                try:
                    import win32com.client  # type: ignore

                    win32com.client.Dispatch("SAPI.SpVoice").Speak(message.text)
                except Exception:
                    pass

            threading.Thread(target=_speak, daemon=True).start()
            return True
        except Exception:
            return False

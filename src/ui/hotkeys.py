"""Atalhos globais do Windows (RegisterHotKey), defensivos fora dele.

Fora do Windows, ou se o registro falhar, tudo vira no-op silencioso e o
programa continua com os atalhos internos do Qt (F11 etc.).
"""
from __future__ import annotations

import sys
import threading

# Modificadores do Win32
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_VK = {f"F{i}": 0x6F + i for i in range(1, 13)}
_VK.update({chr(c): c for c in range(ord("A"), ord("Z") + 1)})
_VK.update({str(d): ord(str(d)) for d in range(10)})


def parse_hotkey(text: str) -> tuple[int, int] | None:
    """'Ctrl+Shift+H' -> (modificadores, virtual-key) ou None se inválido."""
    parts = [p.strip().upper() for p in str(text or "").split("+") if p.strip()]
    if not parts:
        return None
    modifiers = MOD_NOREPEAT
    key = None
    for part in parts:
        if part in ("CTRL", "CONTROL"):
            modifiers |= MOD_CONTROL
        elif part == "ALT":
            modifiers |= MOD_ALT
        elif part == "SHIFT":
            modifiers |= MOD_SHIFT
        elif part in ("WIN", "WINDOWS"):
            modifiers |= MOD_WIN
        elif part in _VK and key is None:
            key = _VK[part]
        else:
            return None
    return (modifiers, key) if key is not None else None


class GlobalHotkeys:
    """Registra atalhos globais e chama os callbacks numa thread própria."""

    def __init__(self) -> None:
        self._callbacks: dict[int, object] = {}
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.available = sys.platform == "win32"

    def register(self, hotkey_id: int, text: str, callback) -> bool:
        parsed = parse_hotkey(text)
        if not self.available or parsed is None:
            return False
        self._callbacks[int(hotkey_id)] = (parsed, callback)
        return True

    def start(self) -> bool:
        if not self.available or not self._callbacks or self._thread:
            return False
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="SectorFlowHotkeys", daemon=True
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:  # pragma: no cover - só roda no Windows
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            registered = []
            for hotkey_id, ((modifiers, key), _cb) in self._callbacks.items():
                if user32.RegisterHotKey(None, hotkey_id, modifiers, key):
                    registered.append(hotkey_id)
            msg = wintypes.MSG()
            while not self._stop.is_set():
                if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    if msg.message == 0x0312:  # WM_HOTKEY
                        entry = self._callbacks.get(int(msg.wParam))
                        if entry:
                            try:
                                entry[1]()
                            except Exception:
                                pass
                else:
                    self._stop.wait(0.05)
            for hotkey_id in registered:
                user32.UnregisterHotKey(None, hotkey_id)
        except Exception:
            self.available = False

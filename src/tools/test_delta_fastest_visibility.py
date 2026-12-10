"""Visibilidade do anuncio de melhor volta do Delta.

Regressao reportada pela Joana: o anuncio ficava aparecendo direto,
mesmo desativando e mesmo configurando o tempo de exibicao. Causa: o
TimedFade guardava o ``always_visible`` do inicio e nunca expirava
depois que a opcao era desligada; valores ``"false"`` em texto tambem
eram lidos como ligados.
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# Carregamento direto dos arquivos: o pacote src.widget.delta importa o
# editor (QtGui) no __init__, e estes testes sao puros.
_animation = _load(
    "delta_animation_visibility", "src/widget/delta/delta_animation.py"
)
TimedFade = _animation.TimedFade
config_bool = _animation.config_bool
fastest_lap_enabled = _animation.fastest_lap_enabled

_models = _load(
    "delta_models_visibility", "src/widget/delta/delta_models.py"
)
announcement_kind = _models.announcement_kind


class ConfigBoolTests(unittest.TestCase):
    def test_text_false_is_off(self) -> None:
        self.assertFalse(config_bool("false", True))
        self.assertFalse(config_bool("0", True))
        self.assertFalse(config_bool("nao", True))
        self.assertTrue(config_bool("true"))
        self.assertTrue(config_bool(True))
        self.assertFalse(config_bool(False, True))
        self.assertTrue(config_bool(None, True))

    def test_element_disabled_never_shows(self) -> None:
        self.assertFalse(
            fastest_lap_enabled(
                {"elements": {"fastest_lap": {"enabled": False}}}
            )
        )
        self.assertFalse(
            fastest_lap_enabled(
                {"elements": {"fastest_lap": {"enabled": "false"}}}
            )
        )
        self.assertFalse(
            fastest_lap_enabled({"elements": {"fastest_lap": False}})
        )
        self.assertTrue(
            fastest_lap_enabled(
                {"elements": {"fastest_lap": {"enabled": True}}}
            )
        )
        # Config antiga sem a chave: elemento nasce ligado.
        self.assertTrue(fastest_lap_enabled({}))
        self.assertTrue(fastest_lap_enabled({"elements": {}}))


class TimedFadeTests(unittest.TestCase):
    def test_timed_announcement_expires_after_configured_time(self) -> None:
        fade = TimedFade()
        fade.start(
            visible_seconds=5.0,
            fade_seconds=0.3,
            always_visible=False,
            now=100.0,
        )
        self.assertGreater(fade.alpha(now=100.2), 0.0)
        self.assertEqual(fade.alpha(now=104.0), 1.0)
        self.assertLess(fade.alpha(now=105.15), 1.0)
        self.assertEqual(fade.alpha(now=106.0), 0.0)
        self.assertFalse(fade.active)

    def test_always_visible_only_when_explicitly_on(self) -> None:
        fade = TimedFade()
        fade.start(
            visible_seconds=5.0,
            fade_seconds=0.3,
            always_visible=True,
            now=100.0,
        )
        self.assertEqual(fade.alpha(now=10_000.0), 1.0)

    def test_turning_always_off_expires_in_configured_time(self) -> None:
        # O bug: comecou "sempre visivel", a usuaria desligou no editor
        # e o anuncio ficava direto para sempre.
        fade = TimedFade()
        fade.start(
            visible_seconds=5.0,
            fade_seconds=0.3,
            always_visible=True,
            now=100.0,
        )
        self.assertEqual(fade.alpha(now=500.0), 1.0)
        fade.reconfigure(
            visible_seconds=3.0,
            fade_seconds=0.3,
            always_visible=False,
            now=500.0,
        )
        self.assertEqual(fade.alpha(now=502.0), 1.0)
        self.assertEqual(fade.alpha(now=504.0), 0.0)
        self.assertFalse(fade.active)

    def test_changing_duration_applies_to_current_announcement(self) -> None:
        fade = TimedFade()
        fade.start(
            visible_seconds=60.0,
            fade_seconds=0.3,
            always_visible=False,
            now=100.0,
        )
        fade.reconfigure(
            visible_seconds=2.0,
            fade_seconds=0.3,
            always_visible=False,
            now=110.0,
        )
        self.assertEqual(fade.alpha(now=111.0), 1.0)
        self.assertEqual(fade.alpha(now=113.0), 0.0)

    def test_reconfigure_same_settings_does_not_restart_window(self) -> None:
        fade = TimedFade()
        fade.start(
            visible_seconds=5.0,
            fade_seconds=0.3,
            always_visible=False,
            now=100.0,
        )
        # O ciclo de animacao reconfigura a cada quadro com os mesmos
        # valores; isso nao pode empurrar a expiracao para sempre.
        for now in (101.0, 102.0, 103.0, 104.0):
            fade.reconfigure(
                visible_seconds=5.0,
                fade_seconds=0.3,
                always_visible=False,
                now=now,
            )
        self.assertEqual(fade.alpha(now=106.0), 0.0)

    def test_stop_clears_always_visible(self) -> None:
        fade = TimedFade()
        fade.start(
            visible_seconds=5.0,
            fade_seconds=0.3,
            always_visible=True,
            now=100.0,
        )
        fade.stop()
        self.assertEqual(fade.alpha(now=100.0), 0.0)
        self.assertFalse(fade.always_visible)


class AnnouncementPriorityTests(unittest.TestCase):
    def test_sector_keeps_priority_during_display(self) -> None:
        self.assertEqual(announcement_kind(True, True), "sector")
        self.assertEqual(announcement_kind(False, True), "fastest")
        self.assertEqual(announcement_kind(True, False), "sector")
        self.assertIsNone(announcement_kind(False, False))


if __name__ == "__main__":
    unittest.main()

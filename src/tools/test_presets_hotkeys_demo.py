from __future__ import annotations

import unittest

from src.telemetry.demo import demo_session, needs_welcome
from src.ui.hotkeys import MOD_CONTROL, MOD_NOREPEAT, MOD_SHIFT, parse_hotkey
from src.ui.presets import preset_items, preset_theme, preset_widget_states


class PresetTests(unittest.TestCase):
    def test_presets_exist(self) -> None:
        self.assertEqual(
            [p for p, _ in preset_items()],
            ["geral", "treino", "corrida", "streamer", "minimalista"],
        )

    def test_preset_states_cover_all_widgets(self) -> None:
        states = preset_widget_states("minimalista")
        self.assertTrue(states["delta"])
        self.assertFalse(states["standings"])
        self.assertEqual(preset_theme("streamer"), "broadcast")
        self.assertEqual(preset_widget_states("nada"), {})


class HotkeyTests(unittest.TestCase):
    def test_parse(self) -> None:
        self.assertEqual(
            parse_hotkey("Ctrl+Shift+E"),
            (MOD_NOREPEAT | MOD_CONTROL | MOD_SHIFT, ord("E")),
        )
        self.assertIsNone(parse_hotkey("Ctrl+"))
        self.assertIsNone(parse_hotkey("Banana"))


class DemoTests(unittest.TestCase):
    def test_demo_session_is_marked_and_deterministic(self) -> None:
        a, b = demo_session(10), demo_session(10)
        self.assertEqual(a.error, "DEMO")
        self.assertIn("DEMONSTRAÇÃO", a.track_name)
        self.assertEqual(len(a.drivers), 8)
        self.assertEqual(a.current_time_s, b.current_time_s)

    def test_needs_welcome(self) -> None:
        self.assertTrue(needs_welcome({}))
        self.assertFalse(needs_welcome({"welcome_done": True}))


if __name__ == "__main__":
    unittest.main()

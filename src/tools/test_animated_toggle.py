"""Chavinha animada verde/amarelo: lógica pura e padronização."""
from __future__ import annotations

import unittest
from pathlib import Path

from src.ui.toggle_logic import (
    KNOB_DIAMETER,
    KNOB_MARGIN,
    TOGGLE_ANIMATION_MS,
    TOGGLE_OFF_COLOR,
    TOGGLE_ON_COLOR,
    TRACK_WIDTH,
    clamp_position,
    knob_x,
    target_position,
    track_color,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ToggleLogicTests(unittest.TestCase):
    def test_on_is_green_right_off_is_yellow_left(self) -> None:
        self.assertEqual(target_position(True), 1.0)
        self.assertEqual(target_position(False), 0.0)
        self.assertEqual(track_color(1.0), TOGGLE_ON_COLOR)
        self.assertEqual(track_color(0.0), TOGGLE_OFF_COLOR)
        self.assertGreater(knob_x(1.0), knob_x(0.0))
        self.assertEqual(knob_x(0.0), KNOB_MARGIN)
        self.assertEqual(
            knob_x(1.0), TRACK_WIDTH - KNOB_DIAMETER - KNOB_MARGIN
        )

    def test_slide_interpolates_and_clamps(self) -> None:
        mid = track_color(0.5)
        self.assertNotIn(mid, (TOGGLE_ON_COLOR, TOGGLE_OFF_COLOR))
        self.assertEqual(clamp_position(-1), 0.0)
        self.assertEqual(clamp_position(2), 1.0)
        self.assertEqual(knob_x(5), knob_x(1.0))
        self.assertGreater(TOGGLE_ANIMATION_MS, 0)
        self.assertLessEqual(TOGGLE_ANIMATION_MS, 300)


class ToggleStandardizationTests(unittest.TestCase):
    def test_every_switch_uses_animated_toggle(self) -> None:
        # Menu inicial e todos os editores com chavinha usam o mesmo
        # interruptor animado; nenhum QCheckBox comum é instanciado.
        offenders = []
        users = []
        for path in (PROJECT_ROOT / "src").rglob("*.py"):
            if "test_" in path.name or path.name == "animated_toggle.py":
                continue
            source = path.read_text(encoding="utf-8")
            if "QCheckBox(" not in source:
                continue
            if "AnimatedToggle as QCheckBox" in source:
                users.append(path.name)
            else:
                offenders.append(str(path.relative_to(PROJECT_ROOT)))
        self.assertEqual(offenders, [])
        self.assertIn("menu_row.py", users)
        self.assertGreaterEqual(len(users), 15)

    def test_widget_keeps_checkbox_api_and_animates(self) -> None:
        source = (
            PROJECT_ROOT / "src" / "ui" / "animated_toggle.py"
        ).read_text(encoding="utf-8")
        self.assertIn("class AnimatedToggle(QCheckBox)", source)
        self.assertIn("QPropertyAnimation", source)
        self.assertIn("OutCubic", source)
        # Estado carregado nasce na posição certa, sem animar ao abrir.
        self.assertIn("if not self.isVisible()", source)


if __name__ == "__main__":
    unittest.main()

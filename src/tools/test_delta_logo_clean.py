"""Logo da montadora no delta: sem caixa, borda ou fundo quadrado."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# delta_logo_manager importa PySide6; o teste da rampa de alfa e puro.
qt = types.ModuleType("PySide6")
qt_gui = types.ModuleType("PySide6.QtGui")
for name in ("QColor", "QImage", "QPixmap"):
    setattr(qt_gui, name, object)
sys.modules.setdefault("PySide6", qt)
sys.modules.setdefault("PySide6.QtGui", qt_gui)

_spec = importlib.util.spec_from_file_location(
    "delta_logo_manager_pure",
    ROOT / "src/widget/delta/delta_logo_manager.py",
)
_module = importlib.util.module_from_spec(_spec)
sys.modules["delta_logo_manager_pure"] = _module
_spec.loader.exec_module(_module)
logo_background_alpha = _module.logo_background_alpha


class LogoCleanTests(unittest.TestCase):
    def test_black_square_background_becomes_transparent(self) -> None:
        self.assertEqual(logo_background_alpha(0, 0, 0), 0)
        self.assertEqual(logo_background_alpha(10, 10, 10), 0)

    def test_emblem_colors_stay_opaque(self) -> None:
        self.assertEqual(logo_background_alpha(255, 255, 255), 255)
        self.assertEqual(logo_background_alpha(200, 30, 30), 255)

    def test_edge_ramp_is_smooth_and_monotonic(self) -> None:
        values = [logo_background_alpha(v, v, v) for v in range(0, 256, 8)]
        self.assertEqual(values, sorted(values))
        self.assertTrue(any(0 < v < 255 for v in values))

    def test_fastest_lap_draws_no_box_around_logo(self) -> None:
        source = (
            ROOT / "src/widget/delta/delta_renderer.py"
        ).read_text(encoding="utf-8")
        start = source.index("def _draw_fastest_lap(")
        # Próximo método da classe (mesma indentação), não a função
        # aninhada segment_rect dentro do próprio método.
        end = source.index("\n    def ", start + 10)
        section = source[start:end]
        self.assertNotIn("drawRoundedRect", section)
        self.assertIn("drawPixmap", section)


if __name__ == "__main__":
    unittest.main()

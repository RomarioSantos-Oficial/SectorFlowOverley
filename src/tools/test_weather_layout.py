"""Layout unificado do clima: painel unico e blocos proximos."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "weather_layout_pure", ROOT / "src/widget/weather/weather_layout.py"
)
_module = importlib.util.module_from_spec(_spec)
sys.modules["weather_layout_pure"] = _module
_spec.loader.exec_module(_module)
unified_weather_layout = _module.unified_weather_layout
weather_background_enabled = _module.weather_background_enabled
weather_panel_color = _module.weather_panel_color


class WeatherLayoutTests(unittest.TestCase):
    def test_blocks_are_close_with_small_consistent_gap(self) -> None:
        metrics = unified_weather_layout(1.0, bar_gap=4)
        self.assertLessEqual(metrics.gap, 3)
        self.assertGreaterEqual(metrics.padding, metrics.gap)

    def test_configured_smaller_gap_is_respected(self) -> None:
        self.assertEqual(unified_weather_layout(1.0, bar_gap=1).gap, 1)
        self.assertEqual(unified_weather_layout(2.0, bar_gap=1).gap, 2)

    def test_large_gap_is_capped_and_scale_applies(self) -> None:
        self.assertEqual(unified_weather_layout(1.0, bar_gap=40).gap, 3)
        self.assertEqual(unified_weather_layout(2.0, bar_gap=4).gap, 6)

    def test_invalid_inputs_fall_back_safely(self) -> None:
        metrics = unified_weather_layout(float("nan"), bar_gap="bad")
        self.assertGreaterEqual(metrics.gap, 1)
        self.assertGreaterEqual(metrics.padding, 4)

    def test_background_toggle_accepts_saved_text_values(self) -> None:
        self.assertTrue(weather_background_enabled({}))
        self.assertTrue(weather_background_enabled({"show_background": True}))
        self.assertTrue(weather_background_enabled({"show_background": "true"}))
        self.assertFalse(weather_background_enabled({"show_background": False}))
        self.assertFalse(weather_background_enabled({"show_background": "false"}))
        self.assertFalse(weather_background_enabled({"show_background": "off"}))
        self.assertFalse(weather_background_enabled({"show_background": 0}))

    def test_panel_color_is_the_block_background_color(self) -> None:
        # A cor do fundo dos blocos e a cor principal do painel unico.
        self.assertEqual(
            weather_panel_color({"background": "#5B6773", "panel": "#1A1A1A"}),
            "#5B6773",
        )
        self.assertEqual(
            weather_panel_color({"panel": "#334155"}), "#334155"
        )
        self.assertEqual(weather_panel_color({}), "#556270")
        self.assertEqual(
            weather_panel_color({"background": "cinza"}), "#556270"
        )

    def test_disabled_background_leaves_no_block_background(self) -> None:
        source = (ROOT / "src/widget/weather/weather_widget.py").read_text(
            encoding="utf-8"
        )
        # Sem pilula escura atras de texto/icone e sem fundo no
        # indicador quando o pano esta desligado.
        self.assertNotIn("rgba(0, 0, 0, 0.62)", source)
        self.assertIn("weather_background_enabled(self.config)", source)
        self.assertIn("weather_panel_color(colors", source)
        self.assertIn("_apply_text_shadow(not show_background)", source)

    def test_widget_uses_single_root_panel(self) -> None:
        source = (ROOT / "src/widget/weather/weather_widget.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("WeatherRootPanel", source)
        self.assertIn("root_layout.addLayout", source)
        self.assertIn("root_layout.addWidget", source)
        # Blocos internos sem fundo proprio: so o painel raiz pinta.
        self.assertIn('frame_style = "background: transparent; border: none;"', source)


if __name__ == "__main__":
    unittest.main()

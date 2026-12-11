"""Testes puros do cabecalho do Delta em blocos (sem QtGui)."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Carrega delta_models direto do arquivo: o __init__ do pacote importa o
# editor (QtGui), indisponivel no Linux de testes puros.
import importlib.util
import sys

_spec = importlib.util.spec_from_file_location(
    "delta_models", ROOT / "src/widget/delta/delta_models.py"
)
_models = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _models
_spec.loader.exec_module(_models)
DeltaViewData = _models.DeltaViewData
header_font_sizes = _models.header_font_sizes
format_day_time = _models.format_day_time
format_temperature_c = _models.format_temperature_c


class HeaderFormatTests(unittest.TestCase):
    def test_temperature(self) -> None:
        self.assertEqual(format_temperature_c(20.0), "20°")
        self.assertEqual(format_temperature_c(26.4), "26°")
        self.assertEqual(format_temperature_c(-3.0), "-3°")
        self.assertEqual(format_temperature_c(None), "--°")
        self.assertEqual(format_temperature_c(0.0), "--°")

    def test_day_time(self) -> None:
        self.assertEqual(format_day_time(12 * 3600 + 4 * 60), "12:04")
        self.assertEqual(format_day_time(86400 + 3600), "01:00")
        self.assertEqual(format_day_time(None), "--:--")
        self.assertEqual(format_day_time(0.0), "--:--")

    def test_view_data_defaults_have_no_invented_values(self) -> None:
        data = DeltaViewData()
        self.assertIsNone(data.air_temp_c)
        self.assertIsNone(data.track_temp_c)
        self.assertIsNone(data.time_of_day_s)


class HeaderDefaultsTests(unittest.TestCase):
    def test_new_blocks_enabled_in_shipped_defaults(self) -> None:
        defaults = json.loads(
            (ROOT / "src/config/delta_v2_defaults.json").read_text(
                encoding="utf-8"
            )
        )
        for key in ("air_temp", "track_temp", "day_time"):
            self.assertTrue(defaults["elements"][key]["enabled"], key)
        labels = defaults["header_labels"]
        self.assertEqual(labels["air_temp"], "AIR")
        self.assertEqual(labels["track_temp"], "TRACK")
        self.assertEqual(labels["day_time"], "DAY TIME")
        # TRACK e a temperatura; o estado da pista nao repete o rotulo.
        self.assertNotEqual(labels["track_state"], labels["track_temp"])
        # Elementos existentes preservados.
        for key in ("session_time", "session_type", "track_state",
                    "split", "penalties"):
            self.assertIn(key, defaults["elements"])


class HeaderTypographyTests(unittest.TestCase):
    def test_values_larger_than_labels(self) -> None:
        label, value = header_font_sizes({})
        self.assertEqual((label, value), (10.0, 21.0))
        self.assertGreater(value, label)

    def test_old_config_value_never_smaller_than_label(self) -> None:
        label, value = header_font_sizes(
            {"header_label_size": 14, "header_value_size": 12}
        )
        self.assertGreaterEqual(value, label * 1.5)

    def test_session_type_has_no_title_or_number(self) -> None:
        # Pedido da Joana: sem titulo SESSION e so o tipo de sessao,
        # sem numero (PRACTICE, QUALIFYING, RACE).
        widget = (ROOT / "src/widget/delta/delta_widget.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('1: "Practice"', widget)
        self.assertIn('5: "Qualifying"', widget)
        self.assertIn('10: "Race"', widget)
        self.assertNotIn("Practice 1", widget)
        renderer = (
            ROOT / "src/widget/delta/delta_renderer.py"
        ).read_text(encoding="utf-8")
        self.assertIn('"session_type", ""', renderer)
        self.assertNotIn('label_for("session_type", "SESSION")', renderer)


if __name__ == "__main__":
    unittest.main()

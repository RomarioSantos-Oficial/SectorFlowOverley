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
session_type_abbreviation = _models.session_type_abbreviation
session_type_font_size = _models.session_type_font_size
fastest_position_label_rect = _models.fastest_position_label_rect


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

    def test_session_type_max_five_letters(self) -> None:
        # Pedido da Joana: no maximo 5 letras, sem numero.
        self.assertEqual(session_type_abbreviation("Practice"), "PRACT")
        self.assertEqual(session_type_abbreviation("Practice 1"), "PRACT")
        self.assertEqual(session_type_abbreviation("Qualifying"), "QUALI")
        self.assertEqual(session_type_abbreviation("Race"), "RACE")
        self.assertEqual(session_type_abbreviation("Warmup"), "WARMU")
        self.assertEqual(session_type_abbreviation("Test Day"), "TEST")
        self.assertEqual(session_type_abbreviation(""), "--")
        for name in ("Practice", "Qualifying", "Race", "Warmup",
                     "Something Else 2"):
            self.assertLessEqual(len(session_type_abbreviation(name)), 5)

    def test_session_type_font_larger_than_other_values(self) -> None:
        self.assertGreater(session_type_font_size(21.0), 21.0)
        renderer = (
            ROOT / "src/widget/delta/delta_renderer.py"
        ).read_text(encoding="utf-8")
        self.assertIn("session_type_abbreviation(data.session_name)",
                      renderer)
        self.assertIn("session_type_font_size(value_size)", renderer)


class FastestPositionLayoutTests(unittest.TestCase):
    def test_position_centered_between_name_and_flag(self) -> None:
        # Nome termina em 200, bandeira comeca em 500: a posicao
        # (P1) fica bem no meio, a frente da bandeira.
        x, y, w, h = fastest_position_label_rect(
            name_right=200.0, flag_left=500.0, label_width=40.0,
            top=0.0, height=50.0, gap=10.0,
        )
        self.assertAlmostEqual(x + w / 2.0, 350.0)
        self.assertGreaterEqual(x, 210.0)
        self.assertLessEqual(x + w, 490.0)
        self.assertEqual((y, h), (0.0, 50.0))

    def test_position_never_overlaps_name_or_flag(self) -> None:
        x, _y, w, _h = fastest_position_label_rect(
            name_right=430.0, flag_left=500.0, label_width=120.0,
            top=0.0, height=50.0, gap=10.0,
        )
        self.assertGreaterEqual(x, 440.0)
        self.assertLessEqual(x + w, 490.0)

    def test_position_and_category_order(self) -> None:
        # Ordem final da Joana: marca, nome, posicao e categoria
        # (P2 LMGT4), bandeira e tempo.
        renderer = (
            ROOT / "src/widget/delta/delta_renderer.py"
        ).read_text(encoding="utf-8")
        self.assertIn("f\"P{class_position} {class_name}\"", renderer)
        self.assertIn("marca,", renderer)
        # Posicao/categoria desenhada depois do nome e antes do fim
        # da faixa, centralizada entre nome e bandeira.
        self.assertLess(
            renderer.index("driver_name = fastest.driver_name"),
            renderer.index("fastest_position_label_rect("),
        )


if __name__ == "__main__":
    unittest.main()

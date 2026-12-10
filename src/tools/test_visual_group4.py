"""Testes puros do grupo 4 (final) da fase visual (sem QtGui).

Standings sem corte (prioridade de encolhimento das colunas), melhor
setor/volta na mesma linha com prioridade do setor, ganho/perda
opcional, defaults maiores/legiveis e pagina URL no tema.
"""
from __future__ import annotations

import importlib.util
import json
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


_layout = _load(
    "standings_layout", "src/widget/standings/standings_layout.py"
)
allocate_column_widths = _layout.allocate_column_widths
minimum_panel_width = _layout.minimum_panel_width
proportional_widths = _layout.proportional_widths

_models = _load("delta_models_g4", "src/widget/delta/delta_models.py")
announcement_kind = _models.announcement_kind
gain_loss_enabled = _models.gain_loss_enabled
fastest_text_color = _models.fastest_text_color

_url_page = _load("url_page", "src/widget/url/url_page.py")
index_html = _url_page.index_html

from src.widget.base.style import contrast_ratio  # noqa: E402


def _load_json(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


SPECS = [
    ("position", 46.0, 46.0),
    ("driver", 220.0, 72.0),
    ("flag", 62.0, 24.0),
    ("brand", 72.0, 24.0),
    ("best", 140.0, 140.0),
    ("gap", 100.0, 100.0),
]
PREFERRED = sum(spec[1] for spec in SPECS)
MINIMUM = sum(spec[2] for spec in SPECS)


class StandingsColumnTests(unittest.TestCase):
    def test_extra_width_goes_to_driver_name(self) -> None:
        widths, factor = allocate_column_widths(SPECS, PREFERRED + 80)
        self.assertEqual(factor, 1.0)
        self.assertEqual(widths[1], 300.0)
        self.assertEqual(widths[4], 140.0)

    def test_driver_shrinks_first_numbers_intact(self) -> None:
        # Faltam 100px: so o nome cede (trunca com reticencias).
        widths, factor = allocate_column_widths(SPECS, PREFERRED - 100)
        self.assertEqual(factor, 1.0)
        self.assertEqual(widths[1], 120.0)
        self.assertEqual(widths[2], 62.0)
        self.assertEqual(widths[4], 140.0)  # best intacto
        self.assertEqual(widths[5], 100.0)  # gap intacto
        self.assertAlmostEqual(sum(widths), PREFERRED - 100)

    def test_images_shrink_after_driver_at_minimum(self) -> None:
        # Nome ja no minimo; o restante sai das imagens, nao dos numeros.
        usable = MINIMUM + 40
        widths, factor = allocate_column_widths(SPECS, usable)
        self.assertEqual(factor, 1.0)
        self.assertEqual(widths[1], 72.0)
        self.assertGreater(widths[2], 24.0)
        self.assertLess(widths[2], 62.0)
        self.assertEqual(widths[4], 140.0)
        self.assertAlmostEqual(sum(widths), usable)

    def test_below_minimum_scales_proportionally(self) -> None:
        widths, factor = allocate_column_widths(SPECS, MINIMUM / 2)
        self.assertAlmostEqual(factor, 0.5)
        self.assertAlmostEqual(sum(widths), MINIMUM / 2)
        for width, (_key, _pref, minimum) in zip(widths, SPECS):
            self.assertAlmostEqual(width, minimum / 2)

    def test_minimum_panel_width_from_visible_content(self) -> None:
        width = minimum_panel_width(
            SPECS, scale=1.0, margin=6.0, reserve=90.0
        )
        self.assertEqual(width, round(MINIMUM + 12 + 90 + 2))
        # Menos colunas visiveis = minimo menor (calculado, nao fixo).
        smaller = minimum_panel_width(SPECS[:3], scale=1.0, margin=6.0)
        self.assertLess(smaller, width)

    def test_category_header_proportional_no_overlap(self) -> None:
        widths = proportional_widths([150.0, 60.0, 90.0], 300.0, gap=6.0)
        self.assertAlmostEqual(sum(widths), 288.0)
        # Classe (maior necessidade) recebe o maior bloco, sem tercos.
        self.assertGreater(widths[0], widths[2])
        self.assertGreater(widths[2], widths[1])
        self.assertTrue(all(width > 0 for width in widths))


class AnnouncementTests(unittest.TestCase):
    def test_sector_has_priority_over_fastest(self) -> None:
        self.assertEqual(announcement_kind(True, True), "sector")
        self.assertEqual(announcement_kind(True, False), "sector")
        self.assertEqual(announcement_kind(False, True), "fastest")
        self.assertIsNone(announcement_kind(False, False))

    def test_fastest_letters_purple_and_legible(self) -> None:
        color = fastest_text_color({"fastest": "#6036AE"})
        self.assertNotEqual(color.upper(), "#6036AE")  # clareado p/ ler
        self.assertGreaterEqual(contrast_ratio(color, "#000000"), 4.5)
        # Personalizacao ja legivel e preservada exatamente.
        self.assertEqual(
            fastest_text_color({"fastest": "#00FF88"}), "#00FF88"
        )


class GainLossTests(unittest.TestCase):
    def test_enabled_by_default(self) -> None:
        self.assertTrue(gain_loss_enabled({}))
        self.assertTrue(gain_loss_enabled({"show_gain_loss": True}))
        self.assertTrue(gain_loss_enabled(None))

    def test_can_be_disabled(self) -> None:
        self.assertFalse(gain_loss_enabled({"show_gain_loss": False}))

    def test_shipped_defaults_on(self) -> None:
        defaults = _load_json("src/config/delta_v2_defaults.json")
        self.assertTrue(defaults["show_gain_loss"])
        widgets = _load_json("src/config/widgets.json")
        deltas = []

        def walk(node, path=""):
            if isinstance(node, dict):
                if path.rsplit("/", 1)[-1] == "delta":
                    deltas.append(node)
                for key, value in node.items():
                    walk(value, path + "/" + key)
            elif isinstance(node, list):
                for item in node:
                    walk(item, path)

        walk(widgets)
        self.assertTrue(deltas)
        for delta in deltas:
            self.assertTrue(delta["show_gain_loss"])


class DefaultsTests(unittest.TestCase):
    def test_standings_bigger_by_default(self) -> None:
        defaults = _load_json("src/config/standings_defaults.json")
        self.assertGreaterEqual(defaults["font_size"], 25)
        self.assertGreaterEqual(defaults["row_height"], 50)
        self.assertGreaterEqual(defaults["global_header_font_size"], 20)
        self.assertGreaterEqual(defaults["category_header_font_size"], 18)
        widgets = _load_json("src/config/widgets.json")
        standings = []

        def walk(node, path=""):
            if isinstance(node, dict):
                if path.rsplit("/", 1)[-1] == "standings":
                    standings.append(node)
                for key, value in node.items():
                    walk(value, path + "/" + key)
            elif isinstance(node, list):
                for item in node:
                    walk(item, path)

        walk(widgets)
        self.assertGreaterEqual(len(standings), 4)
        for config in standings:
            self.assertGreaterEqual(config["font_size"], 25)
            self.assertGreaterEqual(config["row_height"], 50)

    def test_map_class_colors_match_standings_reference(self) -> None:
        standings = _load_json("src/config/standings_defaults.json")
        track_map = _load_json("src/config/map_defaults.json")
        for key, color in track_map["class_colors"].items():
            self.assertEqual(
                color, standings["class_colors"][key], key
            )

    def test_weather_background_on_and_tempo_images_exist(self) -> None:
        defaults = _load_json("src/config/weather_defaults.json")
        self.assertTrue(defaults["show_background"])
        tempo = ROOT / "images" / "tempo"
        for filename in (
            "Sol.png", "Chuva.png", "noite.png", "nublado.png",
            "noite_nublada.png", "Pista.png", "gotas.png",
            "Pista_molhada.png",
        ):
            self.assertTrue((tempo / filename).is_file(), filename)

    def test_session_header_format(self) -> None:
        defaults = _load_json("src/config/delta_v2_defaults.json")
        labels = defaults["header_labels"]
        self.assertEqual(labels["air_temp"], "AIR")
        self.assertEqual(labels["track_temp"], "TRACK")
        self.assertEqual(labels["session_time"], "TIME LEFT")
        self.assertEqual(labels["session_type"], "SESSION")
        self.assertEqual(labels["day_time"], "DAY TIME")
        self.assertEqual(labels["track_state"], "STATE")
        self.assertEqual(labels["penalties"], "PEN")
        self.assertEqual(
            defaults["header_highlight_item"], "session_type"
        )


class UrlPageTests(unittest.TestCase):
    def test_index_uses_theme_tokens_and_escapes(self) -> None:
        page = index_html(["standings", "delta"], {})
        self.assertIn("/widget/standings", page)
        self.assertIn("/widget/delta", page)
        self.assertIn("#000000", page)  # fundo Alto contraste
        self.assertIn("#FFD21F", page)  # destaque Alto contraste
        self.assertIn("Segoe UI", page)

    def test_index_empty(self) -> None:
        self.assertIn("Nenhum widget", index_html([], {}))


class EditorStyleTests(unittest.TestCase):
    def test_group4_editors_use_shared_style(self) -> None:
        for relative in (
            "src/widget/radar/radar_editor.py",
            "src/widget/map/map_editor.py",
            "src/widget/flags/flags_editor.py",
            "src/widget/url/url_editor.py",
        ):
            source = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn("apply_editor_style", source, relative)


if __name__ == "__main__":
    unittest.main()

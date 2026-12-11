"""Cores do nome no Relative por relacao de voltas (logica pura)."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.widget.base.config_defaults import STANDINGS_COLOR_DEFAULTS

ROOT = Path(__file__).resolve().parents[2]


class RelativeLapColorTests(unittest.TestCase):
    def test_defaults_inverted_and_editable_keys_exist(self) -> None:
        # Invertidas a pedido da Joana: quem vai dar volta = vermelho,
        # quem vai receber a volta = azul.
        self.assertEqual(
            STANDINGS_COLOR_DEFAULTS["relative_lapping_name"], "#F04452"
        )
        self.assertEqual(
            STANDINGS_COLOR_DEFAULTS["relative_lapped_name"], "#268CFF"
        )

    def test_factory_catalog_mirrors_defaults(self) -> None:
        catalog = json.loads(
            (ROOT / "src/config/widgets.json").read_text(encoding="utf-8")
        )
        for section in (catalog["widgets"], catalog["defaults"]):
            colors = section["relative"]["colors"]
            self.assertEqual(colors["relative_lapping_name"], "#F04452")
            self.assertEqual(colors["relative_lapped_name"], "#268CFF")

    def test_widget_reads_configured_colors_and_editor_exposes_them(self) -> None:
        widget = (ROOT / "src/widget/relative/relative_widget.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('colors.get("relative_lapping_name"', widget)
        self.assertIn('colors.get("relative_lapped_name"', widget)
        editor = (
            ROOT / "src/widget/standings/standings_editor.py"
        ).read_text(encoding="utf-8")
        self.assertIn("Nome — vai dar volta em você", editor)
        self.assertIn("Nome — você vai dar volta nele", editor)

    def test_labels_translated_in_all_locales(self) -> None:
        for locale in ("de", "en", "es", "fr", "it", "ko", "pl", "zh_CN"):
            data = json.loads(
                (ROOT / f"src/i18n/locales/{locale}.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertIn("Nome — vai dar volta em você:", data, locale)
            self.assertIn("Nome — você vai dar volta nele:", data, locale)


if __name__ == "__main__":
    unittest.main()

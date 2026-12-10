"""Botao de cor preenchido em TODOS os editores (padrao do Standings).

Relato da Joana: Standings mostrava botoes cheios da cor com o codigo,
Delta mostrava botoes escuros so com o codigo em texto.
"""
from __future__ import annotations

import pathlib
import unittest

from src.widget.base.style import (
    color_button_stylesheet,
    contrast_ratio,
    parse_color_rgba,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]


class ColorButtonStylesheetTests(unittest.TestCase):
    def test_filled_with_current_color(self) -> None:
        css = color_button_stylesheet("#D81736")
        self.assertIn("background: #D81736", css)

    def test_code_readable_by_contrast_on_light_and_dark(self) -> None:
        for color in ("#FFFFFF", "#000000", "#FFD400", "#1265A8", "#058B12"):
            css = color_button_stylesheet(color)
            text = "#000000" if "color: #000000" in css else "#FFFFFF"
            self.assertGreaterEqual(contrast_ratio(text, color), 4.5, color)

    def test_alpha_shows_transparency(self) -> None:
        css = color_button_stylesheet("#801265A8")  # #AARRGGBB
        self.assertIn("rgba(18,101,168,128)", css)
        self.assertIn("#808080", css)

    def test_rgba_input(self) -> None:
        self.assertEqual(parse_color_rgba("rgba(1, 2, 3, 0.5)"), (1, 2, 3, 128))
        self.assertIn("rgba(1,2,3,128)", color_button_stylesheet("rgba(1,2,3,0.5)"))

    def test_invalid_color_not_faked(self) -> None:
        css = color_button_stylesheet("nao-e-cor")
        self.assertIn("background: transparent", css)
        self.assertIn("dashed", css)

    def test_parse_variants(self) -> None:
        self.assertEqual(parse_color_rgba("#FFF"), (255, 255, 255, 255))
        self.assertEqual(parse_color_rgba("#1265A8"), (18, 101, 168, 255))
        self.assertIsNone(parse_color_rgba("Fechar"))


class EveryEditorAuditedTests(unittest.TestCase):
    def test_every_color_editor_styles_its_buttons(self) -> None:
        editors = sorted(ROOT.glob("src/widget/*/*_editor.py"))
        self.assertTrue(editors)
        for editor in editors:
            text = editor.read_text(encoding="utf-8")
            if "QColorDialog" not in text:
                continue
            self.assertIn(
                "style_color_button", text,
                f"{editor.name} tem seletor de cor sem preenchimento padrao",
            )

    def test_polish_safety_net_present(self) -> None:
        style = (ROOT / "src/widget/base/style.py").read_text(encoding="utf-8")
        self.assertIn("parse_color_rgba(button.text().strip())", style)


if __name__ == "__main__":
    unittest.main()

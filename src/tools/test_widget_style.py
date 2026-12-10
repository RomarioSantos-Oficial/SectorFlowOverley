"""Testes puros da base visual compartilhada (sem QtGui)."""
from __future__ import annotations

import unittest

from src.ui.theme import get_theme
from src.widget.base.style import (
    CONTROL_MIN_HEIGHT,
    MIN_PANEL_OPACITY,
    PANEL_RADIUS,
    SPACING_SCALE,
    TYPE_SCALE,
    alert_band,
    clamp_fraction,
    class_color,
    class_token,
    contrast_ratio,
    editor_stylesheet,
    fit_pixmap_rect,
    font_spec,
    is_valid_color,
    legible_panel_opacity,
    meter_color,
    outline_color_for,
    readable_text_color,
    resolve_tokens,
    tabular_text_width,
    text_outline_offsets,
)


class ResolveTokensTests(unittest.TestCase):
    def test_empty_config_falls_back_to_default_theme(self) -> None:
        tokens = resolve_tokens({})
        theme = get_theme()
        self.assertEqual(tokens.background, theme["colors"]["background"])
        self.assertEqual(tokens.panel, theme["colors"]["panel"])
        self.assertEqual(tokens.accent, theme["colors"]["accent"])
        self.assertEqual(tokens.font_family, "Segoe UI")
        self.assertEqual(tokens.border_radius, PANEL_RADIUS)
        self.assertEqual(tokens.spacing, SPACING_SCALE)

    def test_none_and_invalid_config_fall_back(self) -> None:
        self.assertEqual(resolve_tokens(None).background, "#000000")
        self.assertEqual(resolve_tokens({"colors": "x"}).text, "#FFFFFF")

    def test_config_colors_win_over_theme(self) -> None:
        tokens = resolve_tokens(
            {"colors": {"background": "#101010", "accent": "#123456"}}
        )
        self.assertEqual(tokens.background, "#101010")
        self.assertEqual(tokens.accent, "#123456")

    def test_generic_aliases_recognize_applied_theme(self) -> None:
        # Config do Standings após aplicar o Broadcast: sem chaves exatas
        # de panel/border/accent, os aliases genéricos revelam o tema.
        broadcast = get_theme("broadcast")["colors"]
        tokens = resolve_tokens(
            {
                "colors": {
                    "background": broadcast["background"],
                    "row_background": broadcast["panel"],
                    "row_separator": broadcast["border"],
                    "header_line": broadcast["accent"],
                    "position_gain": broadcast["success"],
                    "energy_mid": broadcast["warning"],
                    "position_loss": broadcast["danger"],
                    "text": broadcast["text"],
                    "muted": broadcast["muted"],
                }
            }
        )
        self.assertEqual(tokens.panel, broadcast["panel"])
        self.assertEqual(tokens.border, broadcast["border"])
        self.assertEqual(tokens.accent, broadcast["accent"])
        self.assertEqual(tokens.success, broadcast["success"])
        self.assertEqual(tokens.warning, broadcast["warning"])
        self.assertEqual(tokens.danger, broadcast["danger"])

    def test_invalid_color_falls_back_to_theme(self) -> None:
        tokens = resolve_tokens({"colors": {"background": "preto", "text": 3}})
        self.assertEqual(tokens.background, "#000000")
        self.assertEqual(tokens.text, "#FFFFFF")

    def test_semantic_class_color_is_preserved(self) -> None:
        tokens = resolve_tokens(
            {"class_colors": {"HYPERCAR": "#D81736", "LMGT3": "#058B12"}}
        )
        self.assertEqual(tokens.class_hypercar, "#D81736")
        self.assertEqual(tokens.class_gt3, "#058B12")
        # Sem config, vale o token do tema padrão.
        self.assertEqual(
            resolve_tokens({}).class_hypercar,
            get_theme()["colors"]["class_hypercar"],
        )

    def test_font_and_radius_from_config(self) -> None:
        tokens = resolve_tokens(
            {"font_name": "Bahnschrift Condensed", "border_radius": 8}
        )
        self.assertEqual(tokens.font_family, "Bahnschrift Condensed")
        self.assertEqual(tokens.border_radius, 8.0)
        nested = resolve_tokens({"font": {"family": "Arial"}})
        self.assertEqual(nested.font_family, "Arial")
        broken = resolve_tokens({"border_radius": "grande"})
        self.assertEqual(broken.border_radius, PANEL_RADIUS)

    def test_explicit_theme_is_only_the_fallback(self) -> None:
        tokens = resolve_tokens(
            {"colors": {"background": "#101010"}}, theme_id="broadcast"
        )
        self.assertEqual(tokens.background, "#101010")
        self.assertEqual(tokens.panel, get_theme("broadcast")["colors"]["panel"])


class ClassTokenTests(unittest.TestCase):
    def test_known_classes(self) -> None:
        self.assertEqual(class_token("HYPERCAR"), "class_hypercar")
        self.assertEqual(class_token("LMH"), "class_hypercar")
        self.assertEqual(class_token("LMP2"), "class_lmp2")
        self.assertEqual(class_token("LMGT3"), "class_gt3")
        self.assertEqual(class_token("GTE"), "class_gt3")
        self.assertEqual(class_token("LMP2_ELMS"), "class_p2e")
        self.assertEqual(class_token("P2E"), "class_p2e")
        self.assertEqual(class_token("Innovative"), "class_ic")
        self.assertEqual(class_token("Garage 56"), "class_ic")
        self.assertEqual(class_token("INV"), "class_ic")

    def test_classes_without_token_use_neutral_fallback(self) -> None:
        tokens = resolve_tokens({})
        for name in ("LMP3", "LMGT4", "", None, "desconhecida"):
            self.assertIsNone(class_token(name))
            self.assertEqual(class_color(name, tokens), tokens.muted)

    def test_class_color_preserves_configured_semantic_color(self) -> None:
        tokens = resolve_tokens({})
        config = {"class_colors": {"LMP3": "#8548F6"}}
        self.assertEqual(class_color("LMP3", tokens, config), "#8548F6")
        self.assertEqual(
            class_color("LMP2", tokens), get_theme()["colors"]["class_lmp2"]
        )


class AlertBandTests(unittest.TestCase):
    def test_bands(self) -> None:
        self.assertEqual(alert_band(0.0), "success")
        self.assertEqual(alert_band(0.69), "success")
        self.assertEqual(alert_band(0.70), "warning")
        self.assertEqual(alert_band(0.89), "warning")
        self.assertEqual(alert_band(0.90), "danger")
        self.assertEqual(alert_band(1.5), "danger")
        self.assertEqual(alert_band("x"), "success")

    def test_inverted_band_for_remaining_level(self) -> None:
        self.assertEqual(alert_band(1.0, invert=True), "success")
        self.assertEqual(alert_band(0.05, invert=True), "danger")

    def test_meter_color_uses_tokens(self) -> None:
        tokens = resolve_tokens({})
        self.assertEqual(meter_color(0.1, tokens), tokens.success)
        self.assertEqual(meter_color(0.8, tokens), tokens.warning)
        self.assertEqual(meter_color(0.95, tokens), tokens.danger)

    def test_clamp_fraction(self) -> None:
        self.assertEqual(clamp_fraction(-1), 0.0)
        self.assertEqual(clamp_fraction(2), 1.0)
        self.assertEqual(clamp_fraction(None), 0.0)


class TypographyTests(unittest.TestCase):
    def test_hierarchy_roles(self) -> None:
        header = font_spec("header_title")
        self.assertTrue(header.uppercase)
        self.assertGreater(header.letter_spacing, 0)
        self.assertGreaterEqual(header.weight, 700)
        value = font_spec("value")
        self.assertTrue(value.tabular)
        self.assertGreater(value.pixel_size, header.pixel_size)
        self.assertEqual(font_spec("secondary").color_token, "muted")
        self.assertTrue(font_spec("numeric").tabular)

    def test_scale_and_unknown_role(self) -> None:
        self.assertAlmostEqual(
            font_spec("value", scale=2.0).pixel_size,
            TYPE_SCALE["value"]["pixel_size"] * 2,
        )
        self.assertEqual(font_spec("inexistente").role, "label")
        self.assertEqual(font_spec("value", pixel_size=40).pixel_size, 40.0)

    def test_tabular_width_grows_with_digits(self) -> None:
        self.assertLess(
            tabular_text_width("1:23.4", 20), tabular_text_width("12:34.56", 20)
        )
        # Dígitos tabulares: mesma largura trocando o algarismo.
        self.assertEqual(
            tabular_text_width("111", 20), tabular_text_width("888", 20)
        )
        self.assertEqual(tabular_text_width("", 20), 0.0)


class GeometryAndContrastTests(unittest.TestCase):
    def test_fit_pixmap_preserves_aspect_and_centers(self) -> None:
        x, y, width, height = fit_pixmap_rect((0, 0, 100, 50), 200, 50)
        self.assertEqual((width, height), (100.0, 25.0))
        self.assertEqual((x, y), (0.0, 12.5))
        # Logo alto encolhe pela altura em vez de distorcer/cortar.
        x, y, width, height = fit_pixmap_rect((10, 10, 72, 40), 30, 120)
        self.assertEqual(height, 40.0)
        self.assertEqual(width, 10.0)
        self.assertAlmostEqual(x + width / 2, 46.0)

    def test_fit_pixmap_padding(self) -> None:
        _x, _y, width, height = fit_pixmap_rect(
            (0, 0, 100, 100), 100, 100, padding=10
        )
        self.assertEqual((width, height), (80.0, 80.0))

    def test_readable_text_color(self) -> None:
        tokens = resolve_tokens({})
        self.assertEqual(readable_text_color("#000000", tokens), tokens.text)
        self.assertEqual(readable_text_color("#FFFFFF", tokens), tokens.background)
        self.assertEqual(readable_text_color("invalida", tokens), tokens.text)

    def test_is_valid_color(self) -> None:
        self.assertTrue(is_valid_color("#FFD21F"))
        self.assertTrue(is_valid_color("#FFF"))
        self.assertFalse(is_valid_color("FFD21F"))
        self.assertFalse(is_valid_color(None))


class EditorStylesheetTests(unittest.TestCase):
    def test_stylesheet_comes_from_tokens(self) -> None:
        tokens = resolve_tokens(
            {"colors": {"background": "#0A101C", "accent": "#00C2FF"}}
        )
        sheet = editor_stylesheet(tokens)
        self.assertIn("#0A101C", sheet)
        self.assertIn("#00C2FF", sheet)
        self.assertIn("QDialog#sectorflowEditor", sheet)
        self.assertIn("QGroupBox", sheet)
        self.assertIn("QTabBar::tab:selected", sheet)
        self.assertGreaterEqual(CONTROL_MIN_HEIGHT, 28)


class LegibilityTests(unittest.TestCase):
    """Legibilidade sobre qualquer fundo do jogo (bug do Weather)."""

    def test_panel_opacity_floor_when_enabled(self) -> None:
        self.assertEqual(legible_panel_opacity(0.0), MIN_PANEL_OPACITY)
        self.assertEqual(legible_panel_opacity(0.72), MIN_PANEL_OPACITY)
        self.assertEqual(legible_panel_opacity(0.95), 0.95)
        self.assertEqual(legible_panel_opacity(2.0), 1.0)
        self.assertEqual(legible_panel_opacity("x"), MIN_PANEL_OPACITY)
        self.assertEqual(legible_panel_opacity(None), MIN_PANEL_OPACITY)
        self.assertGreaterEqual(MIN_PANEL_OPACITY, 0.85)

    def test_disabled_panel_stays_off(self) -> None:
        # Fundo desligado explicitamente pelo usuário é respeitado;
        # quem garante a leitura nesse caso é o contorno do texto.
        self.assertEqual(legible_panel_opacity(1.0, enabled=False), 0.0)
        self.assertEqual(legible_panel_opacity(0.5, enabled=False), 0.0)

    def test_outline_color_separates_from_unknown_background(self) -> None:
        # Texto claro/saturado (incl. ganho/perda) -> contorno preto.
        for color in ("#FFFFFF", "#FFD21F", "#00FF88", "#FF3B45", "#E8E8E8"):
            self.assertEqual(outline_color_for(color), "#000000", color)
        # Só texto bem escuro ganha contorno branco.
        self.assertEqual(outline_color_for("#000000"), "#FFFFFF")
        self.assertEqual(outline_color_for("#1A1A1A"), "#FFFFFF")
        self.assertEqual(outline_color_for("invalida"), "#000000")

    def test_text_outline_offsets_scale_with_floor_and_cap(self) -> None:
        small = text_outline_offsets(8)
        self.assertEqual(len(small), 8)
        self.assertEqual(max(abs(dx) for dx, _ in small), 1.0)
        medium = text_outline_offsets(28)
        self.assertAlmostEqual(max(abs(dx) for dx, _ in medium), 1.68)
        huge = text_outline_offsets(200)
        self.assertEqual(max(abs(dx) for dx, _ in huge), 2.5)
        self.assertEqual(len(text_outline_offsets("x")), 8)

    def test_contrast_ratio(self) -> None:
        self.assertAlmostEqual(contrast_ratio("#FFFFFF", "#000000"), 21.0, places=1)
        self.assertAlmostEqual(contrast_ratio("#FFFFFF", "#FFFFFF"), 1.0)
        self.assertEqual(contrast_ratio("x", "#000000"), 1.0)
        # Branco sobre asfalto claro é ilegível sem painel/contorno...
        self.assertLess(contrast_ratio("#FFFFFF", "#C8C8C8"), 2.0)
        # ...e o contorno preto resolve sobre o mesmo fundo.
        self.assertGreater(contrast_ratio("#000000", "#C8C8C8"), 7.0)
        # Texto do tema padrão sobre o painel padrão lê de relance.
        tokens = resolve_tokens({})
        self.assertGreater(contrast_ratio(tokens.text, tokens.panel), 7.0)
        self.assertGreater(contrast_ratio(tokens.muted, tokens.panel), 4.5)


if __name__ == "__main__":
    unittest.main()

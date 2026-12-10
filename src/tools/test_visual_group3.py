"""Testes puros do grupo 3 da fase visual (sem QtGui).

Tyres/Battery/Damage/Weather legiveis sobre qualquer fundo e o anuncio
de volta mais rapida em faixa roxa: helpers de cor/opacidade, defaults
legiveis e a cor semantica do fastest fora da recoloreacao de tema.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.ui.theme import COLOR_KEY_TOKENS, apply_theme_to_widget_config, get_theme
from src.widget.base.style import (
    MIN_PANEL_OPACITY,
    contrast_ratio,
    legible_panel_opacity,
    readable_text_color,
    resolve_tokens,
    rgba_css,
)
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Carrega delta_models direto do arquivo: o __init__ do pacote importa o
# editor (QtGui), indisponivel no Linux de testes puros.
import importlib.util
import sys

_spec = importlib.util.spec_from_file_location(
    "delta_models", PROJECT_ROOT / "src/widget/delta/delta_models.py"
)
_models = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _models
_spec.loader.exec_module(_models)
FASTEST_LAP_PURPLE = _models.FASTEST_LAP_PURPLE
fastest_strip_color = _models.fastest_strip_color


def _load(name: str) -> dict:
    return json.loads(
        (PROJECT_ROOT / "src" / "config" / name).read_text(encoding="utf-8")
    )


class RgbaCssTests(unittest.TestCase):
    def test_hex_to_rgba(self) -> None:
        self.assertEqual(rgba_css("#000000", 0.94), "rgba(0, 0, 0, 0.940)")
        self.assertEqual(rgba_css("#FFAA00", 1.0), "rgba(255, 170, 0, 1.000)")

    def test_alpha_hex_multiplies_opacity(self) -> None:
        # #AARRGGBB com alfa 0x80 (~0.502) x 0.5 ~= 0.251.
        self.assertEqual(rgba_css("#80000000", 0.5), "rgba(0, 0, 0, 0.251)")

    def test_invalid_color_falls_back_to_black(self) -> None:
        self.assertEqual(rgba_css("nope", 0.9), "rgba(0, 0, 0, 0.900)")
        self.assertEqual(rgba_css(None), "rgba(0, 0, 0, 1.000)")

    def test_weather_panel_opacity_never_below_floor(self) -> None:
        # O painel do Weather usa legible_panel_opacity(0.94): mesmo um
        # pedido baixo nao lava sobre asfalto claro.
        self.assertGreaterEqual(legible_panel_opacity(0.94), MIN_PANEL_OPACITY)
        self.assertEqual(legible_panel_opacity(0.2), MIN_PANEL_OPACITY)


class WeatherDefaultsTests(unittest.TestCase):
    def test_background_on_by_default_and_opacity_high(self) -> None:
        defaults = _load("weather_defaults.json")
        self.assertTrue(defaults["show_background"])
        self.assertGreaterEqual(defaults["opacity"], MIN_PANEL_OPACITY)

    def test_widgets_json_weather_background_on(self) -> None:
        widgets = _load("widgets.json")
        self.assertTrue(widgets["widgets"]["weather"]["show_background"])
        self.assertTrue(widgets["defaults"]["weather"]["show_background"])
        for profile in widgets["profiles"].values():
            self.assertTrue(profile["widgets"]["weather"]["show_background"])


class FastestLapStripTests(unittest.TestCase):
    def test_semantic_purple_with_white_text_contrast(self) -> None:
        self.assertEqual(fastest_strip_color({}), FASTEST_LAP_PURPLE)
        self.assertGreaterEqual(
            contrast_ratio("#FFFFFF", FASTEST_LAP_PURPLE), 7.0
        )
        tokens = resolve_tokens({})
        self.assertEqual(
            readable_text_color(FASTEST_LAP_PURPLE, tokens), "#FFFFFF"
        )

    def test_theme_accent_remnant_does_not_paint_strip(self) -> None:
        # Config antiga recoloreada pelo Alto contraste/Broadcast.
        for accent in ("#FFD21F", "#00C2FF", "#FFFFFF"):
            self.assertEqual(
                fastest_strip_color({"fastest": accent}),
                FASTEST_LAP_PURPLE,
            )

    def test_custom_color_and_section_border_win(self) -> None:
        self.assertEqual(
            fastest_strip_color({"fastest": "#B51B69"}), "#B51B69"
        )
        self.assertEqual(
            fastest_strip_color(
                {"fastest": "#FFD21F"}, {"border": "#7B2FF7"}
            ),
            "#7B2FF7",
        )
        # Fundo da secao personalizado (fora do padrao antigo) vence.
        self.assertEqual(
            fastest_strip_color(
                {"fastest": "#FFD21F"},
                {"background": "#123456", "border": "#7B2FF7"},
            ),
            "#123456",
        )
        self.assertEqual(
            fastest_strip_color(
                {}, {"background": "#0E1319", "border": "#6036AE"}
            ),
            FASTEST_LAP_PURPLE,
        )

    def test_fastest_is_semantic_not_theme_recolored(self) -> None:
        self.assertNotIn("fastest", COLOR_KEY_TOKENS)
        self.assertNotIn("fastest_panel", COLOR_KEY_TOKENS)
        config = {
            "colors": {
                "fastest": FASTEST_LAP_PURPLE,
                "fastest_panel": FASTEST_LAP_PURPLE,
                "accent": "#000000",
            }
        }
        result = apply_theme_to_widget_config(
            config, get_theme("broadcast"), explicit=True
        )
        self.assertEqual(result["colors"]["fastest"], FASTEST_LAP_PURPLE)
        self.assertEqual(
            result["colors"]["fastest_panel"], FASTEST_LAP_PURPLE
        )
        # Chave generica continua recoloreando na troca explicita.
        self.assertEqual(
            result["colors"]["accent"],
            get_theme("broadcast")["colors"]["accent"],
        )

    def test_defaults_carry_semantic_purple(self) -> None:
        defaults = _load("delta_v2_defaults.json")
        self.assertEqual(defaults["colors"]["fastest"], FASTEST_LAP_PURPLE)
        widgets = _load("widgets.json")
        self.assertEqual(
            widgets["widgets"]["delta"]["colors"]["fastest"],
            FASTEST_LAP_PURPLE,
        )


class TyresReadableTextTests(unittest.TestCase):
    def test_text_on_thermal_colors_has_contrast(self) -> None:
        # Cores termicas semanticas dos defaults: o texto escolhido pela
        # base (preto no amarelo quente, branco nas demais) contrasta.
        defaults = _load("tyres_defaults.json")
        tokens = resolve_tokens(defaults)
        for key in (
            "tyre_cold", "tyre_optimal", "tyre_warm", "tyre_hot",
            "brake_cold", "brake_optimal", "brake_hot", "brake_critical",
        ):
            background = defaults["colors"][key]
            text = readable_text_color(background, tokens)
            self.assertGreaterEqual(
                contrast_ratio(text, background), 3.5, key
            )
        self.assertEqual(
            readable_text_color(
                defaults["colors"]["tyre_warm"], tokens
            ),
            tokens.background,
        )


if __name__ == "__main__":
    unittest.main()

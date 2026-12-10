from __future__ import annotations

import copy
import unittest

from src.ui.theme import (
    DEFAULT_THEME_ID,
    apply_theme_to_widget_config,
    apply_theme_to_widgets,
    get_theme,
    load_catalog,
    resolve_theme_id,
    theme_items,
    validate_catalog,
)


class ThemeCatalogTests(unittest.TestCase):
    def test_catalog_is_valid_and_default_is_high_contrast(self) -> None:
        catalog = load_catalog()
        self.assertEqual(catalog["default_theme"], "alto_contraste")
        self.assertEqual(DEFAULT_THEME_ID, "alto_contraste")
        self.assertEqual(
            {theme_id for theme_id, _name in theme_items(catalog)},
            {"alto_contraste", "sectorflow_dark", "broadcast", "minimalista"},
        )
        # O tema padrão aparece primeiro na lista do seletor.
        self.assertEqual(theme_items(catalog)[0][0], "alto_contraste")

    def test_invalid_catalog_is_rejected(self) -> None:
        catalog = load_catalog()
        broken = copy.deepcopy(catalog)
        broken["themes"]["alto_contraste"]["colors"]["accent"] = "amarelo"
        with self.assertRaises(ValueError):
            validate_catalog(broken)
        broken_default = copy.deepcopy(catalog)
        broken_default["default_theme"] = "inexistente"
        with self.assertRaises(ValueError):
            validate_catalog(broken_default)

    def test_unknown_theme_falls_back_to_high_contrast(self) -> None:
        self.assertEqual(resolve_theme_id("nao_existe"), "alto_contraste")
        self.assertEqual(resolve_theme_id(""), "alto_contraste")
        self.assertEqual(resolve_theme_id(None), "alto_contraste")
        self.assertEqual(get_theme("nao_existe")["id"], "alto_contraste")
        self.assertEqual(get_theme("broadcast")["id"], "broadcast")


class ApplyThemeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = {
            "enabled": True,
            "font_name": "Arial",
            "border_radius": 8,
            "colors": {
                "background": "#090D12",
                "panel": "#12171D",
                "border": "#26303A",
                "text": "#F4F6F8",
                "muted": "#A7B0BA",
                "accent": "#8B4DFF",
                "gain": "#55D98A",
                "warning": "#FFC400",
                "loss": "#FF5E6B",
                "HYPERCAR": "#E5222B",
                # Cores semânticas: nunca devem ser achatadas pelo tema.
                "yellow_bg": "#FFEA00",
                "tyre_hot": "#C62828",
                "player_background": "#B51B69",
            },
        }

    def test_apply_high_contrast_tokens(self) -> None:
        themed = apply_theme_to_widget_config(self.config, get_theme())
        colors = themed["colors"]
        self.assertEqual(colors["background"], "#000000")
        self.assertEqual(colors["panel"], "#1A1A1A")
        self.assertEqual(colors["border"], "#FFFFFF")
        self.assertEqual(colors["text"], "#FFFFFF")
        self.assertEqual(colors["muted"], "#E8E8E8")
        self.assertEqual(colors["accent"], "#FFD21F")
        self.assertEqual(colors["gain"], "#00FF88")
        self.assertEqual(colors["warning"], "#FFD21F")
        self.assertEqual(colors["loss"], "#FF3B45")
        self.assertEqual(colors["HYPERCAR"], "#FF3B45")
        self.assertEqual(themed["font_name"], "Segoe UI")
        self.assertEqual(themed["border_radius"], 12)
        # Semânticas intactas e original não alterado.
        self.assertEqual(colors["yellow_bg"], "#FFEA00")
        self.assertEqual(colors["tyre_hot"], "#C62828")
        self.assertEqual(colors["player_background"], "#B51B69")
        self.assertEqual(self.config["colors"]["background"], "#090D12")

    def test_user_override_is_preserved(self) -> None:
        themed = apply_theme_to_widget_config(
            self.config,
            get_theme("broadcast"),
            user_overrides={"colors.text", "font_name"},
        )
        self.assertEqual(themed["colors"]["text"], "#F4F6F8")
        self.assertEqual(themed["font_name"], "Arial")
        self.assertEqual(themed["colors"]["background"], "#0A101C")

    def test_manual_change_since_baseline_is_preserved(self) -> None:
        widgets = {"delta": copy.deepcopy(self.config)}
        themed, baseline = apply_theme_to_widgets(widgets, get_theme())
        self.assertEqual(themed["delta"]["colors"]["accent"], "#FFD21F")
        # Usuário personaliza o destaque depois de aplicar o tema.
        themed["delta"]["colors"]["accent"] = "#123456"
        rethemed, _new_baseline = apply_theme_to_widgets(
            themed, get_theme("sectorflow_dark"), baselines=baseline
        )
        # A personalização vence; o restante troca de tema normalmente.
        self.assertEqual(rethemed["delta"]["colors"]["accent"], "#123456")
        self.assertEqual(rethemed["delta"]["colors"]["background"], "#090D12")
        self.assertEqual(rethemed["delta"]["colors"]["text"], "#F4F6F8")


if __name__ == "__main__":
    unittest.main()

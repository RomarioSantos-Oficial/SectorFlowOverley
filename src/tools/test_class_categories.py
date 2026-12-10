"""Categorias IC (Innovative/Camaro) e P2E (LMP2 do ELMS).

Pedido da Joana: o Chevrolet Camaro ZL1 da NASCAR sai de "Garage 56"
para a categoria Innovative com sigla IC, e os LMP2 do ELMS se
diferenciam dos do WEC com a sigla P2E (WEC mantem LMP2). A distincao
usa a fonte atual: a classe chega como ``LMP2_ELMS`` e o catalogo de
veiculos traz ``ELMS 2025/2026, LMP2_ELMS, Oreca 07`` contra
``WEC ..., LMP2, Oreca 07``; sem marcador ELMS, o fallback e LMP2.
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


_classes = _load("widget_classes", "src/widget/base/classes.py")
canonical_class = _classes.canonical_class
class_key_for = _classes.class_key_for
class_display_name = _classes.class_display_name


class InnovativeTests(unittest.TestCase):
    def test_camaro_is_innovative_ic(self) -> None:
        for value in (
            "Innovative",
            "INNOVATIVE",
            "Garage 56",
            "INV",
            "IC",
            "UNKNOWN Hendrick Motorsport 2023 #24",
            "Innovative Chevrolet Camaro ZL1",
            "WEC 2023, Innovative, Chevrolet Camaro ZL1",
        ):
            with self.subTest(value=value):
                key, display, _color = canonical_class(value, {})
                self.assertEqual(key, "IC")
                self.assertEqual(display, "Innovative")

    def test_ic_has_own_consistent_color(self) -> None:
        self.assertEqual(canonical_class("Innovative", {})[2], "#5A5B5D")
        # Cor personalizada antiga (INV) continua valendo.
        self.assertEqual(
            canonical_class("Innovative", {"class_colors": {"INV": "#123456"}})[2],
            "#123456",
        )
        self.assertEqual(
            canonical_class("Innovative", {"class_colors": {"IC": "#654321"}})[2],
            "#654321",
        )


class Lmp2ElmsTests(unittest.TestCase):
    def test_elms_is_p2e_and_wec_stays_lmp2(self) -> None:
        for value in (
            "LMP2_ELMS",
            "LMP2 ELMS",
            "ELMS 2025, LMP2_ELMS, Oreca 07",
            "P2E",
        ):
            with self.subTest(value=value):
                key, display, _color = canonical_class(value, {})
                self.assertEqual(key, "P2E")
                self.assertEqual(display, "P2E")
        for value in ("LMP2", "WEC 2025, LMP2, Oreca 07", "LMP2 Oreca 07"):
            with self.subTest(value=value):
                key, display, _color = canonical_class(value, {})
                self.assertEqual(key, "LMP2")
                self.assertEqual(display, "LMP2")

    def test_p2e_color_differs_from_lmp2(self) -> None:
        self.assertNotEqual(
            canonical_class("LMP2_ELMS", {})[2],
            canonical_class("LMP2", {})[2],
        )
        # Sem cor propria configurada, herda a cor antiga do LMP2.
        self.assertEqual(
            canonical_class(
                "LMP2_ELMS", {"class_colors": {"LMP2": "#123456"}}
            )[2],
            "#123456",
        )

    def test_elms_gt3_is_not_p2e(self) -> None:
        key, _display, _color = canonical_class(
            "ELMS 2025, GT3, Ferrari 296 LMGT3", {}
        )
        self.assertEqual(key, "LMGT3")

    def test_other_classes_unchanged(self) -> None:
        self.assertEqual(class_key_for("Hypercar"), "HYPERCAR")
        self.assertEqual(class_key_for("LMP3"), "LMP3")
        self.assertEqual(class_key_for("LMGT3"), "LMGT3")
        self.assertEqual(class_display_name("Garage 56"), "Innovative")


class CatalogTests(unittest.TestCase):
    def test_vehicle_catalog_supports_the_distinction(self) -> None:
        catalog = json.loads(
            (ROOT / "data/vehicle_catalog/lmu_vehicles.json").read_text(
                encoding="utf-8"
            )
        )
        models = [str(item.get("model", "")) for item in catalog.values()]
        self.assertTrue(any("LMP2_ELMS" in model for model in models))
        self.assertTrue(any(", LMP2," in model for model in models))
        camaro = [m for m in models if "Camaro" in m]
        self.assertTrue(camaro)
        for model in camaro:
            self.assertEqual(class_key_for(model), "IC")

    def test_default_configs_have_ic_and_p2e_colors(self) -> None:
        for relative in (
            "src/config/standings_defaults.json",
            "src/config/map_defaults.json",
        ):
            config = json.loads((ROOT / relative).read_text(encoding="utf-8"))
            self.assertIn("IC", config["class_colors"], relative)
            self.assertIn("P2E", config["class_colors"], relative)


if __name__ == "__main__":
    unittest.main()

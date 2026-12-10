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
driver_class_text = _classes.driver_class_text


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


class CamaroVariationsMapTests(unittest.TestCase):
    """Todos os Camaro sao IC tambem no mapa (relato da Joana).

    Nos prints todos os carros eram Camaro IC e mesmo assim as
    bolinhas saiam de cores diferentes: com campos diferentes
    preenchidos por carro, o texto concatenado caia fora das regras
    ("IC Hendrick...", "Chevrolet ZL1") e virava cor padrao.
    """

    CAMARO_TEXTS = (
        "Innovative Chevrolet Camaro ZL1",
        "Garage 56 Hendrick Motorsport",
        "Garage56",
        "IC Hendrick Motorsport",
        "INV Hendrick Motorsport",
        "IC Chevrolet",
        "Chevrolet Camaro",
        "Chevrolet ZL1",
        "Camaro ZL1",
        "ZL1",
        "NASCAR Cup Series",
        "UNKNOWN Hendrick Motorsport 2023 #24",
        "UNKNOWN Hendrick Motorsport 2023 #24:GRG",
        "WEC 2023, Innovative, Chevrolet Camaro ZL1",
    )

    def test_every_camaro_variation_is_ic_with_ic_color(self) -> None:
        for value in self.CAMARO_TEXTS:
            with self.subTest(value=value):
                self.assertEqual(
                    canonical_class(value, {}),
                    ("IC", "Innovative", "#5A5B5D"),
                )

    def test_map_marker_same_ic_color_for_every_camaro_state(self) -> None:
        sys.path.insert(0, str(ROOT))
        from src.widget.map.map_motion import marker_colors

        for value in self.CAMARO_TEXTS:
            for state in (
                {},
                {"is_player": True},
                {"lap_difference": 1},
                {"lap_difference": -2},
                {"in_pit": True},
                {"under_yellow": True},
                {"flag": 6},
            ):
                with self.subTest(value=value, state=state):
                    colors = marker_colors(value, {}, **state)
                    self.assertEqual(colors.fill, "#5A5B5D")
                    self.assertEqual(colors.outline, "#5A5B5D")

    def test_map_and_standings_classify_same_car_the_same(self) -> None:
        from types import SimpleNamespace

        cars = [
            # (classe, equipe, veiculo, arquivo, catalogo, esperado)
            ("Innovative", "Hendrick Motorsport", "Chevrolet Camaro ZL1", "", "", "IC"),
            ("Garage 56", "Hendrick Motorsport", "", "", "", "IC"),
            ("IC", "Hendrick Motorsport", "", "", "", "IC"),
            ("UNKNOWN", "", "Chevrolet ZL1", "", "", "IC"),
            ("UNKNOWN", "", "", "hendrickmotorsport202324grg.veh",
             "WEC 2023, Innovative, Chevrolet Camaro ZL1", "IC"),
            ("LMP2_ELMS", "United Autosports", "Oreca 07", "", "", "P2E"),
            ("LMP2", "United Autosports", "Oreca 07", "", "", "LMP2"),
            ("Hypercar", "Toyota Gazoo Racing", "GR010", "", "", "HYPERCAR"),
            ("LMGT3", "Manthey", "Porsche 911 GT3 R", "", "", "LMGT3"),
        ]
        for cls, team, vehicle, filename, catalog, expected in cars:
            driver = SimpleNamespace(
                vehicle_class=cls,
                team_name=team,
                vehicle_name=vehicle,
                vehicle_filename=filename,
            )
            with self.subTest(vehicle=vehicle, cls=cls):
                # Mapa: sem catalogo. Standings: com catalogo.
                self.assertEqual(
                    class_key_for(driver_class_text(driver)), expected
                )
                self.assertEqual(
                    class_key_for(driver_class_text(driver, catalog)),
                    expected,
                )


if __name__ == "__main__":
    unittest.main()

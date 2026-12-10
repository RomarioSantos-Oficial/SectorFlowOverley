from __future__ import annotations

import unittest

from src.ui.icons import (
    ICON_NAMES,
    WEATHER_STATE_ICONS,
    icon_name_for_weather_state,
    manufacturer_initials,
)


class IconTests(unittest.TestCase):
    def test_weather_states_map_to_vector_icons(self) -> None:
        for state, icon in WEATHER_STATE_ICONS.items():
            self.assertIn(icon, ICON_NAMES)
            self.assertEqual(icon_name_for_weather_state(state), icon)

    def test_unknown_weather_state_falls_back_to_cloud(self) -> None:
        self.assertEqual(icon_name_for_weather_state("desconhecido"), "cloud")

    def test_manufacturer_initials(self) -> None:
        self.assertEqual(manufacturer_initials("Aston Martin"), "AM")
        self.assertEqual(manufacturer_initials("Isotta_Fraschini"), "IF")
        self.assertEqual(manufacturer_initials("Porsche"), "PO")
        self.assertEqual(manufacturer_initials(""), "?")


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from src.ui.performance import (
    Diagnostics,
    effective_interval,
    normalize_fps,
    weather_should_update,
)


class PerformanceTests(unittest.TestCase):
    def test_normalize_fps(self) -> None:
        self.assertEqual(normalize_fps(30), 30)
        self.assertEqual(normalize_fps("120"), 120)
        self.assertEqual(normalize_fps(999), 60)
        self.assertEqual(normalize_fps(None), 60)

    def test_effective_interval_respects_budget(self) -> None:
        self.assertAlmostEqual(effective_interval(0.0, 60), 1 / 60)
        self.assertAlmostEqual(effective_interval(0.01, 30), 1 / 30)
        self.assertAlmostEqual(effective_interval(0.5, 120), 0.5)

    def test_low_consumption_halves_expensive_widgets(self) -> None:
        self.assertAlmostEqual(
            effective_interval(0.1, 60, True, "standings"), 0.2
        )
        self.assertAlmostEqual(
            effective_interval(0.1, 60, True, "weather"), 0.1
        )

    def test_diagnostics_hz_and_render(self) -> None:
        diag = Diagnostics(window_s=2.0)
        for i in range(21):
            diag.record_session(now=i * 0.05)
        self.assertAlmostEqual(diag.telemetry_hz(now=1.0), 20.0, places=1)
        diag.record_render("standings", 4.0)
        diag.record_render("standings", 6.0)
        self.assertAlmostEqual(diag.average_render_ms("standings"), 5.0)
        self.assertIn("Hz", diag.summary(now=1.0))


if __name__ == "__main__":
    unittest.main()

class WeatherUpdatePolicyTests(unittest.TestCase):
    def test_weather_updates_in_edit_mode_and_url_sharing(self) -> None:
        # Publicado na rede, oculto localmente, em modo editar: atualiza.
        self.assertTrue(
            weather_should_update(
                enabled=False,
                visible=False,
                url_client_active=True,
                edit_mode=True,
            )
        )
        # Fase B: desativado sem cliente de rede nao consome, nem em
        # modo editar; a excecao e so o publicado com cliente ativo.
        self.assertFalse(
            weather_should_update(
                enabled=False,
                visible=False,
                url_client_active=False,
                edit_mode=True,
            )
        )
        self.assertTrue(
            weather_should_update(
                enabled=True,
                visible=False,
                url_client_active=False,
                edit_mode=False,
            )
        )
        self.assertFalse(
            weather_should_update(
                enabled=False,
                visible=False,
                url_client_active=False,
                edit_mode=False,
            )
        )

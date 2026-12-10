from __future__ import annotations

import unittest

from src.widget.input_trace import InputTrace
from src.widget.spotter import SpotterVoice, spotter_messages
from src.widget.strategy import pit_strategy


class StrategyTests(unittest.TestCase):
    def test_fuel_limiting(self) -> None:
        result = pit_strategy(
            fuel_l=30.0, fuel_per_lap_l=3.0, laps_remaining=25.0,
            reserve_laps=1.0,
        )
        self.assertEqual(result.limiting_factor, "combustível")
        self.assertAlmostEqual(result.laps_until_pit, 9.0)
        self.assertAlmostEqual(result.fuel_to_add_l, 48.0)
        self.assertGreaterEqual(result.stops_needed, 1)

    def test_energy_and_tyres_can_limit(self) -> None:
        result = pit_strategy(
            fuel_l=90.0, fuel_per_lap_l=3.0, laps_remaining=20.0,
            energy_pct=30.0, energy_per_lap_pct=5.0,
            tyre_wear_pct=80.0, tyre_wear_per_lap_pct=2.0,
        )
        self.assertEqual(result.limiting_factor, "energia")

    def test_no_data_no_guess(self) -> None:
        result = pit_strategy(fuel_l=None, fuel_per_lap_l=None,
                              laps_remaining=None)
        self.assertIsNone(result.laps_until_pit)


class SpotterTests(unittest.TestCase):
    def test_priority_order(self) -> None:
        messages = spotter_messages(car_left=True, yellow_flag=True,
                                    fuel_laps=1.0)
        self.assertEqual(messages[0].priority, 3)
        self.assertTrue(any("esquerda" in m.text for m in messages))

    def test_voice_disabled_by_default(self) -> None:
        voice = SpotterVoice()
        self.assertFalse(voice.speak(spotter_messages(car_left=True)[0]))


class InputTraceTests(unittest.TestCase):
    def test_overlap_and_clamp(self) -> None:
        trace = InputTrace(max_samples=10)
        trace.add(1.5, 0.5)
        trace.add(0.0, 1.0)
        self.assertEqual(trace.samples[0].throttle, 1.0)
        self.assertAlmostEqual(trace.overlap_pct(), 50.0)


if __name__ == "__main__":
    unittest.main()

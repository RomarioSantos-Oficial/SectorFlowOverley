"""Estado da pista unico: standings, relative e delta concordam.

Print da Joana (2026-12-22): standings "Wet" e delta "DAMP" ao mesmo
tempo, porque cada widget tinha limiares proprios sobre os mesmos
dados (Wet com 22% de agua no standings, so com 28% no delta).
Agora os dois chamam base/track_state.py.
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from src.widget.base.track_state import track_state
from src.widget.standings.standings_logic import StandingsLogic


def session(raining=0.0, wet=0.0, grip=0):
    return SimpleNamespace(
        raining=raining,
        avg_path_wetness=wet,
        track_grip_level=grip,
    )


class TrackStateUnifiedTest(unittest.TestCase):
    def test_print_case_wet_everywhere(self):
        # Faixa do print: agua entre 22% e 28% era Wet num, Damp no outro.
        for wet in (0.22, 0.25, 0.27):
            self.assertEqual(track_state(session(wet=wet)), "Wet")
            self.assertEqual(
                StandingsLogic._grip_text(session(wet=wet)), "Wet"
            )

    def test_thresholds(self):
        cases = [
            (session(), "Dry"),
            (session(wet=0.034), "Dry"),
            (session(wet=0.035), "Damp"),
            (session(wet=0.21), "Damp"),
            (session(raining=0.019), "Dry"),
            (session(raining=0.02), "Damp"),
            (session(raining=0.24), "Damp"),
            (session(raining=0.25), "Wet"),
        ]
        for sess, expected in cases:
            self.assertEqual(track_state(sess), expected, sess)
            self.assertEqual(StandingsLogic._grip_text(sess), expected)

    def test_grip_level_no_longer_diverges(self):
        # Nivel de aderencia nao muda a classificacao: pista seca e Dry
        # em todo widget, sem Green/Low Grip so no delta.
        for grip in range(5):
            self.assertEqual(track_state(session(grip=grip)), "Dry")

    def test_missing_or_bad_values_are_dry(self):
        self.assertEqual(track_state(SimpleNamespace()), "Dry")
        self.assertEqual(
            track_state(session(raining="x", wet=None)), "Dry"
        )


if __name__ == "__main__":
    unittest.main()

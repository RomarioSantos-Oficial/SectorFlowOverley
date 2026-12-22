"""Grupo animação de posição + flags/radar: testes puros e de widget."""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from src.telemetry.models import DriverData, SessionData
from src.widget.flags.flags_logic import FlagsLogic
from src.widget.flags.flags_widget import RadarWidget as FlagsRadarWidget
from src.widget.map.map_widget import TrackMapWidget
from src.widget.radar.radar_widget import RadarWidget
from src.widget.standings.position_animation import (
    PositionChangeTracker,
    animation_intensity,
    blend_hex,
    stair_draw_order,
)


def _entries(*rows: tuple[str, str, int]) -> list[tuple[str, str, int]]:
    return list(rows)


class PositionAnimationTests(unittest.TestCase):
    def test_first_reading_and_session_change_do_not_animate(self) -> None:
        tracker = PositionChangeTracker()
        tracker.observe("s1", _entries(("a", "LMGT3", 3), ("b", "LMGT3", 4)), 0.0)
        self.assertEqual(tracker.highlight("a", 0.1), (0, 0.0))
        # Troca de sessão com posições diferentes: só semeia.
        tracker.observe("s2", _entries(("a", "LMGT3", 1), ("b", "LMGT3", 2)), 1.0)
        tracker.observe("s2", _entries(("a", "LMGT3", 1), ("b", "LMGT3", 2)), 1.2)
        self.assertEqual(tracker.highlight("a", 1.3), (0, 0.0))

    def test_confirmed_gain_and_loss_animate_and_fade(self) -> None:
        tracker = PositionChangeTracker(duration_seconds=3.0)
        tracker.observe("s", _entries(("a", "LMGT3", 4), ("b", "LMGT3", 3)), 0.0)
        # Uma amostra só não confirma (alternância na linha de tempo).
        tracker.observe("s", _entries(("a", "LMGT3", 3), ("b", "LMGT3", 4)), 0.2)
        self.assertEqual(tracker.highlight("a", 0.25), (0, 0.0))
        tracker.observe("s", _entries(("a", "LMGT3", 3), ("b", "LMGT3", 4)), 0.4)
        direction, intensity = tracker.highlight("a", 0.7)
        self.assertEqual(direction, 1)
        self.assertGreater(intensity, 0.9)
        direction_b, _ = tracker.highlight("b", 0.7)
        self.assertEqual(direction_b, -1)
        self.assertTrue(tracker.any_active(1.0))
        # Depois da duração volta ao normal.
        self.assertEqual(tracker.highlight("a", 3.5), (0, 0.0))
        self.assertFalse(tracker.any_active(3.5))

    def test_row_offset_stair_gain_up_loss_down(self) -> None:
        # Escadinha: 4 -> 3 comeca uma linha abaixo e sobe;
        # 3 -> 4 comeca uma linha acima e desce; cruzam no meio.
        tracker = PositionChangeTracker(duration_seconds=3.0)
        tracker.observe("s", _entries(("a", "LMGT3", 4), ("b", "LMGT3", 3)), 0.0)
        tracker.observe("s", _entries(("a", "LMGT3", 3), ("b", "LMGT3", 4)), 0.2)
        tracker.observe("s", _entries(("a", "LMGT3", 3), ("b", "LMGT3", 4)), 0.4)
        self.assertAlmostEqual(tracker.row_offset("a", 0.4), 1.0)
        self.assertAlmostEqual(tracker.row_offset("b", 0.4), -1.0)
        mid_a = tracker.row_offset("a", 0.85)
        mid_b = tracker.row_offset("b", 0.85)
        self.assertTrue(0.0 < mid_a < 1.0)
        self.assertTrue(-1.0 < mid_b < 0.0)
        self.assertAlmostEqual(mid_a, -mid_b)
        # Movimento acaba em 0,9 s; a cor continua ate a duracao.
        self.assertEqual(tracker.row_offset("a", 1.31), 0.0)
        self.assertEqual(tracker.highlight("a", 1.31)[0], 1)

    def test_stair_gainer_draws_on_top_of_loser(self) -> None:
        # Classificação nova: quem ganhou (offset +) está acima de
        # quem perdeu (offset -), mas tem que desenhar DEPOIS, por
        # cima, ao cruzar na escadinha.
        self.assertEqual(stair_draw_order([1.0, -1.0]), [1, 0])
        self.assertEqual(stair_draw_order([-1.0, 1.0]), [0, 1])
        self.assertEqual(
            stair_draw_order([0.5, -0.5, 1.0, -1.0]), [1, 3, 0, 2]
        )

    def test_stair_only_in_standings_not_relative(self) -> None:
        from src.widget.relative.relative_widget import RelativeWidget
        from src.widget.standings.standings_widget import StandingsWidget

        self.assertTrue(StandingsWidget.STAIR_ANIMATION)
        self.assertFalse(RelativeWidget.STAIR_ANIMATION)

    def test_flip_flop_before_confirmation_cancels(self) -> None:
        tracker = PositionChangeTracker()
        tracker.observe("s", _entries(("a", "LMGT3", 4)), 0.0)
        tracker.observe("s", _entries(("a", "LMGT3", 3)), 0.2)
        tracker.observe("s", _entries(("a", "LMGT3", 4)), 0.4)
        tracker.observe("s", _entries(("a", "LMGT3", 4)), 0.6)
        self.assertEqual(tracker.highlight("a", 0.7), (0, 0.0))

    def test_new_car_class_change_and_return_do_not_animate(self) -> None:
        tracker = PositionChangeTracker()
        tracker.observe("s", _entries(("a", "LMGT3", 4)), 0.0)
        # Carro novo aparece já em P1; "a" some da leitura.
        tracker.observe("s", _entries(("b", "LMGT3", 1)), 0.2)
        tracker.observe("s", _entries(("b", "LMGT3", 1)), 0.4)
        self.assertEqual(tracker.highlight("b", 0.5), (0, 0.0))
        # "a" volta em outra posição/classe: semeia, não anima.
        tracker.observe(
            "s", _entries(("a", "HYPERCAR", 2), ("b", "LMGT3", 1)), 0.6
        )
        tracker.observe(
            "s", _entries(("a", "HYPERCAR", 2), ("b", "LMGT3", 1)), 0.8
        )
        self.assertEqual(tracker.highlight("a", 0.9), (0, 0.0))

    def test_multiclass_positions_are_independent(self) -> None:
        tracker = PositionChangeTracker()
        tracker.observe(
            "s",
            _entries(("a", "HYPERCAR", 2), ("b", "LMGT3", 2)),
            0.0,
        )
        tracker.observe(
            "s",
            _entries(("a", "HYPERCAR", 1), ("b", "LMGT3", 2)),
            0.2,
        )
        tracker.observe(
            "s",
            _entries(("a", "HYPERCAR", 1), ("b", "LMGT3", 2)),
            0.4,
        )
        self.assertEqual(tracker.highlight("a", 0.6)[0], 1)
        self.assertEqual(tracker.highlight("b", 0.6), (0, 0.0))

    def test_reset_reseeds(self) -> None:
        tracker = PositionChangeTracker()
        tracker.observe("s", _entries(("a", "LMGT3", 4)), 0.0)
        tracker.reset()
        tracker.observe("s", _entries(("a", "LMGT3", 1)), 0.2)
        tracker.observe("s", _entries(("a", "LMGT3", 1)), 0.4)
        self.assertEqual(tracker.highlight("a", 0.5), (0, 0.0))

    def test_intensity_envelope_and_blend(self) -> None:
        self.assertEqual(animation_intensity(-1.0, 3.0), 0.0)
        self.assertEqual(animation_intensity(3.0, 3.0), 0.0)
        self.assertLess(animation_intensity(0.05, 3.0), 0.5)
        self.assertEqual(animation_intensity(1.0, 3.0), 1.0)
        self.assertLess(animation_intensity(2.9, 3.0), 0.2)
        self.assertEqual(blend_hex("#000000", "#FFFFFF", 0.5), "#808080")
        self.assertEqual(blend_hex("#123456", "lixo", 0.5), "#123456")
        self.assertEqual(blend_hex("#123456", "#FFFFFF", 0.0), "#123456")


class FlagsIdentificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    @staticmethod
    def _session(**overrides: object) -> SessionData:
        values: dict[str, object] = {
            "connected": True,
            "session": 10,
            "game_phase": 5,
            "track_length_m": 5000.0,
            "sector_flags": (0, 1, 0),
            "drivers": [
                DriverData(
                    slot_id=1,
                    driver_name="Player",
                    vehicle_class="LMGT3",
                    position=4,
                    is_player=True,
                    speed_kmh=180.0,
                    lap_distance_m=1000.0,
                    current_sector=2,
                ),
                DriverData(
                    slot_id=2,
                    driver_name="Hazard Car",
                    vehicle_class="HYPERCAR",
                    position=3,
                    speed_kmh=20.0,
                    lap_distance_m=1300.0,
                    under_yellow=True,
                    current_sector=2,
                ),
            ],
        }
        values.update(overrides)
        return SessionData(**values)

    def test_yellow_alert_identifies_car_and_sector(self) -> None:
        alert = FlagsLogic({}).get_yellow_flag_car_info(self._session())
        self.assertTrue(alert.active)
        self.assertEqual(alert.driver, "CAR")
        self.assertEqual(alert.sector, 2)
        self.assertEqual(alert.yellow_sectors, (2,))
        self.assertEqual(alert.cars[0].sector, 2)
        self.assertEqual(alert.cars[0].radar_order, 1)

    def test_blue_cars_get_radar_order_and_sector(self) -> None:
        session = self._session(sector_flags=(0, 0, 0))
        session.drivers[0].flag = 6
        session.drivers[0].speed_kmh = 150.0
        session.drivers[1].speed_kmh = 250.0
        session.drivers[1].lap_distance_m = 920.0
        session.drivers[1].under_yellow = False
        session.drivers[1].current_sector = 3
        alert = FlagsLogic({}).get_blue_flag_car_info(session)
        self.assertTrue(alert.active)
        self.assertEqual(alert.cars[0].radar_order, 1)
        self.assertEqual(alert.sector, 3)

    def test_no_order_number_badge_over_flag_cars(self) -> None:
        # Pedido da Joana: nenhum número sobre o carro no radar das
        # flags, nem na azul nem na amarela.
        self.assertFalse(hasattr(FlagsRadarWidget, "_show_radar_order_badge"))
        self.assertFalse(hasattr(FlagsRadarWidget, "_draw_order_badge"))

    def test_map_flag_ring_colors(self) -> None:
        ring = TrackMapWidget._flag_ring_color
        yellow = SimpleNamespace(under_yellow=True, flag=0)
        self.assertEqual(ring(yellow, {}).name(), "#ffd21f")
        blue = SimpleNamespace(under_yellow=False, flag=6)
        self.assertEqual(ring(blue, {}).name(), "#1e88e5")
        clear = SimpleNamespace(under_yellow=False, flag=0)
        self.assertIsNone(ring(clear, {}))
        in_pit = SimpleNamespace(under_yellow=True, flag=2, in_pits=True)
        self.assertIsNone(ring(in_pit, {}))


class RadarClassColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_fill_is_class_color_and_state_is_ring(self) -> None:
        widget = RadarWidget("radar", {"colors": {}})
        hyper = SimpleNamespace(
            vehicle_class="HYPERCAR", vehicle_name="", position=5,
            in_pits=False, under_yellow=False, flag=0,
            laps_behind_leader=0,
        )
        # Mesma cor de classe do Standings (canonical_class).
        self.assertEqual(
            widget._target_color(hyper, {}).name(), "#d81736"
        )
        self.assertIsNone(widget._state_color(hyper, {}))
        hyper.under_yellow = True
        self.assertEqual(
            widget._state_color(hyper, {}).name(), "#ffd21f"
        )
        # Preenchimento continua classe mesmo sob amarela.
        self.assertEqual(
            widget._target_color(hyper, {}).name(), "#d81736"
        )
        widget.close()

    def test_class_colors_can_be_disabled(self) -> None:
        widget = RadarWidget(
            "radar", {"colors": {"same_lap": "#FFFFFF"},
                      "use_class_colors": False}
        )
        car = SimpleNamespace(
            vehicle_class="HYPERCAR", vehicle_name="", position=5,
            in_pits=False, under_yellow=False, flag=0,
            laps_behind_leader=0,
        )
        self.assertEqual(widget._target_color(car, widget.config["colors"]).name(), "#ffffff")
        widget.close()

    def test_stale_sample_does_not_extrapolate_far(self) -> None:
        widget = RadarWidget("radar", {"colors": {}})
        driver = SimpleNamespace(
            slot_id=7,
            radar_longitudinal_m=10.0,
            radar_lateral_m=0.0,
            radar_elapsed_time_s=100.0,
        )
        widget._interpolated_radar_position(driver, 100.0)
        driver.radar_longitudinal_m = 20.0
        driver.radar_elapsed_time_s = 110.0  # amostra 10 s depois
        x, _y = widget._interpolated_radar_position(driver, 115.0)
        self.assertEqual(x, 20.0)
        widget.close()


if __name__ == "__main__":
    unittest.main()

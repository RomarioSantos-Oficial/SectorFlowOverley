from __future__ import annotations

import unittest

from src.telemetry.models import DriverData, SessionData
from src.widget.fuel_time.fuel_time_tracker import FuelTimeTracker
from src.widget.lap_projection import project_race_laps


class RaceLapProjectionTests(unittest.TestCase):
    @staticmethod
    def driver(
        *,
        position: int,
        class_position: int,
        vehicle_class: str,
        laps: int,
        distance: float,
        pace: float,
        laps_behind: int = 0,
        is_player: bool = False,
    ) -> DriverData:
        return DriverData(
            position=position,
            position_in_class=class_position,
            vehicle_class=vehicle_class,
            laps=laps,
            lap_distance_m=distance,
            last_lap_s=pace,
            laps_behind_leader=laps_behind,
            is_player=is_player,
        )

    def test_leader_crossing_with_two_seconds_left_starts_extra_lap(self) -> None:
        leader = self.driver(
            position=1,
            class_position=1,
            vehicle_class="HYPERCAR",
            laps=10,
            distance=990.0,
            pace=100.0,
        )
        session = SessionData(
            session=10,
            remaining_time_s=2.0,
            track_length_m=1000.0,
            drivers=[leader],
        )

        result = project_race_laps(session, leader, [leader])

        self.assertIsNotNone(result)
        self.assertEqual(result.final_laps, 12.0)
        self.assertAlmostEqual(result.global_finish_horizon_s or 0.0, 101.0)

    def test_slow_class_crossing_after_zero_but_before_leader_finish_gets_extra_lap(self) -> None:
        overall = self.driver(
            position=1,
            class_position=1,
            vehicle_class="HYPERCAR",
            laps=10,
            distance=990.0,
            pace=100.0,
        )
        gt_leader = self.driver(
            position=2,
            class_position=1,
            vehicle_class="LMGT3",
            laps=8,
            distance=950.0,
            pace=120.0,
            laps_behind=2,
        )
        session = SessionData(
            session=10,
            remaining_time_s=2.0,
            track_length_m=1000.0,
            drivers=[overall, gt_leader],
        )

        result = project_race_laps(session, gt_leader, [gt_leader])

        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.class_final_laps, 9.7916666667)
        self.assertAlmostEqual(result.final_laps, 9.7916666667)
        self.assertEqual(result.finish_laps, 10.0)

    def test_class_car_reaching_line_only_after_checkered_finishes_that_lap(self) -> None:
        overall = self.driver(
            position=1,
            class_position=1,
            vehicle_class="HYPERCAR",
            laps=10,
            distance=990.0,
            pace=100.0,
        )
        gt_leader = self.driver(
            position=2,
            class_position=1,
            vehicle_class="LMGT3",
            laps=8,
            distance=0.0,
            pace=120.0,
            laps_behind=2,
        )
        session = SessionData(
            session=10,
            remaining_time_s=2.0,
            track_length_m=1000.0,
            drivers=[overall, gt_leader],
        )

        result = project_race_laps(session, gt_leader, [gt_leader])

        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.final_laps, 8.8416666667)
        self.assertEqual(result.finish_laps, 9.0)

    def test_prediction_continues_when_session_clock_is_zero(self) -> None:
        leader = self.driver(
            position=1,
            class_position=1,
            vehicle_class="HYPERCAR",
            laps=10,
            distance=100.0,
            pace=100.0,
        )
        session = SessionData(
            session=10,
            remaining_time_s=0.0,
            current_time_s=3600.0,
            track_length_m=1000.0,
            drivers=[leader],
        )

        result = project_race_laps(session, leader, [leader])

        self.assertIsNotNone(result)
        self.assertEqual(result.final_laps, 11.0)
        self.assertAlmostEqual(result.global_finish_horizon_s or 0.0, 90.0)

    def test_checkered_overall_leader_does_not_inflate_categories(self) -> None:
        # Prints da Joana: relógio zerado, líder geral já cruzou e a
        # fase é de sessão encerrada. Antes o horizonte pulava para o
        # cruzamento seguinte do líder geral e cada categoria ganhava
        # uma volta fantasma (Hypercar 18.0 -> 19.0, LMGT3 15.8 ->
        # 16.7). Agora cada categoria termina no próximo cruzamento
        # do líder dela: total fracionário é o progresso atual dela.
        hyper = self.driver(
            position=1, class_position=1, vehicle_class="HYPERCAR",
            laps=18, distance=500.0, pace=49.0,
        )
        gt_leader = self.driver(
            position=10, class_position=1, vehicle_class="LMGT3",
            laps=16, distance=3500.0, pace=55.0, laps_behind=2,
        )
        session = SessionData(
            session=10,
            remaining_time_s=0.0,
            current_event_time_s=3650.0,
            end_event_time_s=3600.0,
            game_phase=8,
            track_length_m=5000.0,
            drivers=[hyper, gt_leader],
        )

        hyper_result = project_race_laps(session, hyper, [hyper])
        gt_result = project_race_laps(session, gt_leader, [gt_leader])

        self.assertIsNotNone(hyper_result)
        self.assertIsNotNone(gt_result)
        self.assertEqual(hyper_result.global_finish_horizon_s, 0.0)
        self.assertAlmostEqual(hyper_result.final_laps, 18.1)
        self.assertEqual(hyper_result.finish_laps, 19.0)
        self.assertAlmostEqual(gt_result.final_laps, 16.7)
        self.assertEqual(gt_result.finish_laps, 17.0)

    def test_overall_leader_crossing_after_zero_latches_checkered(self) -> None:
        # Sem fase encerrada ainda: o líder geral iniciou a volta
        # atual depois do fim oficial, ou seja, já recebeu a
        # bandeirada. O horizonte não pode ir para a volta seguinte.
        hyper = self.driver(
            position=1, class_position=1, vehicle_class="HYPERCAR",
            laps=18, distance=500.0, pace=49.0,
        )
        hyper.lap_start_event_time_s = 3645.0
        gt_leader = self.driver(
            position=10, class_position=1, vehicle_class="LMGT3",
            laps=16, distance=3500.0, pace=55.0, laps_behind=2,
        )
        session = SessionData(
            session=10,
            remaining_time_s=0.0,
            current_event_time_s=3650.0,
            end_event_time_s=3600.0,
            game_phase=5,
            track_length_m=5000.0,
            drivers=[hyper, gt_leader],
        )

        result = project_race_laps(session, gt_leader, [gt_leader])

        self.assertIsNotNone(result)
        self.assertEqual(result.global_finish_horizon_s, 0.0)
        self.assertAlmostEqual(result.final_laps, 16.7)
        self.assertEqual(result.finish_laps, 17.0)

    def test_category_decimal_is_coherent_before_and_after_zero(self) -> None:
        # Mesma categoria, mesmo ritmo: o decimal previsto não pode
        # saltar quando o relógio zera e o líder geral cruza.
        def build(remaining, hyper_laps, hyper_distance, gt_laps, gt_distance, phase):
            hyper = self.driver(
                position=1, class_position=1, vehicle_class="HYPERCAR",
                laps=hyper_laps, distance=hyper_distance, pace=50.0,
            )
            gt = self.driver(
                position=10, class_position=1, vehicle_class="LMGT3",
                laps=gt_laps, distance=gt_distance, pace=50.0,
                laps_behind=2,
            )
            session = SessionData(
                session=10,
                remaining_time_s=remaining,
                game_phase=phase,
                track_length_m=5000.0,
                drivers=[hyper, gt],
            )
            return project_race_laps(session, gt, [gt])

        before = build(10.0, 17, 4500.0, 15, 4000.0, 5)
        after = build(0.0, 18, 500.0, 16, 4500.0, 8)

        self.assertIsNotNone(before)
        self.assertIsNotNone(after)
        self.assertAlmostEqual(before.final_laps, 16.9)
        self.assertAlmostEqual(after.final_laps, 16.9)
        self.assertEqual(before.finish_laps, after.finish_laps)

    def test_official_laps_behind_overall_leader_is_not_class_lap_down(self) -> None:
        # Líder geral ultrapassou o jogador antes do líder da classe:
        # o oficial marca +1 contra o jogador, mas dentro da categoria
        # os dois estão na mesma volta (progresso 8.5 contra 8.4).
        overall = self.driver(
            position=1, class_position=1, vehicle_class="HYPERCAR",
            laps=10, distance=500.0, pace=100.0,
        )
        class_leader = self.driver(
            position=5, class_position=1, vehicle_class="LMGT3",
            laps=8, distance=500.0, pace=120.0, laps_behind=2,
        )
        player = self.driver(
            position=9, class_position=2, vehicle_class="LMGT3",
            laps=8, distance=400.0, pace=121.0, laps_behind=3,
            is_player=True,
        )
        session = SessionData(
            session=10,
            remaining_time_s=200.0,
            track_length_m=1000.0,
            drivers=[overall, class_leader, player],
        )

        result = project_race_laps(session, player, [class_leader, player])

        self.assertIsNotNone(result)
        self.assertEqual(result.confirmed_laps_down, 0)
        self.assertEqual(result.final_laps, result.class_final_laps)

    def test_player_total_subtracts_confirmed_class_lap_deficit(self) -> None:
        overall = self.driver(
            position=1,
            class_position=1,
            vehicle_class="HYPERCAR",
            laps=10,
            distance=500.0,
            pace=100.0,
        )
        class_leader = self.driver(
            position=5,
            class_position=1,
            vehicle_class="LMGT3",
            laps=8,
            distance=500.0,
            pace=120.0,
            laps_behind=2,
        )
        player = self.driver(
            position=9,
            class_position=3,
            vehicle_class="LMGT3",
            laps=7,
            distance=500.0,
            pace=121.0,
            laps_behind=3,
            is_player=True,
        )
        session = SessionData(
            session=10,
            remaining_time_s=200.0,
            track_length_m=1000.0,
            drivers=[overall, class_leader, player],
        )

        result = project_race_laps(
            session,
            player,
            [class_leader, player],
        )

        self.assertIsNotNone(result)
        self.assertEqual(result.confirmed_laps_down, 1)
        self.assertEqual(result.final_laps, result.class_final_laps - 1.0)
        self.assertEqual(result.remaining_laps, result.final_laps - 7.5)

    def test_fixed_lap_race_keeps_official_limit(self) -> None:
        player = self.driver(
            position=1,
            class_position=1,
            vehicle_class="LMGT3",
            laps=4,
            distance=400.0,
            pace=90.0,
            is_player=True,
        )
        session = SessionData(
            session=10,
            max_laps=20,
            track_length_m=1000.0,
            drivers=[player],
        )

        result = project_race_laps(session, player, [player])

        self.assertIsNotNone(result)
        self.assertEqual(result.final_laps, 20.0)
        self.assertAlmostEqual(result.remaining_laps, 15.6)

    def test_fixed_lap_race_subtracts_confirmed_player_lap_deficit(self) -> None:
        leader = self.driver(
            position=1,
            class_position=1,
            vehicle_class="LMGT3",
            laps=10,
            distance=500.0,
            pace=90.0,
        )
        player = self.driver(
            position=2,
            class_position=2,
            vehicle_class="LMGT3",
            laps=9,
            distance=500.0,
            pace=91.0,
            laps_behind=1,
            is_player=True,
        )
        session = SessionData(
            session=10,
            max_laps=20,
            track_length_m=1000.0,
            drivers=[leader, player],
        )

        result = project_race_laps(session, player, [leader, player])

        self.assertIsNotNone(result)
        self.assertEqual(result.class_final_laps, 20.0)
        self.assertEqual(result.final_laps, 19.0)
        self.assertAlmostEqual(result.remaining_laps, 9.5)

    def test_finished_player_does_not_receive_another_predicted_lap(self) -> None:
        player = self.driver(
            position=1,
            class_position=1,
            vehicle_class="LMGT3",
            laps=18,
            distance=0.0,
            pace=90.0,
            is_player=True,
        )
        player.finish_status = 1
        session = SessionData(
            session=10,
            remaining_time_s=0.0,
            current_time_s=3600.0,
            track_length_m=1000.0,
            drivers=[player],
        )

        result = project_race_laps(session, player, [player])

        self.assertIsNotNone(result)
        self.assertEqual(result.final_laps, 18.0)
        self.assertEqual(result.remaining_laps, 0.0)

    def test_fuel_time_uses_the_same_player_projection_at_zero(self) -> None:
        leader = self.driver(
            position=1,
            class_position=1,
            vehicle_class="LMGT3",
            laps=10,
            distance=100.0,
            pace=100.0,
        )
        player = self.driver(
            position=2,
            class_position=2,
            vehicle_class="LMGT3",
            laps=9,
            distance=100.0,
            pace=101.0,
            laps_behind=1,
            is_player=True,
        )
        session = SessionData(
            session=10,
            remaining_time_s=0.0,
            current_time_s=3600.0,
            track_length_m=1000.0,
            drivers=[leader, player],
        )

        projection = project_race_laps(session, player, [leader, player])
        remaining, reference = FuelTimeTracker({})._remaining_laps(
            session,
            player,
        )

        self.assertIsNotNone(projection)
        self.assertAlmostEqual(
            remaining or 0.0,
            projection.finish_remaining_laps,
        )
        self.assertIn("lider geral", reference)


if __name__ == "__main__":
    unittest.main()

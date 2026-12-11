from __future__ import annotations

import unittest

from src.telemetry.models import DriverData, SessionData
from src.widget.fuel_time.fuel_time_tracker import FuelTimeTracker
from src.widget.lap_projection import (
    LapTotalStabilizer,
    RaceLapProjection,
    project_race_laps,
)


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

    def test_display_total_is_not_one_lap_behind_current_lap(self) -> None:
        # Print da Joana: Hypercar na volta 19 com total 18.6, LMP2
        # na 18 com 17.8, LMGT3 na 17 com 16.2. O progresso conta
        # concluídas + fração; a volta exibida é concluídas + 1.
        # O total exibido usa a mesma numeração da volta atual.
        hyper = self.driver(
            position=1, class_position=1, vehicle_class="HYPERCAR",
            laps=18, distance=3000.0, pace=49.0,
        )
        lmp2 = self.driver(
            position=3, class_position=1, vehicle_class="LMP2",
            laps=17, distance=4000.0, pace=51.0, laps_behind=1,
        )
        gt = self.driver(
            position=5, class_position=1, vehicle_class="LMGT3",
            laps=16, distance=1000.0, pace=55.0, laps_behind=2,
        )
        session = SessionData(
            session=10,
            remaining_time_s=0.0,
            game_phase=8,
            track_length_m=5000.0,
            drivers=[hyper, lmp2, gt],
        )

        for row, current, display, finish in (
            (hyper, 19, 19.6, 19.0),
            (lmp2, 18, 18.8, 18.0),
            (gt, 17, 17.2, 17.0),
        ):
            result = project_race_laps(session, row, [row])
            self.assertIsNotNone(result)
            self.assertAlmostEqual(result.display_final_laps, display)
            self.assertGreaterEqual(result.display_final_laps, current)
            self.assertEqual(result.finish_laps, finish)

    def test_pit_pace_does_not_contaminate_projection(self) -> None:
        # Estimada/última contaminadas por pit (muito
        # acima da melhor) não viram ritmo da chegada.
        leader = self.driver(
            position=1, class_position=1, vehicle_class="HYPERCAR",
            laps=10, distance=500.0, pace=180.0,
        )
        leader.best_lap_s = 100.0
        leader.estimated_lap_s = 170.0
        leader.time_into_lap_s = 80.0
        session = SessionData(
            session=10,
            remaining_time_s=0.0,
            track_length_m=1000.0,
            drivers=[leader],
        )

        result = project_race_laps(session, leader, [leader])

        self.assertIsNotNone(result)
        # Ritmo típico 100 s, metade da pista: bandeirada em 50 s,
        # total inteiro 11, sem inflar pelo ritmo contaminado.
        self.assertAlmostEqual(result.global_finish_horizon_s or 0.0, 50.0)
        self.assertEqual(result.finish_laps, 11.0)

    def test_print_scenario_estimated_pace_noise_does_not_flip_total(self) -> None:
        # Print da Joana: Hypercar líder na volta 17 (16 concluídas),
        # 70 s restantes, ritmo ~49 s, total piscando 18.0/19.x.
        # Cruza em ~21 s decide a volta extra; a estimada do jogo
        # oscilando entre amostras não pode virar o total: o ritmo é
        # a última concluída/melhor, estável dentro da volta.
        totals = []
        for estimated in (48.0, 49.17, 50.594, 52.0, 48.5, 51.5):
            hyper = self.driver(
                position=1, class_position=1, vehicle_class="HYPERCAR",
                laps=16, distance=2900.0, pace=50.594,
            )
            hyper.best_lap_s = 49.17
            hyper.estimated_lap_s = estimated
            hyper.time_into_lap_s = 29.0
            session = SessionData(
                session=10,
                remaining_time_s=70.0,
                track_length_m=5000.0,
                drivers=[hyper],
            )
            result = project_race_laps(session, hyper, [hyper])
            self.assertIsNotNone(result)
            totals.append((result.finish_laps, result.display_final_laps))
        self.assertEqual(len(set(totals)), 1)

    def test_stabilizer_holds_total_until_evidence_is_sustained(self) -> None:
        # Ritmo oscilando na fronteira: total alterna 19/18 a cada
        # amostra com margem fraca. O inteiro segurado não pisca e o
        # decimal desliza suave (18.9 <-> 19.0, pedido da Joana),
        # sem saltar entre 18.0 e 19.0.
        def projection(finish: float) -> RaceLapProjection:
            tight = finish == 19.0
            return RaceLapProjection(
                final_laps=finish,
                remaining_laps=1.0,
                class_final_laps=finish,
                global_finish_horizon_s=70.0,
                finish_laps=finish,
                finish_remaining_laps=1.0,
                display_final_laps=19.0 if tight else 18.9,
                display_class_final_laps=19.0 if tight else 18.9,
                finish_margin_s=1.0,
                signed_finish_margin_s=1.0 if tight else -1.0,
            )

        stabilizer = LapTotalStabilizer()
        shown = []
        integers = []
        now = 1000.0
        for finish in (19.0, 18.0, 19.0, 18.0, 19.0, 18.0, 19.0, 18.0):
            result = stabilizer.update(
                "HYPERCAR", projection(finish), now
            )
            shown.append(result.display_final_laps)
            integers.append(result.finish_laps)
            now += 0.5
        self.assertEqual(shown, [19.0, 18.9] * 4)
        self.assertEqual(integers, [19.0] * 8)
        # Evidência sustentada do novo total por 2 s: o inteiro troca
        # uma vez, com o decimal já perto dele, sem salto.
        held = stabilizer.update("HYPERCAR", projection(18.0), now)
        self.assertEqual(held.finish_laps, 19.0)
        self.assertEqual(held.display_final_laps, 18.9)
        accepted = stabilizer.update(
            "HYPERCAR", projection(18.0), now + 2.0
        )
        self.assertEqual(accepted.finish_laps, 18.0)
        self.assertEqual(accepted.display_final_laps, 18.9)

    def test_total_only_changes_at_reference_crossing(self) -> None:
        # Regra da Joana: o cálculo só muda quando o líder da
        # categoria passa na linha; entre cruzamentos o
        # total/decimal fica estável, sem variar durante a volta.
        def projection(display: float) -> RaceLapProjection:
            return RaceLapProjection(
                final_laps=display,
                remaining_laps=display - 16.0,
                class_final_laps=display,
                global_finish_horizon_s=70.0,
                finish_laps=19.0,
                finish_remaining_laps=3.0,
                display_final_laps=display,
                display_class_final_laps=display,
                finish_margin_s=5.0,
                signed_finish_margin_s=5.0,
            )

        stabilizer = LapTotalStabilizer()
        first = stabilizer.update(
            "LMGT3:class_leader", projection(18.9), 1000.0,
            reference_laps=16, reference_id="7",
        )
        self.assertEqual(first.display_final_laps, 18.9)
        # Durante a volta, mesmo com a projeção nova variando, o
        # exibido não muda.
        for now, display in ((1010.0, 19.4), (1030.0, 18.2), (1050.0, 19.0)):
            held = stabilizer.update(
                "LMGT3:class_leader", projection(display), now,
                reference_laps=16, reference_id="7",
            )
            self.assertEqual(held.display_final_laps, 18.9)
        # Líder cruzou a linha: recalcula e aceita o novo total.
        crossed = stabilizer.update(
            "LMGT3:class_leader", projection(19.0), 1060.0,
            reference_laps=17, reference_id="7",
        )
        self.assertEqual(crossed.display_final_laps, 19.0)
        # Jogador 1+ volta atrás: a referência é o jogador e o
        # total só muda no cruzamento dele.
        player_first = stabilizer.update(
            "LMGT3:player", projection(17.2), 1000.0,
            reference_laps=15, reference_id="32",
        )
        self.assertEqual(player_first.display_final_laps, 17.2)
        held = stabilizer.update(
            "LMGT3:player", projection(17.8), 1030.0,
            reference_laps=15, reference_id="32",
        )
        self.assertEqual(held.display_final_laps, 17.2)
        crossed = stabilizer.update(
            "LMGT3:player", projection(17.8), 1060.0,
            reference_laps=16, reference_id="32",
        )
        self.assertEqual(crossed.display_final_laps, 17.8)

    def test_overall_leader_class_total_only_changes_at_his_crossing(
        self,
    ) -> None:
        # Pedido da Joana: a categoria do líder geral também usa a
        # mesma regra — o total dela só recalcula quando o líder
        # geral, que é o líder da categoria dele, passa na linha.
        # No cabeçalho, a referência de cada categoria é o líder
        # dela; na do líder geral, os dois são o mesmo carro.
        def projection(display: float) -> RaceLapProjection:
            return RaceLapProjection(
                final_laps=display,
                remaining_laps=display - 17.0,
                class_final_laps=display,
                global_finish_horizon_s=70.0,
                finish_laps=19.0,
                finish_remaining_laps=2.0,
                display_final_laps=display,
                display_class_final_laps=display,
                finish_margin_s=5.0,
                signed_finish_margin_s=5.0,
            )

        stabilizer = LapTotalStabilizer()
        first = stabilizer.update(
            "HYPERCAR:class_leader", projection(18.9), 1000.0,
            reference_laps=16, reference_id="7",
        )
        self.assertEqual(first.display_final_laps, 18.9)
        # Durante a volta do líder geral, mesmo com a projeção nova
        # variando, o total da categoria dele não muda.
        for now, display in ((1010.0, 19.4), (1030.0, 18.2), (1045.0, 19.0)):
            held = stabilizer.update(
                "HYPERCAR:class_leader", projection(display), now,
                reference_laps=16, reference_id="7",
            )
            self.assertEqual(held.display_final_laps, 18.9)
        # Líder geral cruzou a linha: recalcula a categoria dele.
        crossed = stabilizer.update(
            "HYPERCAR:class_leader", projection(19.0), 1049.0,
            reference_laps=17, reference_id="7",
        )
        self.assertEqual(crossed.display_final_laps, 19.0)

    def test_tight_boundary_display_slides_18_9_to_19_0(self) -> None:
        # Pedido da Joana: em vez de variar entre 19 e 18, apertado
        # pode ser de 18.9 a 19.0. Líder geral na volta 17, 70 s
        # restantes: conforme o ritmo aperta, o decimal exibido
        # desliza suave até 19.0, sem saltar o inteiro de uma vez.
        shown = []
        for pace in (54.0, 52.0, 51.0, 50.0, 49.0):
            hyper = self.driver(
                position=1, class_position=1, vehicle_class="HYPERCAR",
                laps=16, distance=2900.0, pace=pace,
            )
            session = SessionData(
                session=10,
                remaining_time_s=70.0,
                track_length_m=5000.0,
                drivers=[hyper],
            )
            result = project_race_laps(session, hyper, [hyper])
            self.assertIsNotNone(result)
            shown.append(
                (result.finish_laps, round(result.display_final_laps, 1))
            )
        self.assertEqual(
            shown,
            [
                (18.0, 18.3),
                (18.0, 18.6),
                (18.0, 18.8),
                (18.0, 18.9),
                (19.0, 19.0),
            ],
        )

    def test_stabilizer_strong_margin_changes_immediately(self) -> None:
        def projection(finish: float, margin: float) -> RaceLapProjection:
            return RaceLapProjection(
                final_laps=finish,
                remaining_laps=1.0,
                class_final_laps=finish,
                global_finish_horizon_s=70.0,
                finish_laps=finish,
                finish_remaining_laps=1.0,
                display_final_laps=finish,
                display_class_final_laps=finish,
                finish_margin_s=margin,
            )

        stabilizer = LapTotalStabilizer()
        stabilizer.update("HYPERCAR", projection(18.0, 1.0), 1000.0)
        # Margem forte (cruzamento decisivo longe da fronteira) e
        # bandeirada (margem infinita) entram na hora.
        self.assertEqual(
            stabilizer.update("HYPERCAR", projection(19.0, 5.0), 1000.5)
            .display_final_laps,
            19.0,
        )
        self.assertEqual(
            stabilizer.update(
                "HYPERCAR", projection(18.0, float("inf")), 1001.0
            ).display_final_laps,
            18.0,
        )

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
        # Total pelo ritmo do próprio jogador (121 s/volta contra
        # 120 do líder da categoria): termina a mesma volta do
        # líder da categoria, com progresso um pouco menor.
        self.assertEqual(result.finish_laps, -(-result.class_final_laps // 1))
        self.assertLess(result.final_laps, result.class_final_laps)
        self.assertAlmostEqual(
            result.final_laps,
            8.4 + result.global_finish_horizon_s / 121.0,
        )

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
        # Uma volta atrás confirmada e total pelo ritmo do jogador:
        # fecha uma volta a menos que o líder da categoria.
        self.assertEqual(
            result.finish_laps, -(-result.class_final_laps // 1) - 1.0
        )
        self.assertAlmostEqual(
            result.final_laps,
            7.5 + result.global_finish_horizon_s / 121.0,
        )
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

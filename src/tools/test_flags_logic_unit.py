from __future__ import annotations

import unittest

from src.telemetry.models import DriverData, SessionData
from src.widget.flags.flags_logic import FlagsLogic


class FlagsLogicUnitTests(unittest.TestCase):
    @staticmethod
    def _session(**overrides: object) -> SessionData:
        values: dict[str, object] = {
            "connected": True,
            "session": 10,
            "game_phase": 5,
            "track_length_m": 5000.0,
            "sector_flags": (0, 0, 0),
            "drivers": [
                DriverData(
                    slot_id=1,
                    driver_name="Player",
                    vehicle_class="LMGT3",
                    position=4,
                    is_player=True,
                    speed_kmh=180.0,
                    lap_distance_m=1000.0,
                ),
                DriverData(
                    slot_id=2,
                    driver_name="Running Car",
                    vehicle_class="LMGT3",
                    position=3,
                    speed_kmh=160.0,
                    lap_distance_m=1200.0,
                ),
            ],
        }
        values.update(overrides)
        return SessionData(**values)

    def test_sector_value_alone_does_not_open_local_yellow(self) -> None:
        alert = FlagsLogic({}).get_yellow_flag_car_info(
            self._session(sector_flags=(0, 1, 0))
        )

        self.assertFalse(alert.active)

    def test_stale_full_course_state_does_not_open_outside_phase_six(self) -> None:
        alert = FlagsLogic({}).get_yellow_flag_car_info(
            self._session(yellow_flag_state=2)
        )

        self.assertFalse(alert.active)

    def test_full_course_phase_is_recognized(self) -> None:
        alert = FlagsLogic({}).get_yellow_flag_car_info(
            self._session(game_phase=6)
        )

        self.assertTrue(alert.active)
        self.assertEqual(alert.driver, "FULL COURSE YELLOW")

    def test_live_stale_sector_snapshot_does_not_open_yellow(self) -> None:
        session = self._session(
            sector_flags=(11, 1, 1),
            yellow_flag_state=0,
            yellow_flag_state_name="NONE",
        )
        session.drivers[0].flag = 6

        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        self.assertFalse(alert.active)

    def test_moving_hazard_keeps_correct_distance_and_arrival_time(self) -> None:
        session = self._session(sector_flags=(1, 0, 0))
        session.drivers[1].driver_name = "Moving Hazard"
        # Causador pela regra central: ritmo de perigo (< 28,8 km/h).
        session.drivers[1].speed_kmh = 18.0
        session.drivers[1].lap_distance_m = 1300.0
        session.drivers[1].under_yellow = True

        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertEqual(alert.driver, "HAZARD")
        self.assertEqual(alert.distance, 300.0)
        self.assertAlmostEqual(alert.tempo_gap, 6.7)

    def test_stopped_player_uses_lmu_yel_fallback(self) -> None:
        session = self._session(sector_flags=(1, 0, 0))
        session.drivers[0].speed_kmh = 0.0
        session.drivers[1].under_yellow = True
        session.drivers[1].speed_kmh = 5.0
        session.drivers[1].lap_distance_m = 1005.0

        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertFalse(alert.player_is_hazard)
        self.assertEqual(alert.driver, "CAR")
        self.assertEqual(alert.category, "LMGT3")
        self.assertEqual(len(alert.cars), 1)
        self.assertEqual(alert.cars[0].driver, "CAR")

    def test_unconfirmed_sector_uses_strict_reference_speed_limit(self) -> None:
        session = self._session(sector_flags=(1, 0, 0))
        session.drivers[1].speed_kmh = 60.0
        session.drivers[1].lap_distance_m = 1300.0

        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        self.assertFalse(alert.active)

        session.drivers[0].flag = 1
        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        # Jogador sob amarela local, mas o carro a 60 km/h e so da
        # zona (nao e causador pela regra central): o cartao avisa
        # sem apontar nenhum carro no radar.
        self.assertTrue(alert.active)
        self.assertEqual(alert.cars, [])
        self.assertEqual(alert.driver, "BANDEIRA AMARELA")

    def test_paused_game_rejects_stale_yellow_data(self) -> None:
        session = self._session(
            game_phase=9,
            sector_flags=(1, 0, 0),
        )
        session.drivers[1].under_yellow = True
        session.drivers[1].speed_kmh = 0.0

        snapshot = FlagsLogic({}).update(session)

        self.assertFalse(snapshot.yellow.active)

    def test_blue_arrival_uses_relative_closing_speed(self) -> None:
        session = self._session()
        session.drivers[0].flag = 6
        session.drivers[0].speed_kmh = 150.0
        session.drivers[1].position = 3
        session.drivers[1].speed_kmh = 250.0
        session.drivers[1].lap_distance_m = 920.0

        alert = FlagsLogic({}).get_blue_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertEqual(alert.distance, -80.0)
        self.assertAlmostEqual(alert.tempo_gap, 2.9)

    def test_blue_radar_includes_faster_car_slightly_ahead_at_flag_onset(self) -> None:
        session = self._session()
        session.drivers[0].flag = 6
        session.drivers[0].speed_kmh = 150.0
        session.drivers[0].position = 8
        session.drivers[0].laps = 10
        session.drivers[0].laps_behind_leader = 1
        session.drivers[1].position = 2
        session.drivers[1].speed_kmh = 250.0
        session.drivers[1].lap_distance_m = 1080.0
        # Causador que acabou de passar dando volta: vantagem de volta.
        session.drivers[1].laps = 11

        alert = FlagsLogic({}).get_blue_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertEqual(len(alert.cars), 1)
        self.assertEqual(alert.cars[0].driver, "CAR")
        self.assertEqual(alert.cars[0].distance, 80.0)

    def test_blue_radar_includes_faster_car_within_ten_second_window(self) -> None:
        session = self._session()
        session.drivers[0].flag = 6
        session.drivers[0].speed_kmh = 150.0
        session.drivers[1].speed_kmh = 250.0
        session.drivers[1].lap_distance_m = 750.0

        alert = FlagsLogic({}).get_blue_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertEqual(len(alert.cars), 1)
        self.assertEqual(alert.cars[0].distance, -250.0)
        self.assertAlmostEqual(alert.cars[0].tempo_gap, 9.0)

    def test_blue_radar_excludes_slower_car_far_behind(self) -> None:
        session = self._session()
        session.drivers[0].flag = 6
        session.drivers[0].position = 8
        session.drivers[1].position = 2
        session.drivers[1].lap_distance_m = 1800.0

        alert = FlagsLogic({}).get_blue_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertEqual(alert.driver, "BANDEIRA AZUL")
        self.assertEqual(alert.cars, [])

    def test_blue_radar_excludes_faster_car_outside_ten_second_window(self) -> None:
        session = self._session()
        session.drivers[0].flag = 6
        session.drivers[0].speed_kmh = 150.0
        session.drivers[1].speed_kmh = 250.0
        session.drivers[1].lap_distance_m = 0.0

        alert = FlagsLogic({}).get_blue_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertEqual(alert.cars, [])

    def test_flagged_yellow_car_is_not_dropped_by_nearby_alert_window(self) -> None:
        session = self._session(sector_flags=(1, 0, 0))
        session.drivers[1].under_yellow = True
        # Causador parado fora da antiga janela do radar: entra mesmo
        # assim, como no standings.
        session.drivers[1].speed_kmh = 5.0
        session.drivers[1].lap_distance_m = 1500.0

        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertEqual(alert.driver, "CAR")
        self.assertEqual(alert.category, "LMGT3")

    def test_yellow_radar_excludes_car_outside_twelve_second_window(self) -> None:
        session = self._session(sector_flags=(1, 0, 0))
        session.drivers[1].under_yellow = True
        session.drivers[1].speed_kmh = 180.0
        session.drivers[1].lap_distance_m = 1700.0

        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        self.assertFalse(alert.active)

    def test_flag_radar_uses_tinypedal_pose_and_relative_orientation(self) -> None:
        logic = FlagsLogic({})
        player = DriverData(
            is_player=True,
            radar_position_valid=True,
            radar_longitudinal_m=100.0,
            radar_lateral_m=200.0,
            radar_orientation_yaw_rad=0.0,
        )
        car = DriverData(
            radar_position_valid=True,
            radar_longitudinal_m=103.0,
            radar_lateral_m=204.0,
            radar_orientation_yaw_rad=0.25,
        )

        x, y, orientation = logic._flag_radar_pose(player, car, 4.0)

        self.assertAlmostEqual(x, -3.0)
        self.assertAlmostEqual(y, -4.0)
        self.assertAlmostEqual(orientation, 0.25)

    def test_yellow_radar_keeps_every_eligible_car(self) -> None:
        session = self._session(sector_flags=(1, 0, 0))
        player = session.drivers[0]
        cars = []
        for slot in range(2, 67):
            cars.append(
                DriverData(
                    slot_id=slot,
                    driver_name=f"Hazard {slot}",
                    vehicle_class="LMGT3",
                    position=slot,
                    position_in_class=slot,
                    speed_kmh=5.0,
                    lap_distance_m=1050.0 + slot,
                    under_yellow=True,
                    path_lateral_m=7.0 if slot == 2 else 1.0,
                    track_edge_m=6.0,
                )
            )
        session.drivers = [player, *cars]

        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        self.assertEqual(len(alert.cars), 65)
        self.assertEqual(alert.cars[0].path_lateral_m, 7.0)
        self.assertEqual(alert.cars[0].track_edge_m, 6.0)
        self.assertEqual(alert.cars[0].player_path_lateral_m, 0.0)

    def test_clear_track_does_not_create_yellow_from_a_running_car(self) -> None:
        alert = FlagsLogic({}).get_yellow_flag_car_info(self._session())

        self.assertFalse(alert.active)

    def test_blue_shows_only_the_causer_not_every_nearby_car(self) -> None:
        session = self._session()
        player = session.drivers[0]
        player.flag = 6
        player.speed_kmh = 150.0
        player.laps = 10
        # Causador: atrás, aproximando e com volta de vantagem.
        causer = DriverData(
            slot_id=2, driver_name="Fast Causer", vehicle_class="HYPER",
            position=1, speed_kmh=280.0, lap_distance_m=880.0, laps=11,
        )
        # Outros carros próximos aproximando, sem vantagem de volta.
        others = [
            DriverData(
                slot_id=slot, driver_name=f"Other {slot}",
                vehicle_class="LMGT3", position=slot, speed_kmh=260.0,
                lap_distance_m=1000.0 - 40.0 * slot, laps=10,
            )
            for slot in (3, 4, 5)
        ]
        session.drivers = [player, causer, *others]

        alert = FlagsLogic({}).get_blue_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertEqual([car.driver for car in alert.cars], ["CAUSER"])
        self.assertEqual(alert.driver, "CAUSER")

    def test_blue_shows_all_behind_inside_window_and_none_outside(self) -> None:
        session = self._session()
        player = session.drivers[0]
        player.flag = 6
        player.speed_kmh = 150.0
        near = DriverData(
            slot_id=2, driver_name="Near Car", vehicle_class="HYPER",
            position=1, speed_kmh=250.0, lap_distance_m=940.0,
        )
        far = DriverData(
            slot_id=3, driver_name="Far Car", vehicle_class="HYPER",
            position=2, speed_kmh=250.0, lap_distance_m=800.0,
        )
        ahead = DriverData(
            slot_id=4, driver_name="Ahead Car", vehicle_class="HYPER",
            position=3, speed_kmh=250.0, lap_distance_m=1060.0,
        )
        session.drivers = [player, far, ahead, near]

        alert = FlagsLogic({}).get_blue_flag_car_info(session)

        # Dois atrás dentro da janela aparecem; o da frente, fora do
        # critério de chegada, não entra.
        self.assertEqual(len(alert.cars), 2)
        self.assertEqual(
            sorted(car.distance for car in alert.cars), [-200.0, -60.0]
        )

    def test_yellow_shows_only_involved_not_every_car_in_zone(self) -> None:
        session = self._session(sector_flags=(1, 0, 0))
        player = session.drivers[0]
        player.flag = 1
        # Envolvido: praticamente parado à frente, marcado.
        hazard = DriverData(
            slot_id=2, driver_name="Stopped Hazard", vehicle_class="LMGT3",
            position=3, speed_kmh=0.0, lap_distance_m=1250.0,
            under_yellow=True,
        )
        # Apenas na zona: marcados, mas em ritmo normal de amarela.
        zone = [
            DriverData(
                slot_id=slot, driver_name=f"Zone {slot}",
                vehicle_class="LMGT3", position=slot, speed_kmh=170.0,
                lap_distance_m=1100.0 + 30.0 * slot, under_yellow=True,
            )
            for slot in (3, 4, 5)
        ]
        session.drivers = [player, hazard, *zone]

        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        self.assertTrue(alert.active)
        self.assertEqual([car.driver for car in alert.cars], ["HAZARD"])

    def test_yellow_without_hazard_shows_nobody_in_radar(self) -> None:
        session = self._session(sector_flags=(1, 0, 0))
        player = session.drivers[0]
        player.flag = 1
        zone = [
            DriverData(
                slot_id=slot, driver_name=f"Zone {slot}",
                vehicle_class="LMGT3", position=slot, speed_kmh=175.0,
                lap_distance_m=1000.0 + 40.0 * slot, under_yellow=True,
            )
            for slot in (2, 3, 4)
        ]
        session.drivers = [player, *zone]

        alert = FlagsLogic({}).get_yellow_flag_car_info(session)

        # Sem causador identificado, nenhum carro da zona entra no
        # radar (antes entrava o marcado mais proximo, que so estava
        # na zona): o cartao avisa sem apontar ninguem.
        self.assertTrue(alert.active)
        self.assertEqual(alert.cars, [])
        self.assertEqual(alert.driver, "BANDEIRA AMARELA")

    def test_no_flag_highlights_nobody(self) -> None:
        session = self._session()
        snapshot = FlagsLogic({}).update(session)
        self.assertFalse(snapshot.blue.active)
        self.assertEqual(snapshot.blue.cars, [])
        self.assertFalse(snapshot.yellow.active)
        self.assertEqual(snapshot.yellow.cars, [])

    def test_blue_two_lapping_inside_window_both_shown_outside_excluded(self) -> None:
        session = self._session()
        player = session.drivers[0]
        player.flag = 6
        player.speed_kmh = 150.0
        player.laps = 10
        cars = [
            DriverData(
                slot_id=2, driver_name="First Lapping", vehicle_class="HYPER",
                position=1, speed_kmh=280.0, lap_distance_m=900.0, laps=11,
            ),
            DriverData(
                slot_id=3, driver_name="Second Lapping", vehicle_class="HYPER",
                position=2, speed_kmh=275.0, lap_distance_m=820.0, laps=11,
            ),
            # Com vantagem de volta, mas fora da janela de tempo.
            DriverData(
                slot_id=4, driver_name="Far Lapping", vehicle_class="HYPER",
                position=3, speed_kmh=280.0, lap_distance_m=400.0, laps=11,
            ),
        ]
        session.drivers = [player, *cars]

        alert = FlagsLogic({}).get_blue_flag_car_info(session)

        self.assertEqual(
            [car.driver for car in alert.cars], ["LAPPING", "LAPPING"]
        )
        self.assertEqual(
            sorted(car.distance for car in alert.cars), [-180.0, -100.0]
        )


class FlagsRadarRulesTests(unittest.TestCase):
    """Regras da Joana para o radar do Flags, regra por regra."""

    def _blue_session(self, cars):
        session = FlagsLogicUnitTests._session()
        player = session.drivers[0]
        player.flag = 6
        player.speed_kmh = 150.0
        player.laps = 10
        player.laps_behind_leader = 1
        session.drivers = [player, *cars]
        return session

    @staticmethod
    def _car(slot, **kw):
        values = dict(
            slot_id=slot, driver_name=f"Car {slot}",
            vehicle_class="HYPER", position=slot, speed_kmh=280.0,
            lap_distance_m=900.0, laps=11,
        )
        values.update(kw)
        return DriverData(**values)

    def test_blue_same_lap_cars_never_enter(self) -> None:
        # Atras aproximando e a frente, mas da mesma volta (dados de
        # volta presentes, sem vantagem): nao sao causadores da azul.
        session = self._blue_session([
            self._car(2, lap_distance_m=920.0, laps=10,
                      laps_behind_leader=1),
            self._car(3, lap_distance_m=1080.0, laps=10,
                      laps_behind_leader=1),
        ])
        alert = FlagsLogic({}).get_blue_flag_car_info(session)
        self.assertTrue(alert.active)
        self.assertEqual(alert.cars, [])

    def test_blue_old_config_window_is_clamped_and_text_safe(self) -> None:
        # Config antiga: janela de 60 s nao pode mostrar carro a
        # 28,8 s de chegada; texto no lugar de numero nao quebra.
        session = self._blue_session([
            self._car(2, speed_kmh=250.0, lap_distance_m=200.0),
        ])
        for config in (
            {"blue_lookahead_seconds": 60},
            {"blue_lookahead_seconds": "60"},
            {"blue_lookahead_seconds": "abc"},
            {"blue_lookahead_seconds": None},
        ):
            alert = FlagsLogic(config).get_blue_flag_car_info(session)
            self.assertEqual(alert.cars, [], config)

    def test_blue_transition_flag_off_and_car_leaves_window(self) -> None:
        logic = FlagsLogic({})
        session = self._blue_session([self._car(2)])
        self.assertEqual(len(logic.update(session).blue.cars), 1)
        # Carro sai da janela de tempo: some do radar.
        session.drivers[1].lap_distance_m = 100.0
        self.assertEqual(logic.update(session).blue.cars, [])
        # Bandeira acabou: nenhum carro destacado.
        session.drivers[1].lap_distance_m = 900.0
        session.drivers[0].flag = 0
        snapshot = logic.update(session)
        self.assertFalse(snapshot.blue.active)
        self.assertEqual(snapshot.blue.cars, [])

    def test_yellow_zone_and_relative_slow_cars_never_enter(self) -> None:
        session = FlagsLogicUnitTests._session(sector_flags=(1, 0, 0))
        player = session.drivers[0]
        player.flag = 1
        player.speed_kmh = 200.0
        zone = DriverData(
            slot_id=2, driver_name="Zone Car", vehicle_class="LMGT3",
            position=2, speed_kmh=60.0, lap_distance_m=1300.0,
            under_yellow=True,
        )
        relative = DriverData(
            slot_id=3, driver_name="Slow GT", vehicle_class="LMGT3",
            position=3, speed_kmh=100.0, lap_distance_m=1250.0,
        )
        session.drivers = [player, zone, relative]
        alert = FlagsLogic({}).get_yellow_flag_car_info(session)
        self.assertTrue(alert.active)
        self.assertEqual(alert.cars, [])

    def test_fcy_only_marked_practically_stopped(self) -> None:
        session = FlagsLogicUnitTests._session(game_phase=6)
        player = session.drivers[0]
        stopped = DriverData(
            slot_id=2, driver_name="Stopped Car", vehicle_class="LMGT3",
            position=2, speed_kmh=0.0, lap_distance_m=1300.0,
            under_yellow=True,
        )
        rolling = DriverData(
            slot_id=3, driver_name="Rolling Car", vehicle_class="LMGT3",
            position=3, speed_kmh=70.0, lap_distance_m=1250.0,
            under_yellow=True,
        )
        unmarked = DriverData(
            slot_id=4, driver_name="Unmarked Car", vehicle_class="LMGT3",
            position=4, speed_kmh=0.0, lap_distance_m=1400.0,
        )
        session.drivers = [player, stopped, rolling, unmarked]
        # Mesmo com "carro lento" em 80 km/h na config antiga, FCY
        # nao aponta quem nao esta praticamente parado.
        alert = FlagsLogic(
            {"yellow_hazard_speed_kmh": 80}
        ).get_yellow_flag_car_info(session)
        self.assertTrue(alert.active)
        self.assertEqual([c.slot_id for c in alert.cars], [2])

    def test_yellow_transition_flag_off_removes_cars(self) -> None:
        logic = FlagsLogic({})
        session = FlagsLogicUnitTests._session(sector_flags=(1, 0, 0))
        session.drivers[1].speed_kmh = 5.0
        session.drivers[1].lap_distance_m = 1300.0
        self.assertEqual(len(logic.update(session).yellow.cars), 1)
        session.sector_flags = (0, 0, 0)
        session.drivers[1].speed_kmh = 160.0
        snapshot = logic.update(session)
        self.assertFalse(snapshot.yellow.active)
        self.assertEqual(snapshot.yellow.cars, [])

    def test_blue_and_yellow_simultaneous_do_not_mix_causers(self) -> None:
        session = self._blue_session([
            self._car(2, lap_distance_m=900.0),
            DriverData(
                slot_id=3, driver_name="Stopped Car",
                vehicle_class="LMGT3", position=3, speed_kmh=5.0,
                lap_distance_m=1400.0, laps=10,
            ),
        ])
        session.sector_flags = (0, 1, 0)
        snapshot = FlagsLogic({}).update(session)
        self.assertEqual(
            [c.slot_id for c in snapshot.blue.cars], [2]
        )
        self.assertEqual(
            [c.slot_id for c in snapshot.yellow.cars], [3]
        )
        self.assertTrue(snapshot.blue.cars[0].is_blue_context)
        self.assertFalse(snapshot.yellow.cars[0].is_blue_context)

    def test_old_config_text_booleans_and_numbers(self) -> None:
        session = self._blue_session([self._car(2)])
        logic = FlagsLogic({
            "show_blue_flag": "false",
            "show_yellow_flag": "false",
            "blue_lookahead_seconds": "10",
            "yellow_hazard_speed_kmh": "15",
        })
        snapshot = logic.update(session)
        self.assertFalse(snapshot.blue.active)
        self.assertFalse(snapshot.yellow.active)


if __name__ == "__main__":
    unittest.main()


class YellowCentralRuleTests(unittest.TestCase):
    """Flags, standings e mapa usam a mesma regra central de amarela."""

    def _session_with(self, **car: object):
        session = FlagsLogicUnitTests._session()
        hazard = session.drivers[1]
        for key, value in car.items():
            setattr(hazard, key, value)
        return session, hazard

    def test_slow_causer_without_official_flag_is_caught(self) -> None:
        # Caso que o Flags perdia e o standings pegava: carro muito
        # lento fora do box, sem marca oficial de bandeira/setor.
        session, hazard = self._session_with(
            driver_name="Stopped Car", speed_kmh=10.0, lap_distance_m=1400.0
        )
        from src.widget.base.yellow import (
            is_yellow_causer,
            standings_under_yellow,
        )

        self.assertTrue(standings_under_yellow(hazard, session))
        self.assertTrue(is_yellow_causer(hazard, session))
        alert = FlagsLogic({}).get_yellow_flag_car_info(session)
        self.assertTrue(alert.active)
        self.assertEqual([c.driver for c in alert.cars], ["CAR"])

    def test_causer_outside_radar_window_is_caught(self) -> None:
        session, _hazard = self._session_with(
            driver_name="Far Stopped", speed_kmh=5.0, lap_distance_m=4500.0
        )
        alert = FlagsLogic({}).get_yellow_flag_car_info(session)
        self.assertTrue(alert.active)
        self.assertEqual([c.driver for c in alert.cars], ["STOPPED"])

    def test_zone_car_fast_is_not_causer(self) -> None:
        session, hazard = self._session_with(
            speed_kmh=120.0, under_yellow=True
        )
        from src.widget.base.yellow import (
            is_yellow_causer,
            standings_under_yellow,
        )

        self.assertTrue(standings_under_yellow(hazard, session))
        self.assertFalse(is_yellow_causer(hazard, session))

    def test_slow_car_in_pits_is_not_causer(self) -> None:
        session, hazard = self._session_with(
            speed_kmh=10.0, in_pits=True
        )
        from src.widget.base.yellow import is_yellow_causer

        self.assertFalse(is_yellow_causer(hazard, session))
        alert = FlagsLogic({}).get_yellow_flag_car_info(session)
        self.assertFalse(alert.active)

    def test_standings_rule_unchanged_by_central_module(self) -> None:
        # Restricao da Joana: standings fica do jeito que esta. A
        # regra central tem que reproduzir EXATAMENTE a formula que o
        # standings usava inline, em toda combinacao de entradas.
        import itertools
        from types import SimpleNamespace

        from src.widget.base.yellow import standings_under_yellow

        def old_standings_formula(driver, session) -> bool:
            in_pits = bool(getattr(driver, "in_pits", False)) or bool(
                getattr(driver, "pitting", False)
            )
            return (
                bool(getattr(driver, "under_yellow", False))
                or int(getattr(driver, "flag", 0) or 0) in {1, 2}
                or (
                    float(getattr(driver, "speed_kmh", 0.0) or 0.0) < 28.8
                    and not in_pits
                    and not bool(getattr(driver, "in_garage", False))
                    and int(getattr(session, "game_phase", 0) or 0) >= 5
                    and int(getattr(driver, "finish_status", 0) or 0) == 0
                )
            )

        for under, flag, speed, pits, pitting, garage, phase, finish in (
            itertools.product(
                (False, True),
                (0, 1, 2, 6),
                (0.0, 28.7, 28.8, 120.0),
                (False, True),
                (False, True),
                (False, True),
                (0, 4, 5, 6),
                (0, 2),
            )
        ):
            driver = SimpleNamespace(
                under_yellow=under,
                flag=flag,
                speed_kmh=speed,
                in_pits=pits,
                pitting=pitting,
                in_garage=garage,
                finish_status=finish,
            )
            session = SimpleNamespace(game_phase=phase)
            self.assertEqual(
                standings_under_yellow(driver, session),
                old_standings_formula(driver, session),
                (under, flag, speed, pits, pitting, garage, phase, finish),
            )


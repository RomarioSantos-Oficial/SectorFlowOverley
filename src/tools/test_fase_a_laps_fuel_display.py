"""Fase A: voltas do cabeçalho do standings + fator limitante do Fuel Time.

O modelo de combustível NÃO muda (pedido da Joana): os testes de
combustível provam os mesmos números de antes, incluindo a média
simples com uma volta lenta dentro. Só a exibição ganha o fator
limitante já calculado.
"""
from __future__ import annotations

import unittest

from src.telemetry.models import DriverData, PlayerData, SessionData
from src.widget.fuel_time.fuel_time_tracker import FuelTimeTracker
from src.widget.fuel_time.fuel_time_widget import FuelTimeWidget
from src.widget.lap_projection import project_race_laps
from src.widget.standings.standings_logic import StandingsLogic


def driver(**kwargs) -> DriverData:
    defaults = dict(
        vehicle_class="LMGT3",
        position=1,
        position_in_class=1,
        laps=10,
        lap_distance_m=2500.0,
        last_lap_s=120.0,
    )
    defaults.update(kwargs)
    return DriverData(**defaults)


def session(drivers, **kwargs) -> SessionData:
    defaults = dict(
        connected=True,
        session=10,
        remaining_time_s=900.0,
        track_length_m=5000.0,
        drivers=drivers,
    )
    defaults.update(kwargs)
    return SessionData(**defaults)


class StandingsHeaderLapsTests(unittest.TestCase):
    def category(self, drivers, config=None, **session_kwargs):
        view = StandingsLogic(config or {}).build(
            session(drivers, **session_kwargs), {}, "MEM"
        )
        return view.categories[-1]

    def test_class_leader_is_player_counts_by_leader(self) -> None:
        player = driver(slot_id=1, driver_name="Player", is_player=True)
        category = self.category([player])
        self.assertEqual(category.current_lap, 11)
        self.assertEqual(category.total_laps_text, "19.0")
        self.assertIn("ref=class_leader", category.total_laps_calc)

    def test_player_not_lapped_counts_by_class_leader(self) -> None:
        leader = driver(slot_id=1, driver_name="Leader")
        player = driver(
            slot_id=2, driver_name="Player", position=2,
            position_in_class=2, lap_distance_m=1000.0,
            last_lap_s=121.0, is_player=True,
        )
        category = self.category([leader, player])
        self.assertEqual(category.current_lap, 11)
        self.assertEqual(category.total_laps_text, "19.0")
        self.assertIn("ref=class_leader", category.total_laps_calc)

    def test_class_leader_one_lap_ahead_counts_by_player(self) -> None:
        leader = driver(slot_id=1, driver_name="Leader", laps=11)
        player = driver(
            slot_id=2, driver_name="Player", position=2,
            position_in_class=2, last_lap_s=121.0,
            laps_behind_leader=1, is_player=True,
        )
        category = self.category([leader, player])
        # Sem a regra seria 12/20.0 (volta e total do líder); a corrida
        # do jogador é 11/19.0.
        self.assertEqual(category.current_lap, 11)
        self.assertEqual(category.total_laps_text, "19.0")
        self.assertIn("ref=player", category.total_laps_calc)

    def test_overall_leader_other_class_ends_race(self) -> None:
        overall = driver(
            slot_id=1, driver_name="Hyper", vehicle_class="Hypercar",
            laps=15, lap_distance_m=4500.0, last_lap_s=90.0,
        )
        player = driver(
            slot_id=2, driver_name="Player", position=2, is_player=True,
        )
        category = self.category(
            [overall, player], remaining_time_s=100.0
        )
        # Horizonte do líder geral: cruza em 9 s, mais uma volta de
        # 90 s depois do zero e a seguinte: bandeirada em 189 s.
        # Progresso do jogador: 10.5 + 189/120 = 12.075, ou seja,
        # volta 13 em andamento com 7,5% dela na bandeirada. Na
        # numeração exibida (volta atual = concluídas + 1) o total
        # é 13.1, nunca uma volta atrás da volta atual. Como o
        # cruzamento decisivo do líder geral cai 1 s antes do zero
        # (fronteira apertada), o decimal exibido desliza para o
        # inteiro garantido, 13.0, em vez de saltar entre inteiros
        # (regra da Joana: 18.9 -> 19.0 quando aperta).
        self.assertEqual(category.current_lap, 11)
        self.assertEqual(category.total_laps_text, "13.0")

    def test_planned_pit_loss_reduces_header_laps(self) -> None:
        player = driver(slot_id=1, driver_name="Player", is_player=True)
        without = self.category([player])
        with_pit = self.category(
            [driver(slot_id=1, driver_name="Player", is_player=True)],
            config={"planned_pit_loss_seconds": 120.0},
        )
        self.assertEqual(without.total_laps_text, "19.0")
        # 120 s de perda a 120 s/volta = 1 volta a menos no tempo.
        self.assertEqual(with_pit.total_laps_text, "18.0")
        self.assertIn("pit_loss=120s", with_pit.total_laps_calc)

    def test_very_slow_yellow_lap_does_not_set_the_pace(self) -> None:
        # Última volta muito lenta (amarela geral/incidente): o ritmo
        # de referência continua o típico, não o da volta atípica.
        player = driver(
            slot_id=1, driver_name="Player", is_player=True,
            last_lap_s=180.0, best_lap_s=120.0,
        )
        category = self.category([player])
        self.assertEqual(category.total_laps_text, "19.0")


class LapProjectionPitTests(unittest.TestCase):
    def test_small_pit_loss_keeps_integer_finish(self) -> None:
        player = driver(slot_id=1, is_player=True)
        result = project_race_laps(
            session([player]), player, [player], pit_loss_s=30.0
        )
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.final_laps, 18.75)
        self.assertEqual(result.finish_laps, 19.0)

    def test_no_pit_loss_is_previous_model(self) -> None:
        player = driver(slot_id=1, is_player=True)
        result = project_race_laps(session([player]), player, [player])
        self.assertIsNotNone(result)
        self.assertEqual(result.final_laps, 19.0)
        self.assertEqual(result.finish_laps, 19.0)


class FuelNumbersUnchangedTests(unittest.TestCase):
    def run_tracker(self, fuel_by_lap, energy_by_lap):
        tracker = FuelTimeTracker({})
        data = None
        for lap, (fuel, energy) in enumerate(
            zip(fuel_by_lap, energy_by_lap)
        ):
            player_driver = driver(
                slot_id=1, is_player=True, laps=lap,
            )
            data = tracker.update(session(
                [player_driver],
                player=PlayerData(
                    fuel_liters=fuel,
                    fuel_capacity_liters=100.0,
                    lap=lap,
                    virtual_energy=energy,
                ),
            ))
        return data

    def test_average_and_pit_numbers_are_the_same_as_before(self) -> None:
        # Voltas de 3.0 L e 3.5 L: média simples 3.25 L/volta.
        data = self.run_tracker([50.0, 47.0, 43.5], [0.90, 0.86, 0.825])
        self.assertEqual(data.sample_count, 2)
        self.assertAlmostEqual(data.fuel_per_lap_l, 3.25)
        self.assertAlmostEqual(data.energy_per_lap_pct, 3.75)
        self.assertAlmostEqual(data.fuel_laps, 43.5 / 3.25)
        self.assertEqual(data.pit_limiting, "combustível")
        self.assertAlmostEqual(data.pit_in_laps, 43.5 / 3.25 - 1.0)

    def test_slow_lap_still_enters_average_model_unchanged(self) -> None:
        # A Joana pediu para NÃO mudar o modelo: a volta lenta de
        # 2.0 L continua na média simples (3.0+3.5+2.0)/3.
        data = self.run_tracker(
            [50.0, 47.0, 43.5, 41.5], [0.90, 0.86, 0.825, 0.80]
        )
        self.assertEqual(data.sample_count, 3)
        self.assertAlmostEqual(data.fuel_per_lap_l, 8.5 / 3.0)

    def test_energy_can_be_the_limiting_factor(self) -> None:
        data = self.run_tracker([50.0, 47.0], [0.90, 0.70])
        self.assertAlmostEqual(data.fuel_per_lap_l, 3.0)
        self.assertEqual(data.pit_limiting, "energia")
        self.assertAlmostEqual(data.pit_in_laps, 70.0 / 20.0 - 1.0)

    def test_fuel_widget_paints_limiting_factor_at_minimum_size(self) -> None:
        from PySide6.QtGui import QPixmap
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        widget = FuelTimeWidget("fuel_time", {})
        widget.resize(300, 145)
        data = self.run_tracker([50.0, 47.0], [0.90, 0.70])
        widget.data = data
        pixmap = QPixmap(widget.size())
        widget.render(pixmap)
        self.assertFalse(pixmap.isNull())

    def test_pit_text_shows_limiting_factor_only(self) -> None:
        self.assertEqual(
            FuelTimeWidget._pit_text(3.2, "energia"), "3.2 v · energia"
        )
        self.assertEqual(
            FuelTimeWidget._pit_text(3.2, "combustível"),
            "3.2 v · combustível",
        )
        self.assertEqual(FuelTimeWidget._pit_text(3.2, ""), "3.2 v")
        self.assertEqual(FuelTimeWidget._pit_text(None, "energia"), "--")


if __name__ == "__main__":
    unittest.main()

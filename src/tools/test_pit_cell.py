from __future__ import annotations

import pathlib
import unittest

from src.telemetry.models import DriverData, SessionData
from src.widget.base.pit_cell import pit_cell_text
from src.widget.standings.standings_logic import StandingsLogic

ROOT = pathlib.Path(__file__).resolve().parents[2]


def cell(**overrides):
    values = dict(
        now=100.0,
        anchor=100.0,
        active_pit=True,
        label="",
        pit_time_s=42.0,
        stop_lap=10,
        exit_lap=None,
        completed_laps=9,
        show_stop_lap=True,
        alternate_seconds=3.0,
        pit_time_laps=2,
        stop_lap_laps=3,
    )
    values.update(overrides)
    return pit_cell_text(**values)


class PitCellTests(unittest.TestCase):
    def test_alternates_every_three_seconds(self) -> None:
        self.assertEqual(cell(now=100.0), "42 s")
        self.assertEqual(cell(now=102.9), "42 s")
        self.assertEqual(cell(now=103.0), "V 10")
        self.assertEqual(cell(now=105.9), "V 10")
        self.assertEqual(cell(now=106.0), "42 s")

    def test_independent_lap_durations_example(self) -> None:
        # Tempo por 2 voltas, volta da parada por 3 (exemplo da Joana).
        base = dict(active_pit=False, exit_lap=10)
        self.assertIn(cell(completed_laps=10, **base), {"42 s", "V 10"})
        self.assertIn(cell(completed_laps=11, **base), {"42 s", "V 10"})
        self.assertEqual(cell(completed_laps=12, **base), "V 10")
        self.assertEqual(cell(completed_laps=13, **base), "")

    def test_stop_lap_can_be_disabled(self) -> None:
        self.assertEqual(cell(now=103.0, show_stop_lap=False), "42 s")
        self.assertEqual(
            cell(
                active_pit=False,
                exit_lap=10,
                completed_laps=12,
                show_stop_lap=False,
            ),
            "",
        )

    def test_stop_lap_only_in_race_session(self) -> None:
        # Practice/quali: só o tempo de pit, sem alternar para V 10,
        # nem durante a parada nem depois da saída.
        self.assertEqual(cell(now=103.0, is_race=False), "42 s")
        self.assertEqual(cell(now=106.0, is_race=False), "42 s")
        base = dict(active_pit=False, exit_lap=10, is_race=False)
        self.assertEqual(cell(completed_laps=10, **base), "42 s")
        self.assertEqual(cell(completed_laps=11, **base), "42 s")
        # O tempo expira pelas voltas dele; a volta da parada não
        # segura a célula em practice/quali.
        self.assertEqual(cell(completed_laps=12, **base), "")
        # Sem volta registrada (practice não registra), o tempo
        # depois da saída continua aparecendo.
        self.assertEqual(
            cell(completed_laps=10, stop_lap=None, **base), "42 s"
        )

    def test_label_priority_and_no_stop_no_invention(self) -> None:
        self.assertEqual(cell(label="GAR"), "GAR")
        self.assertEqual(cell(label="DNF"), "DNF")
        self.assertEqual(
            cell(active_pit=False, stop_lap=None, exit_lap=None), ""
        )

    def test_logic_records_and_updates_stop_lap_each_stop(self) -> None:
        driver = DriverData(
            slot_id=1,
            driver_name="Pit Driver",
            vehicle_class="LMGT3",
            position=1,
            laps=9,
            in_pits=True,
        )
        session = SessionData(connected=True, session=10, drivers=[driver])
        logic = StandingsLogic(
            {
                "show_pit_status": True,
                "pit_status_laps": 2,
                "show_pit_stop_lap": True,
                "pit_stop_lap_laps": 3,
            }
        )
        row = logic.build(session, {}, "MEM").categories[0].rows[0]
        self.assertEqual(row.pit_stop_lap, 10)
        self.assertTrue(row.pit_status_visible)

        driver.in_pits = False
        driver.laps = 10
        logic.build(session, {}, "MEM")
        driver.laps = 12
        row = logic.build(session, {}, "MEM").categories[0].rows[0]
        self.assertEqual(row.pit_cell_text, "V 10")
        driver.laps = 13
        row = logic.build(session, {}, "MEM").categories[0].rows[0]
        self.assertFalse(row.pit_status_visible)

        # Segunda parada atualiza volta e tempo.
        driver.laps = 19
        driver.in_pits = True
        row = logic.build(session, {}, "MEM").categories[0].rows[0]
        self.assertEqual(row.pit_stop_lap, 20)
        self.assertTrue(row.pit_status_visible)

    def test_logic_practice_and_quali_show_only_pit_time(self) -> None:
        for session_number in (1, 5):  # Practice e Quali
            driver = DriverData(
                slot_id=1,
                driver_name="Pit Driver",
                vehicle_class="LMGT3",
                position=1,
                laps=9,
                in_pits=True,
            )
            session = SessionData(
                connected=True, session=session_number, drivers=[driver]
            )
            logic = StandingsLogic(
                {
                    "show_pit_status": True,
                    "pit_status_laps": 2,
                    "show_pit_stop_lap": True,
                    "pit_stop_lap_laps": 3,
                }
            )
            row = logic.build(session, {}, "MEM").categories[0].rows[0]
            # Volta da parada nem é registrada fora de corrida.
            self.assertEqual(row.pit_stop_lap, 0)
            self.assertTrue(row.pit_status_visible)
            self.assertNotIn("V ", row.pit_cell_text)

            driver.in_pits = False
            driver.laps = 10
            logic.build(session, {}, "MEM")
            driver.laps = 11
            row = logic.build(session, {}, "MEM").categories[0].rows[0]
            self.assertTrue(row.pit_status_visible)
            self.assertNotIn("V ", row.pit_cell_text)
            driver.laps = 12
            row = logic.build(session, {}, "MEM").categories[0].rows[0]
            self.assertFalse(row.pit_status_visible)

    def test_session_change_clears_previous_stop(self) -> None:
        driver = DriverData(
            slot_id=1,
            driver_name="Pit Driver",
            vehicle_class="LMGT3",
            position=1,
            laps=9,
            in_pits=True,
        )
        race = SessionData(connected=True, session=10, drivers=[driver])
        logic = StandingsLogic(
            {
                "show_pit_status": True,
                "pit_status_laps": 2,
                "show_pit_stop_lap": True,
                "pit_stop_lap_laps": 3,
            }
        )
        row = logic.build(race, {}, "MEM").categories[0].rows[0]
        self.assertEqual(row.pit_stop_lap, 10)

        # Troca para quali: estado da parada da corrida não vaza.
        driver.in_pits = False
        driver.laps = 10
        quali = SessionData(connected=True, session=5, drivers=[driver])
        row = logic.build(quali, {}, "MEM").categories[0].rows[0]
        self.assertEqual(row.pit_stop_lap, 0)
        self.assertFalse(row.pit_status_visible)

    def test_editor_exposes_pit_width_font_and_controls(self) -> None:
        editor = (
            ROOT / "src/widget/standings/standings_editor.py"
        ).read_text(encoding="utf-8")
        widget = (
            ROOT / "src/widget/standings/standings_widget.py"
        ).read_text(encoding="utf-8")
        # Aba Pit própria e alcançável: todos os controles do pit
        # juntos, sem ficar escondidos no meio de outras abas.
        self.assertIn('("Pit", (self._build_pit,))', editor)
        for label in (
            "Tempo/status do pit:",
            "Largura da coluna Tempo do pit:",
            "Manter tempo do pit por:",
            "Fonte da célula do pit:",
            "Mostrar volta da parada no pit:",
            "Alternar tempo/volta do pit a cada:",
            "Manter volta da parada por:",
        ):
            self.assertIn(label, editor)
        self.assertIn('self._set_column_width("pit", value)', editor)
        self.assertIn('"brand", "pit"}', widget)
        # Fonte própria + controles da volta da parada salvam pelas
        # chaves lidas pela lógica/widget.
        for key in (
            "show_pit_status",
            "pit_status_laps",
            "pit_font_size",
            "show_pit_stop_lap",
            "pit_alternate_seconds",
            "pit_stop_lap_laps",
        ):
            self.assertIn(f'self._set("{key}"', editor)
        self.assertIn('self._section_font("pit_font_size"', widget)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import pathlib
import unittest

from src.telemetry.models import DriverData, SessionData
from src.widget.base.pit_cell import (
    format_pit_time,
    pit_cell_parts,
    pit_cell_text,
)
from src.widget.standings.standings_logic import StandingsLogic

ROOT = pathlib.Path(__file__).resolve().parents[2]


def cell(**overrides):
    values = dict(
        now=100.0,
        anchor=100.0,
        active_pit=True,
        label="",
        pit_time_s=71.0,
        stop_lap=33,
        exit_lap=None,
        completed_laps=32,
        show_stop_lap=True,
        pit_time_laps=2,
        stop_lap_laps=3,
    )
    values.update(overrides)
    return pit_cell_text(**values)


class PitCellTests(unittest.TestCase):
    def test_lap_and_time_side_by_side_without_alternating(self) -> None:
        # Referência da Joana: L33 amarelo | 1:11 branco, juntos.
        for now in (100.0, 102.9, 103.0, 130.0):
            self.assertEqual(cell(now=now), "L33 1:11")
        parts = pit_cell_parts(
            active_pit=True,
            label="",
            pit_time_s=71.0,
            stop_lap=33,
            exit_lap=None,
            completed_laps=32,
            show_stop_lap=True,
        )
        self.assertEqual(parts.stop_lap_text, "L33")
        self.assertEqual(parts.pit_time_text, "1:11")
        self.assertEqual(format_pit_time(42), "0:42")
        self.assertEqual(format_pit_time(3661), "1:01:01")

    def test_independent_lap_durations_example(self) -> None:
        # Tempo por 2 voltas, volta da parada por 3.
        base = dict(active_pit=False, exit_lap=33)
        self.assertEqual(cell(completed_laps=33, **base), "L33 1:11")
        self.assertEqual(cell(completed_laps=34, **base), "L33 1:11")
        self.assertEqual(cell(completed_laps=35, **base), "L33")
        self.assertEqual(cell(completed_laps=36, **base), "")
        # Se a volta expirar antes, fica só o tempo.
        self.assertEqual(
            cell(
                completed_laps=35,
                pit_time_laps=3,
                stop_lap_laps=2,
                **base,
            ),
            "1:11",
        )

    def test_single_digit_stop_lap_has_space(self) -> None:
        # "L 6" com espaco, alinhando com "L33".
        self.assertEqual(cell(stop_lap=6), "L 6 1:11")
        self.assertEqual(cell(stop_lap=33), "L33 1:11")

    def test_stop_lap_can_be_disabled(self) -> None:
        self.assertEqual(cell(show_stop_lap=False), "1:11")
        self.assertEqual(
            cell(
                active_pit=False,
                exit_lap=33,
                completed_laps=35,
                show_stop_lap=False,
            ),
            "",
        )

    def test_stop_lap_only_in_race_session(self) -> None:
        # Practice/quali: só o tempo de pit, sem L33, nem durante a
        # parada nem depois da saída.
        self.assertEqual(cell(is_race=False), "1:11")
        base = dict(active_pit=False, exit_lap=33, is_race=False)
        self.assertEqual(cell(completed_laps=33, **base), "1:11")
        self.assertEqual(cell(completed_laps=34, **base), "1:11")
        # O tempo expira pelas voltas dele; a volta da parada não
        # segura a célula em practice/quali.
        self.assertEqual(cell(completed_laps=35, **base), "")
        # Sem volta registrada (practice não registra), o tempo
        # depois da saída continua aparecendo.
        self.assertEqual(
            cell(completed_laps=33, stop_lap=None, **base), "1:11"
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
        self.assertEqual(row.pit_stop_lap_text, "L10")
        self.assertRegex(row.pit_time_text, r"^0:0\d$")
        self.assertEqual(
            row.pit_cell_text,
            f"{row.pit_stop_lap_text} {row.pit_time_text}",
        )

        driver.in_pits = False
        driver.laps = 10
        logic.build(session, {}, "MEM")
        driver.laps = 12
        row = logic.build(session, {}, "MEM").categories[0].rows[0]
        self.assertEqual(row.pit_cell_text, "L10")
        self.assertEqual(row.pit_stop_lap_text, "L10")
        self.assertEqual(row.pit_time_text, "")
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
            self.assertNotIn("L", row.pit_cell_text)

            driver.in_pits = False
            driver.laps = 10
            logic.build(session, {}, "MEM")
            driver.laps = 11
            row = logic.build(session, {}, "MEM").categories[0].rows[0]
            self.assertTrue(row.pit_status_visible)
            self.assertNotIn("L", row.pit_cell_text)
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
            "Manter volta da parada por:",
            "Fundo da célula de pit:",
            "Cor da volta da parada:",
            "Largura da caixinha da volta da parada:",
            "Fundo da caixinha da volta da parada:",
            "Cor do tempo de pit:",
        ):
            self.assertIn(label, editor)
        # Larguras crescem juntas na proporcao 40/60: volta com
        # 40% da celula geral e tempo com os outros 60%.
        self.assertIn("on_pit_column_width", editor)
        self.assertIn("on_pit_lap_width", editor)
        self.assertIn("pit_widths_state", editor)
        self.assertIn('"brand", "pit"}', widget)
        # Fonte própria + controles da volta da parada salvam pelas
        # chaves lidas pela lógica/widget.
        for key in (
            "show_pit_status",
            "pit_status_laps",
            "pit_font_size",
            "show_pit_stop_lap",
            "pit_stop_lap_laps",
        ):
            self.assertIn(f'self._set("{key}"', editor)
        self.assertIn('self._section_font("pit_font_size"', widget)
        # Sem alternância e sem separador: uma célula só, fundo do
        # tempo preenchendo tudo e a volta numa caixinha dentro
        # dela, cores e largura da caixinha editáveis na aba Pit.
        self.assertNotIn("pit_alternate_seconds", editor)
        self.assertNotIn("pit_alternate_seconds", widget)
        for key in (
            "pit_background",
            "pit_stop_lap_background",
            "pit_stop_lap_text",
            "pit_time_text",
        ):
            self.assertIn(f'"{key}"', editor)
            self.assertIn(f'colors.get("{key}"', widget)
        self.assertNotIn("pit_separator", editor)
        self.assertNotIn("pit_separator", widget)
        self.assertIn('self.config["pit_stop_lap_width"] = lap', editor)
        self.assertIn("cell.width() * 0.40", widget)
        self.assertIn("cell.width() * 0.60", widget)
        self.assertIn("value / 0.40", editor)
        self.assertIn("pit_stop_lap_text", widget)
        self.assertIn("pit_time_text", widget)
        self.assertIn('("pit", 124.0)', widget)


if __name__ == "__main__":
    unittest.main()

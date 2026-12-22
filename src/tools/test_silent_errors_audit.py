"""Auditoria de erros silenciosos (2026-12-22).

Regressoes: volta pendente descartada ao fechar, banco de voltas
corrompido impedindo abrir, geometria invalida abortando o lote e
dados aprendidos apagados pela atualizacao do instalador.
"""
from __future__ import annotations

import os
import queue
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.laps.archive import LapArchiveStore, LapRecorder
from src.private_data import user_data_directory
from src.ui.config_io import drain_geometry_queue


class GeometryQueueValidationTests(unittest.TestCase):
    def test_invalid_item_does_not_abort_batch(self) -> None:
        geometry_queue: queue.Queue = queue.Queue()
        geometry_queue.put(("delta", "x", 0.2, 0.3, 0.15, "", 0))
        geometry_queue.put(("", 0.1, 0.2, 0.3, 0.15, "", 0))
        geometry_queue.put(("map", 0.1, float("nan"), 0.3, 0.15, "", 0))
        geometry_queue.put(("radar", 0.1, 0.2, 0.3, 0.15, "", "um"))
        geometry_queue.put(("flags", 0.4, 0.5, 0.2, 0.1, "padrao", 1))
        self.assertEqual(
            drain_geometry_queue(geometry_queue),
            [
                ("radar", 0.1, 0.2, 0.3, 0.15, "", None),
                ("flags", 0.4, 0.5, 0.2, 0.1, "padrao", 1),
            ],
        )


class LapArchiveRecoveryTests(unittest.TestCase):
    def test_corrupt_database_is_backed_up_and_recreated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lap_archive.sqlite3"
            path.write_bytes(b"isto nao e sqlite")
            store = LapArchiveStore(path)
            self.assertEqual(store.all_personal_bests(), [])
            backups = list(Path(tmp).glob("lap_archive.sqlite3.corrupt-*.bak"))
            self.assertEqual(len(backups), 1)

    def test_old_schema_missing_columns_is_migrated(self) -> None:
        import sqlite3

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lap_archive.sqlite3"
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE personal_bests (record_id TEXT PRIMARY KEY)"
            )
            connection.commit()
            connection.close()
            store = LapArchiveStore(path)
            self.assertEqual(store.all_personal_bests(), [])


class PendingLapFlushTests(unittest.TestCase):
    def test_finish_session_saves_pending_lap(self) -> None:
        saved = []
        race_laps = []
        finished = []

        class FakeStore:
            def save_if_better(self, record):
                saved.append(record)
                return [record]

            def record_race_lap(self, session_key, lap):
                race_laps.append((session_key, lap))

            def finish_race_session(self, session_key, *, keep_sessions=50):
                finished.append((session_key, keep_sessions))

        recorder = LapRecorder(FakeStore())  # type: ignore[arg-type]
        recorder._session_key = "sessao"
        recorder._track = "Spa"
        recorder._pending_samples = [
            (index / 100.0, index / 100.0 * 90.0, 1.0, 0.0, 200.0)
            for index in range(101)
        ]
        recorder._pending_scoring_laps = 3
        recorder._last_scoring_laps = 4
        recorder._last_session = SimpleNamespace(
            track_length_m=7000.0, race_finished=True
        )
        recorder._last_driver = SimpleNamespace(
            last_lap_s=90.0,
            last_lap_invalidated=False,
            last_sector1_s=30.0,
            last_sector2_s=30.0,
            last_sector3_s=30.0,
            vehicle_class="LMGT3",
            vehicle_model="Carro",
            vehicle_filename="carro.veh",
            car_number="7",
            slot_id=1,
            driver_name="Joana",
        )
        recorder.finish_session()
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].lap_seconds, 90.0)
        # A mesma volta pendente tambem entra no relatorio pos-corrida.
        self.assertEqual(len(race_laps), 1)
        self.assertEqual(race_laps[0][0], "sessao")
        self.assertEqual(race_laps[0][1].lap_number, 4)
        self.assertEqual(race_laps[0][1].lap_seconds, 90.0)
        self.assertEqual(finished, [("sessao", 50)])


class UserDataDirectoryTests(unittest.TestCase):
    def test_learned_data_moves_out_of_install_and_migrates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "instalacao"
            legacy = root / "data" / "track_maps"
            legacy.mkdir(parents=True)
            (legacy / "spa.json").write_text("{}", encoding="utf-8")
            local_app_data = Path(tmp) / "localappdata"
            with mock.patch.dict(
                os.environ, {"LOCALAPPDATA": str(local_app_data)}
            ):
                destination = user_data_directory(root, "track_maps")
            self.assertEqual(
                destination,
                local_app_data / "SectorFlow" / "data" / "track_maps",
            )
            self.assertTrue((destination / "spa.json").is_file())
            # Origem preservada: migracao copia, nao apaga.
            self.assertTrue((legacy / "spa.json").is_file())


class EditorCodeTests(unittest.TestCase):
    def test_driver_combos_save_codes_not_translated_text(self) -> None:
        source = Path(
            "src/widget/driver_panel/driver_panel_editor.py"
        ).read_text(encoding="utf-8")
        self.assertIn("interval.currentData()", source)
        self.assertIn("style.currentData()", source)
        self.assertNotIn("interval.currentTextChanged", source)
        self.assertNotIn("style.currentTextChanged", source)

    def test_weather_temperature_carries_unit(self) -> None:
        source = Path(
            "src/widget/weather/weather_widget.py"
        ).read_text(encoding="utf-8")
        self.assertIn("_temperature_text(sample.track_temp_c)", source)
        self.assertIn("_temperature_text(forecast.air_temp_c)", source)


if __name__ == "__main__":
    unittest.main()

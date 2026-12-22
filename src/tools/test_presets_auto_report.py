"""Presets unidos ao perfil, automático por carro/pista e relatório."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.laps.archive import LapArchiveStore
from src.laps.race_report import RaceLap, RaceSession, analyze_race
from src.ui.presets import (
    active_preset_id,
    create_layout_preset,
    delete_layout_preset,
    ensure_layout_presets,
    layout_preset_items,
    match_auto_preset,
    preset_snapshot,
    rename_layout_preset,
    set_preset_auto_rule,
    sync_active_preset,
)


def _config() -> dict:
    return {
        "theme": "alto_contraste",
        "widgets": {
            "delta": {"enabled": True, "position": {"x": 0.1, "y": 0.2}},
            "standings": {"enabled": True, "position": {"x": 0.0, "y": 0.0}},
            "relative": {"enabled": False, "position": {"x": 0.0, "y": 0.5}},
        },
    }


class LayoutPresetTests(unittest.TestCase):
    def test_geral_is_default_and_builtins_seeded(self) -> None:
        config = _config()
        self.assertTrue(ensure_layout_presets(config))
        self.assertEqual(active_preset_id(config), "geral")
        self.assertEqual(
            [pid for pid, _name, _b in layout_preset_items(config)],
            ["geral", "treino", "corrida", "streamer", "minimalista"],
        )
        self.assertFalse(ensure_layout_presets(config))

    def test_snapshot_seeds_enabled_states_and_keeps_positions(self) -> None:
        config = _config()
        ensure_layout_presets(config)
        snapshot = preset_snapshot(config, "minimalista")
        self.assertTrue(snapshot["delta"]["enabled"])
        self.assertTrue(snapshot["relative"]["enabled"])
        self.assertFalse(snapshot["standings"]["enabled"])
        self.assertEqual(
            snapshot["delta"]["position"], {"x": 0.1, "y": 0.2}
        )

    def test_each_preset_keeps_its_own_positions(self) -> None:
        config = _config()
        ensure_layout_presets(config)
        config["layout_preset"] = "corrida"
        preset_snapshot(config, "corrida")
        config["widgets"]["delta"]["position"] = {"x": 0.9, "y": 0.9}
        sync_active_preset(config)
        config["layout_preset"] = "treino"
        treino = preset_snapshot(config, "treino")
        self.assertEqual(
            treino["delta"]["position"], {"x": 0.9, "y": 0.9}
        )
        config["widgets"] = treino
        config["widgets"]["delta"]["position"] = {"x": 0.3, "y": 0.3}
        sync_active_preset(config)
        corrida = preset_snapshot(config, "corrida")
        self.assertEqual(
            corrida["delta"]["position"], {"x": 0.9, "y": 0.9}
        )

    def test_create_duplicate_rename_delete_custom_preset(self) -> None:
        config = _config()
        ensure_layout_presets(config)
        mine = create_layout_preset(config, "Minha corrida")
        self.assertEqual(
            config["layout_presets"][mine]["widgets"]["delta"]["enabled"],
            True,
        )
        copy_id = create_layout_preset(
            config, "Cópia", duplicate_from=mine
        )
        rename_layout_preset(config, copy_id, "Cópia renomeada")
        self.assertEqual(
            config["layout_presets"][copy_id]["name"],
            "Cópia renomeada",
        )
        config["layout_preset"] = copy_id
        delete_layout_preset(config, copy_id)
        self.assertEqual(active_preset_id(config), "geral")
        with self.assertRaises(ValueError):
            delete_layout_preset(config, "corrida")
        with self.assertRaises(ValueError):
            rename_layout_preset(config, "corrida", "Outra")

    def test_auto_match_priority_and_global_switch(self) -> None:
        config = _config()
        ensure_layout_presets(config)
        set_preset_auto_rule(
            config, "treino", enabled=True, track="Le Mans"
        )
        set_preset_auto_rule(
            config, "corrida", enabled=True,
            car="Ferrari 296", track="Le Mans",
        )
        set_preset_auto_rule(
            config, "streamer", enabled=True, car="Ferrari"
        )
        self.assertEqual(
            match_auto_preset(
                config, car="Ferrari 296 GT3", track="Le Mans"
            ),
            "corrida",
        )
        self.assertEqual(
            match_auto_preset(config, car="Porsche 911", track="Le Mans"),
            "treino",
        )
        self.assertEqual(
            match_auto_preset(config, car="Ferrari 499P", track="Spa"),
            "streamer",
        )
        self.assertIsNone(
            match_auto_preset(config, car="Porsche", track="Spa")
        )
        config["auto_presets_enabled"] = False
        self.assertIsNone(
            match_auto_preset(
                config, car="Ferrari 296", track="Le Mans"
            )
        )


class RaceReportTests(unittest.TestCase):
    def _laps(self) -> list[RaceLap]:
        return [
            RaceLap(1, 100.0, 30.0, 40.0, 30.0, position=5,
                    position_in_class=3, fuel_fraction=0.9),
            RaceLap(2, 98.0, 29.0, 39.0, 30.0, position=4,
                    position_in_class=2, fuel_fraction=0.8),
            RaceLap(3, 130.0, 35.0, 55.0, 40.0, pit=True, position=8),
            RaceLap(4, 97.0, 29.5, 38.0, 29.5, position=3,
                    position_in_class=2, fuel_fraction=0.6,
                    penalties=1),
            RaceLap(5, 120.0, invalid=True, position=3),
        ]

    def test_analysis_ignores_pit_and_invalid_by_default(self) -> None:
        report = analyze_race(self._laps())
        self.assertEqual(report["laps_total"], 5)
        self.assertEqual(report["laps_clean"], 3)
        self.assertEqual(report["pit_laps"], 1)
        self.assertEqual(report["invalid_laps"], 1)
        self.assertEqual(report["best_lap"], 97.0)
        self.assertEqual(report["best_lap_number"], 4)
        self.assertAlmostEqual(report["average_lap"], 295.0 / 3.0)
        self.assertAlmostEqual(report["theoretical_lap"], 96.5)
        self.assertEqual(report["position_start"], 5)
        self.assertEqual(report["position_end"], 3)
        self.assertEqual(report["penalties_end"], 1)
        self.assertAlmostEqual(report["fuel_used_fraction"], 0.3)

    def test_analysis_can_include_pit(self) -> None:
        report = analyze_race(
            self._laps(), {"include_pit_laps": True}
        )
        self.assertEqual(report["laps_clean"], 4)

    def test_store_round_trip_and_prune(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = LapArchiveStore(Path(folder) / "laps.sqlite3")
            for index in range(3):
                key = f"sessao-{index}"
                store.start_race_session(
                    RaceSession(
                        session_key=key, track="Le Mans",
                        category="LMGT3", car_model="Ferrari 296",
                        session_number=10, started_at=1000.0 + index,
                    ),
                    "offline",
                )
                store.record_race_lap(
                    key, RaceLap(1, 98.0, 29.0, 39.0, 30.0)
                )
                store.finish_race_session(key, keep_sessions=2)
            sessions = store.race_sessions("offline")
            self.assertEqual(len(sessions), 2)
            self.assertEqual(sessions[0].kind, "race")
            self.assertEqual(sessions[0].lap_count, 1)
            laps = store.race_laps(sessions[0].session_key)
            self.assertEqual(laps[0].lap_seconds, 98.0)
            self.assertTrue(
                store.delete_race_session(sessions[0].session_key)
            )
            self.assertEqual(len(store.race_sessions("offline")), 1)


if __name__ == "__main__":
    unittest.main()

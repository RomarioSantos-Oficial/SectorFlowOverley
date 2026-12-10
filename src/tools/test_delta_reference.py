from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.laps.archive import LapArchiveStore, LapRecord, LapRecorder

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# Direto do arquivo: o pacote src.widget.delta importa QtGui no __init__.
_pb = _load(
    "delta_personal_best_pure", "src/widget/delta/delta_personal_best.py"
)
DeltaPositionSynchronizer = _pb.DeltaPositionSynchronizer
normalize_trace = _pb.normalize_trace
reference_delta = _pb.reference_delta


def make_trace(lap_seconds: float = 100.0, offset_s: float = 0.0):
    """Traço sintético: tempo por distância com ritmo variado por trecho."""
    points = []
    # Ritmo: 0-25% em 30% do tempo, 25-50% em 20%, 50-75% em 30%, resto 20%.
    anchors = [(0.0, 0.0), (0.25, 0.30), (0.50, 0.50), (0.75, 0.80), (1.0, 1.0)]
    for index in range(101):
        fraction = index / 100.0
        for (d0, t0), (d1, t1) in zip(anchors, anchors[1:]):
            if d0 <= fraction <= d1:
                ratio = 0.0 if d1 == d0 else (fraction - d0) / (d1 - d0)
                elapsed = (t0 + (t1 - t0) * ratio) * lap_seconds
                break
        points.append(
            {"distance": fraction, "elapsed_s": elapsed + offset_s}
        )
    return points


class ReferenceDeltaTests(unittest.TestCase):
    def test_identical_lap_delta_is_zero_everywhere(self) -> None:
        trace = make_trace(100.0)
        for fraction, elapsed in [(0.0, 0.0), (0.25, 30.0), (0.5, 50.0),
                                  (0.75, 80.0), (1.0, 100.0)]:
            self.assertAlmostEqual(
                reference_delta(trace, fraction, elapsed, 100.0), 0.0, places=6
            )

    def test_offset_trace_origin_does_not_create_false_delta(self) -> None:
        # Amostras gravadas com o relógio já andando (origem deslocada):
        # dirigindo igual à referência, o delta tem que ser ~0.
        trace = make_trace(100.0, offset_s=2.5)
        self.assertAlmostEqual(
            reference_delta(trace, 0.5, 50.0, 100.0), 0.0, places=5
        )
        self.assertAlmostEqual(
            reference_delta(trace, 0.25, 30.0, 100.0), 0.0, places=5
        )

    def test_slower_and_faster_sign_and_magnitude_by_position(self) -> None:
        trace = make_trace(100.0)
        # 2% mais lento em toda a volta: perda cresce com a posição.
        self.assertAlmostEqual(
            reference_delta(trace, 0.5, 51.0, 100.0), 1.0, places=6
        )
        self.assertAlmostEqual(
            reference_delta(trace, 1.0, 102.0, 100.0), 2.0, places=6
        )
        # Ganho concentrado no segundo trecho.
        self.assertAlmostEqual(
            reference_delta(trace, 0.25, 30.0, 100.0), 0.0, places=6
        )
        self.assertAlmostEqual(
            reference_delta(trace, 0.5, 49.2, 100.0), -0.8, places=6
        )

    def test_interpolation_between_samples(self) -> None:
        trace = make_trace(100.0)
        # Entre 25% (30s) e 50% (50s): em 37,5% a referência marca 40s.
        self.assertAlmostEqual(
            reference_delta(trace, 0.375, 40.4, 100.0), 0.4, places=6
        )

    def test_contaminated_or_partial_trace_is_rejected(self) -> None:
        partial = [p for p in make_trace() if p["distance"] >= 0.4]
        self.assertIsNone(reference_delta(partial, 0.5, 50.0, 100.0))
        regressed = make_trace()
        regressed[60] = {"distance": 0.60, "elapsed_s": 10.0}
        self.assertIsNone(normalize_trace(regressed, 100.0))
        self.assertIsNone(reference_delta([], 0.5, 50.0, 100.0))

    def test_position_sync_resets_when_lap_wraps_without_counter(self) -> None:
        sync = DeltaPositionSynchronizer()
        sync.update(9900.0, 99.0, 200.0, 5, track_length_m=10000.0)
        # Cruzou a linha: distância e relógio reiniciam, contador ainda não.
        self.assertAlmostEqual(
            sync.update(40.0, 0.8, 200.0, 5, track_length_m=10000.0), 40.0
        )


def make_record(**overrides) -> LapRecord:
    values = dict(
        record_id="r1", scope="category", track="Le Mans",
        category="LMGT3", car_model="Ferrari 296", car_filename="ferrari296",
        car_number="51", slot_id=1, lap_seconds=230.0,
        sector1=70.0, sector2=80.0, sector3=80.0,
        trace=make_trace(230.0), saved_at=0.0, track_length_m=13626.0,
    )
    values.update(overrides)
    return LapRecord(**values)


class ReferenceSelectionTests(unittest.TestCase):
    def test_other_category_or_layout_reference_is_not_used(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = LapArchiveStore(Path(folder) / "pb.sqlite3")
            store.save_if_better(make_record())
            self.assertIsNotNone(store.best(
                "Le Mans", "LMGT3", track_length_m=13626.0))
            # Outra categoria: sem referência.
            self.assertIsNone(store.best(
                "Le Mans", "Hypercar", track_length_m=13626.0))
            # Mesmo nome de pista, outro layout/comprimento: sem referência.
            self.assertIsNone(store.best(
                "Le Mans", "LMGT3", track_length_m=9000.0))
            # Outra pista: sem referência.
            self.assertIsNone(store.best(
                "Spa", "LMGT3", track_length_m=7004.0))

    def test_category_spelling_variants_share_reference(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = LapArchiveStore(Path(folder) / "pb.sqlite3")
            store.save_if_better(make_record(
                category="Garage 56", car_model="Chevrolet Camaro ZL1",
                car_filename="camaro"))
            self.assertIsNotNone(store.best("Le Mans", "Innovative"))
            self.assertIsNotNone(store.best("Le Mans", "IC"))
            # LMP2 ELMS não mistura com LMP2 WEC.
            store.save_if_better(make_record(
                category="LMP2_ELMS", car_model="Oreca 07",
                car_filename="oreca07", lap_seconds=210.0,
                sector1=70.0, sector2=70.0, sector3=70.0,
                trace=make_trace(210.0)))
            self.assertIsNotNone(store.best("Le Mans", "P2E"))
            self.assertIsNone(store.best("Le Mans", "LMP2"))

    def test_model_scope_does_not_use_other_car(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = LapArchiveStore(Path(folder) / "pb.sqlite3")
            store.save_if_better(make_record())
            self.assertIsNotNone(store.best(
                "Le Mans", "LMGT3", "Ferrari 296", "ferrari296", "model"))
            self.assertIsNone(store.best(
                "Le Mans", "LMGT3", "Porsche 911", "porsche911", "model"))

    def test_pit_lap_does_not_become_reference(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = LapArchiveStore(Path(folder) / "pb.sqlite3")
            recorder = LapRecorder(store)
            recorder._pending_samples = [
                (index / 100.0, index * 2.3, 1.0, 0.0, 200.0)
                for index in range(101)
            ]
            recorder._pending_contaminated = True
            recorder._pending_scoring_laps = 3
            recorder._pending_since = 0.0
            driver = SimpleNamespace(
                is_player=True, slot_id=1, driver_name="Joana",
                vehicle_class="LMGT3", vehicle_model="Ferrari 296",
                vehicle_filename="ferrari296", car_number="51",
                laps=4, lap_number=5, lap_distance_m=100.0,
                time_into_lap_s=2.0, last_lap_s=230.0,
                last_sector1_s=70.0, last_sector2_s=80.0, last_sector3_s=80.0,
                last_lap_invalidated=False, in_pits=False, pitting=False,
                in_garage=False, live_scoring={},
            )
            session = SimpleNamespace(
                connected=True, track_name="Le Mans", session=1,
                start_event_time_s=0.0, track_length_m=13626.0,
                current_time_s=1000.0, drivers=[driver],
                player=SimpleNamespace(
                    current_lap_invalidated=False, throttle=1.0, brake=0.0,
                    speed_kmh=200.0, lap=4,
                ),
                telemetry_paused=False, is_replay_active=False,
                player_has_vehicle=True, in_realtime=True,
                race_finished=False,
            )
            recorder._session_key = "test|1"
            recorder._session_identity_key = recorder._session_identity(session)
            recorder._track = "Le Mans"
            recorder._lap_marker = 5
            recorder._last_scoring_laps = 4
            saved = recorder.observe(session)
            self.assertEqual(saved, [])
            self.assertIsNone(store.best("Le Mans", "LMGT3"))


if __name__ == "__main__":
    unittest.main()

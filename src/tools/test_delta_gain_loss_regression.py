from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.laps.archive import LapArchiveStore, LapRecord, LapRecorder
from src.laps.timing import current_lap_elapsed_s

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
reference_delta = _pb.reference_delta

TRACK_LENGTH = 7004.0
# Ritmo realista por trecho: tempo acumulado nos âncoras da volta.
ANCHORS = [
    (0.00, 0.0), (0.10, 13.0), (0.25, 30.0), (0.40, 44.0),
    (0.55, 60.0), (0.70, 76.0), (0.85, 94.0), (1.00, 110.0),
]
LAP_SECONDS = ANCHORS[-1][1]


def true_elapsed(fraction: float) -> float:
    for (d0, t0), (d1, t1) in zip(ANCHORS, ANCHORS[1:]):
        if d0 <= fraction <= d1:
            return t0 + (t1 - t0) * (fraction - d0) / (d1 - d0)
    return LAP_SECONDS


def recorded_samples(first_m: float = 100.0, last_m: float = 6900.0,
                     step_m: float = 7.0):
    """Amostras como o gravador recebe: 1ª depois da linha, última antes."""
    samples = []
    distance = first_m
    while distance <= last_m:
        fraction = distance / TRACK_LENGTH
        samples.append((fraction, true_elapsed(fraction), 1.0, 0.0, 200.0))
        distance += step_m
    return samples


def legacy_trace() -> list[dict[str, float]]:
    """Traço como a versão antiga gravava (o que já está no disco dela).

    Cabeça plana com o tempo da primeira amostra desde a distância 0,
    interior multiplicado por oficial/tempo_da_última_amostra e cauda
    plana no tempo oficial.
    """
    samples = recorded_samples()
    first_fraction, first_elapsed = samples[0][0], samples[0][1]
    last_fraction, last_elapsed = samples[-1][0], samples[-1][1]
    factor = LAP_SECONDS / last_elapsed
    points = []
    for index in range(1401):
        fraction = index / 1400.0
        if fraction <= first_fraction:
            elapsed = first_elapsed * factor
        elif fraction >= last_fraction:
            elapsed = LAP_SECONDS
        else:
            elapsed = true_elapsed(fraction) * factor
        points.append({"distance": fraction, "elapsed_s": elapsed})
    return points


def make_record(trace, **overrides) -> LapRecord:
    values = dict(
        record_id="r1", scope="category", track="Spa",
        category="LMGT3", car_model="Ferrari 296 LMGT3",
        car_filename="Ferrari_296_LMGT3.VEH",
        car_number="51", slot_id=1, lap_seconds=LAP_SECONDS,
        sector1=36.0, sector2=37.0, sector3=37.0,
        trace=trace, saved_at=0.0, track_length_m=TRACK_LENGTH,
    )
    values.update(overrides)
    return LapRecord(**values)


class GainLossRegressionTests(unittest.TestCase):
    def test_identical_lap_shows_zero_gain_loss_everywhere(self) -> None:
        # Sintoma da Joana: andando igual (ou mais rápido no setor) a
        # linha mostrava perda. Com a primeira amostra 100 m depois da
        # linha e a última 104 m antes dela, o delta da volta idêntica
        # tem que ser ~0 em qualquer posição, gravado e relido do disco.
        trace = LapRecorder._resample(
            recorded_samples(), TRACK_LENGTH, lap_seconds=LAP_SECONDS
        )
        self.assertIsNotNone(trace)
        with tempfile.TemporaryDirectory() as folder:
            store = LapArchiveStore(Path(folder) / "pb.sqlite3")
            store.save_if_better(make_record(trace))
            for scope in ("category", "model"):
                record = store.best(
                    "Spa", "LMGT3", "Ferrari 296 LMGT3",
                    "Ferrari_296_LMGT3.VEH", scope,
                    track_length_m=TRACK_LENGTH,
                )
                self.assertIsNotNone(record, scope)
                for percent in range(5, 100, 5):
                    fraction = percent / 100.0
                    delta = reference_delta(
                        record.trace, fraction,
                        true_elapsed(fraction), record.lap_seconds,
                    )
                    self.assertAlmostEqual(delta, 0.0, delta=0.05,
                                           msg=f"{scope} {percent}%")

    def test_faster_in_sector_shows_gain_and_slower_shows_loss(self) -> None:
        trace = LapRecorder._resample(
            recorded_samples(), TRACK_LENGTH, lap_seconds=LAP_SECONDS
        )
        # 0,6 s mais rápido até o meio da volta: ganho (negativo).
        delta = reference_delta(
            trace, 0.55, true_elapsed(0.55) - 0.6, LAP_SECONDS
        )
        self.assertAlmostEqual(delta, -0.6, delta=0.05)
        # 0,6 s mais lento no mesmo ponto: perda (positivo).
        delta = reference_delta(
            trace, 0.55, true_elapsed(0.55) + 0.6, LAP_SECONDS
        )
        self.assertAlmostEqual(delta, 0.6, delta=0.05)

    def test_legacy_saved_trace_is_reconstructed_not_distorted(self) -> None:
        # O arquivo que ela já tem foi gravado no formato antigo; a
        # leitura reconstrói sem a distorção em "S" (antes: +0,6 s de
        # perda falsa a 25% da volta andando idêntico).
        trace = legacy_trace()
        for percent in (10, 25, 40, 55, 70, 85):
            fraction = percent / 100.0
            delta = reference_delta(
                trace, fraction, true_elapsed(fraction), LAP_SECONDS
            )
            self.assertAlmostEqual(delta, 0.0, delta=0.15,
                                   msg=f"{percent}%")
        faster = reference_delta(
            trace, 0.40, true_elapsed(0.40) - 0.5, LAP_SECONDS
        )
        self.assertLess(faster, -0.3)

    def test_model_scope_survives_filename_format_change(self) -> None:
        # Memória compartilhada e REST publicam o arquivo do carro em
        # formatos diferentes; a separação por modelo tem que achar a
        # mesma referência nos dois, e nunca a de outro carro.
        trace = LapRecorder._resample(
            recorded_samples(), TRACK_LENGTH, lap_seconds=LAP_SECONDS
        )
        with tempfile.TemporaryDirectory() as folder:
            store = LapArchiveStore(Path(folder) / "pb.sqlite3")
            store.save_if_better(make_record(
                trace,
                car_filename=r"LMGT3\Ferrari_296_LMGT3.VEH",
            ))
            for model, filename in (
                ("Ferrari 296 LMGT3", "ferrari296lmgt3"),
                ("Ferrari 296 LMGT3", ""),
                ("", r"LMGT3\Ferrari_296_LMGT3.VEH"),
            ):
                self.assertIsNotNone(
                    store.best("Spa", "LMGT3", model, filename, "model",
                               track_length_m=TRACK_LENGTH),
                    (model, filename),
                )
            self.assertIsNone(store.best(
                "Spa", "LMGT3", "Porsche 911 GT3 R", "porsche911", "model",
                track_length_m=TRACK_LENGTH,
            ))

    def test_contaminated_reference_is_not_used_nor_deleted(self) -> None:
        trace = LapRecorder._resample(
            recorded_samples(), TRACK_LENGTH, lap_seconds=LAP_SECONDS
        )
        with tempfile.TemporaryDirectory() as folder:
            store = LapArchiveStore(Path(folder) / "pb.sqlite3")
            # Setores de outra volta: não somam o tempo oficial.
            store.save_if_better(make_record(
                trace, sector1=30.0, sector2=30.0, sector3=30.0,
            ))
            self.assertIsNone(store.best(
                "Spa", "LMGT3", track_length_m=TRACK_LENGTH))
            # O registro continua no arquivo dela, só não é usado.
            # copias de categoria e modelo continuam no arquivo dela
            self.assertEqual(len(store.all_personal_bests()), 2)

    def test_trace_incompatible_with_official_time_is_rejected(self) -> None:
        trace = [
            {"distance": index / 100.0, "elapsed_s": index * 0.8}
            for index in range(101)
        ]
        # Traço fecha em 80 s para uma volta oficial de 110 s.
        self.assertIsNone(reference_delta(trace, 0.5, 55.0, LAP_SECONDS))

    def test_current_lap_time_uses_telemetry_clock_pair(self) -> None:
        # Método do TinyPedal: mElapsedTime - mLapStartET da
        # telemetria, mesmo com mTimeIntoLap/scoring divergindo.
        driver = SimpleNamespace(
            live_scoring={
                "vehicle_elapsed_time_s": 1030.0,
                "telemetry_lap_start_event_time_s": 1000.0,
                "time_into_lap_s": 25.0,
                "lap_start_event_time_s": 998.0,
            },
            vehicle_elapsed_time_s=1030.0,
            telemetry_lap_start_event_time_s=1000.0,
            time_into_lap_s=25.0,
            lap_start_event_time_s=998.0,
        )
        session = SimpleNamespace(
            current_time_s=1032.0, current_event_time_s=1032.0,
        )
        self.assertAlmostEqual(current_lap_elapsed_s(driver, session), 30.0)


if __name__ == "__main__":
    unittest.main()

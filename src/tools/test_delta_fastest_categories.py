"""Volta mais rapida por categoria no Delta, com fila.

Regressao reportada pela Joana: a faixa so mostrava a volta mais
rapida do lider geral, em vez de mostrar em todas as categorias
quando o carro mais rapido de cada uma faz a volta. Causas: o padrao
de fabrica limitava o anuncio a categoria do jogador e, mesmo com
todas as categorias, so o primeiro anuncio de cada atualizacao era
emitido, sem fila para os seguintes.
"""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_animation = _load(
    "delta_animation_categories", "src/widget/delta/delta_animation.py"
)
FastestAnnouncementQueue = _animation.FastestAnnouncementQueue

_migration = _load("config_migration_categories", "src/ui/config_migration.py")


def _load_tracker():
    # Pacote falso: o pacote real importa o editor (QtGui) no __init__.
    package = types.ModuleType("delta_pkg")
    package.__path__ = []
    sys.modules["delta_pkg"] = package
    logo = types.ModuleType("delta_pkg.delta_logo_manager")

    class _LogoManager:
        project_root = ROOT

        def match(self, *args, **kwargs):
            return SimpleNamespace(manufacturer="Marca", path="")

    logo.DeltaLogoManager = _LogoManager
    sys.modules["delta_pkg.delta_logo_manager"] = logo
    _load("delta_pkg.delta_models", "src/widget/delta/delta_models.py")
    classes = _load(
        "src.widget.base.classes", "src/widget/base/classes.py"
    )
    for name in ("src", "src.widget", "src.widget.base", "src.widget.standings"):
        if name not in sys.modules:
            stub = types.ModuleType(name)
            stub.__path__ = []
            sys.modules[name] = stub
    sys.modules["src.widget.base.classes"] = classes
    assets = types.ModuleType("src.widget.standings.standings_assets")
    assets.live_driver_country = lambda _name: ("", "")
    sys.modules["src.widget.standings.standings_assets"] = assets
    tracker_module = _load(
        "delta_pkg.delta_session_tracker",
        "src/widget/delta/delta_session_tracker.py",
    )
    return tracker_module.DeltaSessionTracker(_LogoManager())


def _driver(name, vehicle_class, best, position, is_player=False):
    return SimpleNamespace(
        driver_name=name,
        vehicle_class=vehicle_class,
        team_name="",
        vehicle_name="",
        vehicle_filename="",
        pit_group="",
        best_lap_s=best,
        position=position,
        position_in_class=1,
        is_player=is_player,
        nationality="",
        country_code="",
    )


def _session(drivers, current_time=100.0):
    return SimpleNamespace(
        track_name="Silverstone",
        session=10,
        max_laps=0,
        current_time_s=current_time,
        drivers=drivers,
        player=SimpleNamespace(vehicle_model=""),
    )


class TrackerCategoryTests(unittest.TestCase):
    def test_each_category_announces_its_fastest(self) -> None:
        tracker = _load_tracker()
        base = [
            _driver("Hyper A", "Hypercar", 63.555, 1),
            _driver("GT3 A", "LMGT3", 92.0, 20, is_player=True),
            _driver("P2 A", "LMP2", 75.0, 8),
        ]
        first = tracker.update(_session(base))
        # Primeira leitura sem anunciar volta ja existente.
        self.assertEqual(first.new_announcements, [])

        improved = [
            _driver("Hyper A", "Hypercar", 63.555, 1),
            _driver("GT3 B", "LMGT3", 91.5, 19),
            _driver("GT3 A", "LMGT3", 92.0, 20, is_player=True),
            _driver("P2 A", "LMP2", 75.0, 8),
        ]
        result = tracker.update(_session(improved, 160.0))
        self.assertEqual(
            [item.driver_name for item in result.new_announcements],
            ["GT3 B"],
        )

    def test_two_categories_same_update_both_announce(self) -> None:
        tracker = _load_tracker()
        base = [
            _driver("Hyper A", "Hypercar", 64.0, 1),
            _driver("GT3 A", "LMGT3", 92.0, 20, is_player=True),
        ]
        tracker.update(_session(base))
        improved = [
            _driver("Hyper B", "Hypercar", 63.555, 1),
            _driver("GT3 B", "LMGT3", 91.5, 19),
            _driver("GT3 A", "LMGT3", 92.0, 20, is_player=True),
        ]
        result = tracker.update(_session(improved, 160.0))
        self.assertEqual(
            {item.driver_name for item in result.new_announcements},
            {"Hyper B", "GT3 B"},
        )

    def test_player_class_scope_still_respected_when_chosen(self) -> None:
        tracker = _load_tracker()
        base = [
            _driver("Hyper A", "Hypercar", 64.0, 1),
            _driver("GT3 A", "LMGT3", 92.0, 20, is_player=True),
        ]
        tracker.update(_session(base), scope="player_class")
        improved = [
            _driver("Hyper B", "Hypercar", 63.555, 1),
            _driver("GT3 A", "LMGT3", 92.0, 20, is_player=True),
        ]
        result = tracker.update(
            _session(improved, 160.0), scope="player_class"
        )
        self.assertEqual(result.new_announcements, [])


class QueueTests(unittest.TestCase):
    def test_queue_shows_each_announcement_in_turn(self) -> None:
        queue = FastestAnnouncementQueue()
        queue.enqueue(
            ["hyper", "gt3"],
            visible_seconds=5.0,
            fade_seconds=0.3,
            always_visible=False,
            now=100.0,
        )
        item, alpha = queue.tick(5.0, 0.3, False, now=102.0)
        self.assertEqual((item, alpha), ("hyper", 1.0))
        # Nova volta de outra categoria durante a exibicao entra na fila.
        queue.enqueue(["p2"], 5.0, 0.3, False, now=103.0)
        item, _alpha = queue.tick(5.0, 0.3, False, now=106.0)
        self.assertEqual(item, "gt3")
        item, _alpha = queue.tick(5.0, 0.3, False, now=112.0)
        self.assertEqual(item, "p2")
        item, alpha = queue.tick(5.0, 0.3, False, now=118.0)
        self.assertIsNone(item)
        self.assertEqual(alpha, 0.0)

    def test_always_visible_cycles_queue_and_keeps_last(self) -> None:
        queue = FastestAnnouncementQueue()
        queue.enqueue(["hyper", "gt3"], 5.0, 0.3, True, now=100.0)
        item, alpha = queue.tick(5.0, 0.3, True, now=104.0)
        self.assertEqual((item, alpha), ("hyper", 1.0))
        item, alpha = queue.tick(5.0, 0.3, True, now=106.0)
        self.assertEqual((item, alpha), ("gt3", 1.0))
        item, alpha = queue.tick(5.0, 0.3, True, now=10_000.0)
        self.assertEqual((item, alpha), ("gt3", 1.0))

    def test_clear_drops_current_and_pending(self) -> None:
        queue = FastestAnnouncementQueue()
        queue.enqueue(["hyper", "gt3"], 5.0, 0.3, False, now=100.0)
        queue.clear()
        item, alpha = queue.tick(5.0, 0.3, False, now=101.0)
        self.assertIsNone(item)
        self.assertEqual(alpha, 0.0)


class MigrationTests(unittest.TestCase):
    def test_saved_player_class_scope_migrates_once_to_all(self) -> None:
        data = {
            "widgets": {"delta": {"fastest_lap_scope": "player_class"}},
            "profiles": {
                "p1": {
                    "widgets": {
                        "delta": {"fastest_lap_scope": "player_class"}
                    }
                }
            },
            "defaults_migration_version": 1,
        }
        factory = {"widgets": {"delta": {"fastest_lap_scope": "all_classes"}}}
        self.assertTrue(_migration.migrate_saved_config(data, factory))
        self.assertEqual(
            data["widgets"]["delta"]["fastest_lap_scope"], "all_classes"
        )
        self.assertEqual(
            data["profiles"]["p1"]["widgets"]["delta"][
                "fastest_lap_scope"
            ],
            "all_classes",
        )
        # Escolha posterior da usuaria nao e sobrescrita de novo.
        data["widgets"]["delta"]["fastest_lap_scope"] = "player_class"
        _migration.migrate_saved_config(data, factory)
        self.assertEqual(
            data["widgets"]["delta"]["fastest_lap_scope"], "player_class"
        )


if __name__ == "__main__":
    unittest.main()

"""Persistencia de posicao/tamanho dos widgets entre reinicios.

Regressao: widgets em processo isolado publicam a geometria com 7
itens (widget, x, y, largura, altura, perfil, monitor), mas quem
recolhia a fila so aceitava 5/6 e descartava tudo em silencio.
Arrastar parecia funcionar na sessao e ao reiniciar o
programa/computador delta, mapa, lap timer, pneus, radar, flags e
driver panel voltavam a posicao padrao salva.
"""
from __future__ import annotations

import json
import queue
import tempfile
import unittest
from pathlib import Path

from src.ui.config_io import atomic_write_json, drain_geometry_queue
from src.ui.config_migration import migrate_saved_config


class DrainGeometryQueueTests(unittest.TestCase):
    def test_current_seven_item_geometry_is_kept(self) -> None:
        geometry_queue: queue.Queue = queue.Queue()
        geometry_queue.put(("delta", 0.11, 0.22, 0.30, 0.15, "padrao", 1))
        geometry_queue.put(("driver_panel", 0.5, 0.8, 0.4, 0.12, "", 0))
        self.assertEqual(
            drain_geometry_queue(geometry_queue),
            [
                ("delta", 0.11, 0.22, 0.30, 0.15, "padrao", 1),
                ("driver_panel", 0.5, 0.8, 0.4, 0.12, "", 0),
            ],
        )

    def test_legacy_formats_kept_and_garbage_dropped(self) -> None:
        geometry_queue: queue.Queue = queue.Queue()
        geometry_queue.put(("map", 0.1, 0.1, 0.2, 0.2))
        geometry_queue.put(("radar", 0.1, 0.1, 0.2, 0.2, "padrao"))
        geometry_queue.put("lixo")
        geometry_queue.put(("flags", 0.1))
        self.assertEqual(len(drain_geometry_queue(geometry_queue)), 2)

    def test_moved_widget_position_survives_restart(self) -> None:
        # Mover -> salvar (atomico) -> "reiniciar" relendo do disco.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "widgets.json"
            config = {
                "active_profile": "padrao",
                "widgets": {
                    "delta": {
                        "enabled": True,
                        "position": {"x": 0.02, "y": 0.02},
                        "size": {"width": 0.2, "height": 0.1},
                        "monitor": 0,
                    }
                },
                "profiles": {
                    "padrao": {
                        "widgets": {
                            "delta": {
                                "enabled": True,
                                "position": {"x": 0.02, "y": 0.02},
                                "size": {"width": 0.2, "height": 0.1},
                                "monitor": 0,
                            }
                        }
                    }
                },
            }
            geometry_queue: queue.Queue = queue.Queue()
            geometry_queue.put(
                ("delta", 0.61, 0.73, 0.25, 0.12, "padrao", 1)
            )
            for widget_id, x, y, width, height, _profile, monitor in (
                drain_geometry_queue(geometry_queue)
            ):
                widget = config["widgets"][widget_id]
                widget["position"] = {"x": x, "y": y}
                widget["size"] = {"width": width, "height": height}
                widget["monitor"] = monitor
                config["profiles"]["padrao"]["widgets"][widget_id] = dict(
                    widget
                )
            atomic_write_json(path, config)

            reloaded = json.loads(path.read_text(encoding="utf-8"))
            delta = reloaded["widgets"]["delta"]
            self.assertEqual(delta["position"], {"x": 0.61, "y": 0.73})
            self.assertEqual(delta["size"], {"width": 0.25, "height": 0.12})
            self.assertEqual(delta["monitor"], 1)

    def test_old_config_migration_preserves_saved_position(self) -> None:
        factory = {
            "widgets": {
                "delta": {
                    "enabled": True,
                    "position": {"x": 0.02, "y": 0.02},
                    "size": {"width": 0.2, "height": 0.1},
                    "monitor": 0,
                }
            },
            "defaults": {},
        }
        saved = {
            "widgets": {
                "delta": {
                    "enabled": True,
                    "position": {"x": 0.61, "y": 0.73},
                    "size": {"width": 0.25, "height": 0.12},
                    "monitor": 1,
                }
            },
            "defaults": {},
            "profiles": {},
        }
        migrate_saved_config(saved, factory)
        delta = saved["widgets"]["delta"]
        self.assertEqual(delta["position"], {"x": 0.61, "y": 0.73})
        self.assertEqual(delta["monitor"], 1)


if __name__ == "__main__":
    unittest.main()

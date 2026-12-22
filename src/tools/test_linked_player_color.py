"""Cor vinculada do piloto: linha do piloto = volta mais rapida."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from src.ui.overlay_manager import OverlayManager

ROOT = Path(__file__).resolve().parents[2]


class LinkedPlayerColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_open_syncs_and_edits_propagate_both_ways(self) -> None:
        config = json.loads(
            (ROOT / "src" / "config" / "widgets.json").read_text(
                encoding="utf-8"
            )
        )
        # Config antiga divergente: delta roxo, piloto rosa.
        config["widgets"]["delta"]["colors"]["fastest"] = "#6036AE"
        config["widgets"]["delta"]["colors"]["fastest_panel"] = "#6036AE"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "widgets.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            manager = OverlayManager(path)
            widgets = manager.config_data["widgets"]
            self.assertEqual(
                widgets["delta"]["colors"]["fastest"], "#B51B69"
            )

            updated = copy.deepcopy(widgets["standings"])
            updated["colors"]["player_background"] = "#00AAFF"
            manager.update_widget_config("standings", updated)
            widgets = manager.config_data["widgets"]
            self.assertEqual(
                widgets["relative"]["colors"]["player_background"],
                "#00AAFF",
            )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest"], "#00AAFF"
            )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest_panel"], "#00AAFF"
            )

            updated = copy.deepcopy(widgets["delta"])
            updated["colors"]["fastest"] = "#FF8800"
            manager.update_widget_config("delta", updated)
            widgets = manager.config_data["widgets"]
            self.assertEqual(
                widgets["standings"]["colors"]["player_background"],
                "#FF8800",
            )
            self.assertEqual(
                widgets["relative"]["colors"]["player_background"],
                "#FF8800",
            )
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(
                saved["widgets"]["standings"]["colors"][
                    "player_background"
                ],
                "#FF8800",
            )


if __name__ == "__main__":
    unittest.main()

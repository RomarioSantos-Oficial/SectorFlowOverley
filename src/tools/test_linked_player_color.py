"""Cores separadas: linha do piloto x volta rapida/GAR/DNF/DQ.

Pedido da Joana (2026-12-22): apenas a cor do nome/linha do
piloto separada; volta mais rapida, GAR, DNF e DQ continuam
juntas -- escolher a cor de um escolhe a dos outros, sem a do
nome mudar junto. Padrao das duas continua rosa #B51B69.
"""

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


class SeparatedPlayerColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _manager(self, folder: str, mutate=None) -> OverlayManager:
        config = json.loads(
            (ROOT / "src" / "config" / "widgets.json").read_text(
                encoding="utf-8"
            )
        )
        if mutate is not None:
            mutate(config)
        path = Path(folder) / "widgets.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        return OverlayManager(path)

    def test_defaults_stay_pink_in_both_groups(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            manager = self._manager(folder)
            widgets = manager.config_data["widgets"]
            for widget_id in ("standings", "relative"):
                colors = widgets[widget_id]["colors"]
                self.assertEqual(colors["player_background"], "#B51B69")
                self.assertEqual(
                    colors["fastest_status_background"], "#B51B69"
                )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest"], "#B51B69"
            )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest_panel"], "#B51B69"
            )

    def test_old_linked_config_seeds_joint_from_player_color(self) -> None:
        def mutate(config):
            # Config antiga: sem a chave nova, tudo vinculado na
            # cor personalizada do piloto; delta divergente.
            # Vale para widgets, defaults e perfis salvos.
            configurations = [config.get("widgets"), config.get("defaults")]
            configurations.extend(
                profile.get("widgets")
                for profile in config.get("profiles", {}).values()
                if isinstance(profile, dict)
            )
            for configuration in configurations:
                if not isinstance(configuration, dict):
                    continue
                for widget_id in ("standings", "relative"):
                    widget = configuration.get(widget_id)
                    if not isinstance(widget, dict):
                        continue
                    colors = widget.setdefault("colors", {})
                    colors.pop("fastest_status_background", None)
                    colors["player_background"] = "#00AAFF"
                delta = configuration.get("delta")
                if isinstance(delta, dict):
                    colors = delta.setdefault("colors", {})
                    colors["fastest"] = "#6036AE"
                    colors["fastest_panel"] = "#6036AE"

        with tempfile.TemporaryDirectory() as folder:
            manager = self._manager(folder, mutate)
            widgets = manager.config_data["widgets"]
            for widget_id in ("standings", "relative"):
                colors = widgets[widget_id]["colors"]
                self.assertEqual(colors["player_background"], "#00AAFF")
                self.assertEqual(
                    colors["fastest_status_background"], "#00AAFF"
                )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest"], "#00AAFF"
            )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest_panel"], "#00AAFF"
            )

    def test_player_row_edit_does_not_touch_joint_group(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            manager = self._manager(folder)
            widgets = manager.config_data["widgets"]

            updated = copy.deepcopy(widgets["standings"])
            updated["colors"]["player_background"] = "#00AAFF"
            manager.update_widget_config("standings", updated)
            widgets = manager.config_data["widgets"]
            self.assertEqual(
                widgets["standings"]["colors"]["player_background"],
                "#00AAFF",
            )
            self.assertEqual(
                widgets["relative"]["colors"]["player_background"],
                "#00AAFF",
            )
            # Grupo conjunto intacto.
            for widget_id in ("standings", "relative"):
                self.assertEqual(
                    widgets[widget_id]["colors"][
                        "fastest_status_background"
                    ],
                    "#B51B69",
                )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest"], "#B51B69"
            )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest_panel"], "#B51B69"
            )

    def test_joint_edit_moves_group_without_player_row(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            manager = self._manager(folder)
            widgets = manager.config_data["widgets"]

            # Pelo editor do Relative.
            updated = copy.deepcopy(widgets["relative"])
            updated["colors"]["fastest_status_background"] = "#FF8800"
            manager.update_widget_config("relative", updated)
            widgets = manager.config_data["widgets"]
            self.assertEqual(
                widgets["standings"]["colors"][
                    "fastest_status_background"
                ],
                "#FF8800",
            )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest"], "#FF8800"
            )
            self.assertEqual(
                widgets["delta"]["colors"]["fastest_panel"], "#FF8800"
            )
            # Linha do piloto intacta nos dois.
            for widget_id in ("standings", "relative"):
                self.assertEqual(
                    widgets[widget_id]["colors"]["player_background"],
                    "#B51B69",
                )

            # Pelo editor do Delta (volta rapida) tambem.
            updated = copy.deepcopy(widgets["delta"])
            updated["colors"]["fastest"] = "#22CC66"
            manager.update_widget_config("delta", updated)
            widgets = manager.config_data["widgets"]
            self.assertEqual(
                widgets["delta"]["colors"]["fastest_panel"], "#22CC66"
            )
            for widget_id in ("standings", "relative"):
                colors = widgets[widget_id]["colors"]
                self.assertEqual(
                    colors["fastest_status_background"], "#22CC66"
                )
                self.assertEqual(colors["player_background"], "#B51B69")

            saved = json.loads(
                (Path(folder) / "widgets.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                saved["widgets"]["standings"]["colors"][
                    "fastest_status_background"
                ],
                "#22CC66",
            )
            self.assertEqual(
                saved["widgets"]["standings"]["colors"][
                    "player_background"
                ],
                "#B51B69",
            )


if __name__ == "__main__":
    unittest.main()

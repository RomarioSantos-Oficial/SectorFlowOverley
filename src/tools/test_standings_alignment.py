# SectorFlow is an open-source overlay application for racing simulation.
# Copyright (C) 2022-2026 SectorFlow developers
#
# This file is part of SectorFlow.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Alinhamento do standings: nome a esquerda, todo o resto no centro."""

from __future__ import annotations

import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Carrega o modulo puro direto do arquivo: o pacote standings importa Qt
# no __init__, e este teste precisa rodar sem interface grafica.
_spec = importlib.util.spec_from_file_location(
    "standings_layout",
    ROOT / "src/widget/standings/standings_layout.py",
)
_layout = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_layout)
column_alignment = _layout.column_alignment
WIDGET = ROOT / "src/widget/standings/standings_widget.py"

ALL_COLUMNS = [
    "position", "change", "flag", "badge", "driver", "pit", "brand",
    "number", "laps", "best", "last", "interval", "delta", "gap",
    "tyre", "energy", "damage", "track_limits", "penalty",
]


class ColumnAlignmentTests(unittest.TestCase):
    def test_driver_name_is_left(self) -> None:
        self.assertEqual(column_alignment("driver"), "left")

    def test_everything_else_is_centered(self) -> None:
        for key in ALL_COLUMNS:
            if key == "driver":
                continue
            self.assertEqual(column_alignment(key), "center", key)

    def test_gap_and_time_columns_centered(self) -> None:
        # O bug reportado: GAP e os tracos "--"/"--:--.---" encostados.
        for key in ("gap", "interval", "best", "last", "laps", "energy",
                    "damage", "track_limits", "penalty", "delta"):
            self.assertEqual(column_alignment(key), "center", key)

    def test_unknown_column_defaults_to_center(self) -> None:
        self.assertEqual(column_alignment("qualquer"), "center")


class WidgetSourceAlignmentTests(unittest.TestCase):
    """Guarda contra regressao: nenhuma celula desenhada a direita."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.source = WIDGET.read_text(encoding="utf-8")

    def test_no_right_aligned_cells(self) -> None:
        # AlignRight so pode restar nas checagens genericas dos helpers
        # _text/_row_text_fitted (padding), nunca num desenho de celula.
        offenders = [
            line.strip()
            for line in self.source.splitlines()
            if "AlignRight" in line and "alignment &" not in line
        ]
        self.assertEqual(offenders, [])

    def test_driver_cell_drawn_left(self) -> None:
        self.assertIsNotNone(
            re.search(
                r'elif key == "driver":.*?AlignLeft \| Qt\.AlignmentFlag\.AlignVCenter',
                self.source,
                flags=re.DOTALL,
            )
        )

    def test_legend_header_uses_same_rule(self) -> None:
        self.assertIn('column_alignment(key) == "left"', self.source)


if __name__ == "__main__":
    unittest.main()

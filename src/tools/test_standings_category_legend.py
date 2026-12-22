# SectorFlow is an open-source overlay application for racing simulation.
# Copyright (C) 2022-2026 SectorFlow developers
#
# This file is part of SectorFlow.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Legenda na linha da categoria, sem legenda STS e sem fonte.

Pedido da Joana: na linha de cada categoria ficam nome (fundo na cor
da categoria), quantidade de carros, voltas previstas e as legendas
de BEST ate o fim, cada uma na sua coluna. De P ate VLT nao ha
legenda nessa linha. A coluna STS (penalty/info) continua existindo
e desenhada como antes, com opcoes no editor e config antiga
valendo; so a legenda dela foi removida. A opcao de mostrar a fonte
dos dados saiu do editor e da exibicao.
"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

_spec = importlib.util.spec_from_file_location(
    "standings_layout_category_legend",
    ROOT / "src/widget/standings/standings_layout.py",
)
_layout = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_layout)

BASE_COLUMNS = (
    ("position", 46.0), ("change", 60.0), ("flag", 62.5),
    ("badge", 60.0), ("driver", 180.0), ("pit", 124.0),
    ("brand", 72.0), ("number", 58.0), ("laps", 70.0),
    ("best", 140.0), ("last", 140.0), ("interval", 100.0),
    ("delta", 90.0), ("gap", 100.0), ("tyre", 76.0),
    ("energy", 105.0), ("damage", 80.0), ("track_limits", 88.0),
    ("penalty", 90.0),
)


def _source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


class CategoryLineLegendTests(unittest.TestCase):
    def test_legend_starts_at_best_and_runs_to_the_end(self) -> None:
        visible = [key for key, _width in BASE_COLUMNS]
        self.assertEqual(
            _layout.legend_column_keys(visible, BASE_COLUMNS),
            (
                "best", "last", "interval", "delta", "gap", "tyre",
                "energy", "damage", "track_limits",
            ),
        )
        labels = [
            _layout.COLUMN_LEGEND_LABELS[key]
            for key in _layout.legend_column_keys(visible, BASE_COLUMNS)
        ]
        self.assertEqual(
            labels,
            ["BEST", "LAST", "INT", "DELTA", "GAP", "TYR",
             "VE/FUEL", "DMG", "PEN"],
        )

    def test_no_legend_from_position_to_laps(self) -> None:
        visible = [key for key, _width in BASE_COLUMNS]
        keys = _layout.legend_column_keys(visible, BASE_COLUMNS)
        for key in ("position", "change", "flag", "badge", "driver",
                    "pit", "brand", "number", "laps"):
            self.assertNotIn(key, keys)

    def test_hidden_best_starts_at_next_visible_column(self) -> None:
        visible = [key for key, _w in BASE_COLUMNS if key != "best"]
        keys = _layout.legend_column_keys(visible, BASE_COLUMNS)
        self.assertEqual(keys[0], "last")
        self.assertNotIn("laps", keys)

    def test_category_info_ends_where_best_column_starts(self) -> None:
        cells = []
        x = 10.0
        for key, width in BASE_COLUMNS:
            cells.append((key, x, width))
            x += width
        keys = _layout.legend_column_keys(
            [key for key, _w in BASE_COLUMNS], BASE_COLUMNS
        )
        right = _layout.category_info_right(cells, keys, 10.0, x)
        best_x = next(cell_x for key, cell_x, _w in cells if key == "best")
        self.assertEqual(right, best_x)
        # Sem legenda, a informacao da categoria ocupa a linha toda.
        self.assertEqual(
            _layout.category_info_right(cells, (), 10.0, x), x
        )

    def test_standalone_relative_legend_keeps_its_columns(self) -> None:
        visible = ["position", "driver", "gap", "penalty"]
        self.assertEqual(
            _layout.legend_column_keys(
                visible, BASE_COLUMNS, category_line=False
            ),
            ("position", "driver", "gap"),
        )


class BadgeColumnAutoDisableTests(unittest.TestCase):
    def test_session_without_badges_disables_column(self) -> None:
        self.assertFalse(_layout.badge_column_enabled(True, []))
        self.assertFalse(
            _layout.badge_column_enabled(True, ["", " ", None, "none", "-"])
        )

    def test_session_with_badges_enables_column(self) -> None:
        self.assertTrue(
            _layout.badge_column_enabled(True, ["", "Staff"])
        )
        self.assertTrue(
            _layout.badge_column_enabled(True, ["Content Creator"])
        )

    def test_editor_off_wins_even_with_badges(self) -> None:
        self.assertFalse(
            _layout.badge_column_enabled(False, ["Staff", "Creator"])
        )

    def test_both_widgets_share_the_rule(self) -> None:
        widget = _source("src/widget/standings/standings_widget.py")
        self.assertIn("badge_column_enabled(", widget)
        self.assertIn("row.badge", widget)
        # Relative herda _enabled_columns do Standings.
        relative = _source("src/widget/relative/relative_widget.py")
        self.assertIn("enabled = super()._enabled_columns()", relative)
        self.assertNotIn('"badge":', relative)


class StsColumnRestoredWithoutLegendTests(unittest.TestCase):
    def test_sts_column_present_but_never_in_legend(self) -> None:
        widget = _source("src/widget/standings/standings_widget.py")
        relative = _source("src/widget/relative/relative_widget.py")
        # Coluna presente nos dois widgets, como antes.
        self.assertIn('("penalty", 90.0)', widget)
        self.assertIn('("penalty", 90.0)', relative)
        # Sem legenda STS/INFO em nenhum desenho de legenda.
        self.assertNotIn('"STS"', widget)
        self.assertNotIn('"penalty": "INFO"', widget)
        self.assertNotIn("penalty", _layout.COLUMN_LEGEND_LABELS)
        visible = [key for key, _w in BASE_COLUMNS]
        self.assertNotIn(
            "penalty", _layout.legend_column_keys(visible, BASE_COLUMNS)
        )
        self.assertNotIn(
            "penalty",
            _layout.legend_column_keys(
                visible, BASE_COLUMNS, category_line=False
            ),
        )
        # Config antiga volta a valer: padrao ligado/fora do bloco e
        # desligar no editor respeitado pela leitura das opcoes.
        self.assertIn(
            '"penalty": self._bool("show_penalty_column", True)', widget
        )
        self.assertIn('self._bool("detach_penalty_column")', widget)
        for editor in (
            "src/widget/standings/standings_editor.py",
            "src/widget/relative/relative_editor.py",
        ):
            source = _source(editor)
            self.assertIn("show_penalty_column", source, editor)
            self.assertIn("detach_penalty_column", source, editor)
            self.assertIn('("penalty", "Informação", 90.0)', source, editor)
        for defaults in (
            "src/config/standings_defaults.json",
            "src/config/relative_defaults.json",
        ):
            source = _source(defaults)
            self.assertIn('"show_penalty_column": true', source, defaults)
            self.assertIn('"detach_penalty_column": true', source, defaults)

    def test_data_source_option_removed_everywhere(self) -> None:
        for relative in (
            "src/widget/standings/standings_widget.py",
            "src/widget/standings/standings_editor.py",
            "src/widget/relative/relative_editor.py",
            "src/config/standings_defaults.json",
            "src/config/relative_defaults.json",
            "src/config/widgets.json",
        ):
            self.assertNotIn(
                "show_header_source", _source(relative), relative
            )
            self.assertNotIn(
                "Fonte dos dados:", _source(relative), relative
            )

    def test_legend_drawn_in_every_category_header(self) -> None:
        widget = _source("src/widget/standings/standings_widget.py")
        header = widget[
            widget.index("def _draw_category_header"):
            widget.index("def _humanize_total_calc")
        ]
        self.assertIn("legend_column_keys(", header)
        self.assertIn("category_info_right(", header)
        self.assertIn("_draw_legend_labels(", header)
        # Nome com fundo na cor da categoria continua na mesma linha.
        self.assertIn("category_cell_text_color(", header)
        # Cor ocupando 100% do fundo da celula da categoria.
        self.assertIn("category_cell_fill_bounds(", header)
        # Sem linha de legenda separada no Standings; Relative mantem
        # a legenda avulsa (nao tem linha de categoria).
        self.assertIn("LEGEND_IN_CATEGORY_HEADER = True", widget)
        relative = _source("src/widget/relative/relative_widget.py")
        self.assertIn("LEGEND_IN_CATEGORY_HEADER = False", relative)


if __name__ == "__main__":
    unittest.main()

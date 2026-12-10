"""Destaque TC/ABS no histórico de pedais (testes puros, sem Qt).

Pedido da Joana: linha amarela do TC mais grossa que as outras, com
opção de ativar/desativar no editor; ABS com o mesmo tratamento na
linha do freio. A fonte expõe os dois (``mTCActive``/``mABSActive``
na telemetria do LMU), então nada é derivado de slip/pedal.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


graph = _load(
    "telemetry_graph_logic", "src/widget/driver_panel/graph_logic.py"
)


class HighlightWidthTests(unittest.TestCase):
    def test_highlight_is_thicker_than_line(self) -> None:
        for width in (0.5, 1.0, 3.6, 6.0, 12.0):
            self.assertGreater(graph.highlight_line_width(width), width)
            self.assertGreaterEqual(
                graph.highlight_line_width(width), width + 2.0
            )

    def test_highlight_width_defensive(self) -> None:
        self.assertGreater(graph.highlight_line_width(0), 0)
        self.assertGreater(graph.highlight_line_width(float("nan")), 0)


class HighlightToggleTests(unittest.TestCase):
    def test_defaults_on_and_text_false_off(self) -> None:
        self.assertTrue(graph.tc_highlight_enabled({}))
        self.assertTrue(graph.abs_highlight_enabled({}))
        self.assertFalse(
            graph.tc_highlight_enabled({"graph_tc_highlight": "false"})
        )
        self.assertFalse(
            graph.abs_highlight_enabled({"graph_abs_highlight": False})
        )
        self.assertTrue(
            graph.abs_highlight_enabled({"graph_abs_highlight": True})
        )

    def test_editor_exposes_both_toggles(self) -> None:
        editor = (
            ROOT / "src/widget/driver_panel/driver_panel_editor.py"
        ).read_text(encoding="utf-8")
        self.assertIn("graph_tc_highlight", editor)
        self.assertIn("graph_abs_highlight", editor)
        self.assertIn("tc_highlight", editor)
        self.assertIn("abs_highlight", editor)

    def test_factory_catalog_has_toggles_and_colors(self) -> None:
        widgets = json.loads(
            (ROOT / "src/config/widgets.json").read_text(encoding="utf-8")
        )
        panel = widgets["defaults"]["driver_panel"]
        self.assertTrue(panel["graph_tc_highlight"])
        self.assertTrue(panel["graph_abs_highlight"])
        self.assertEqual(panel["colors"]["tc_highlight"], "#FFD21F")
        self.assertIn("abs_highlight", panel["colors"])


class SegmentTests(unittest.TestCase):
    def test_segments_only_where_pedal_pressed(self) -> None:
        values = [0.0, 0.5, 0.8, 0.0, 0.9]
        active = [True, True, False, True, True]
        self.assertEqual(
            graph.active_segment_indexes(values, active),
            [(0, 1), (1, 2), (3, 4)],
        )
        # Alias histórico do TC continua funcionando.
        self.assertEqual(
            graph.tc_segment_indexes(values, active),
            graph.active_segment_indexes(values, active),
        )

    def test_abs_source_is_wired(self) -> None:
        for relative, needle in (
            ("src/telemetry/models.py", "abs_active"),
            ("src/telemetry/lmu_adapter.py", "mABSActive"),
            ("src/telemetry/lmu_workers.py", "mABSActive"),
            (
                "src/widget/driver_panel/driver_panel_widget.py",
                "abs_history",
            ),
            (
                "src/widget/driver_panel/driver_panel_renderer.py",
                "abs_highlight",
            ),
        ):
            text = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn(needle, text, relative)


if __name__ == "__main__":
    unittest.main()


class StableThicknessTests(unittest.TestCase):
    def test_width_quantized_against_scale_jitter(self) -> None:
        # Tremida pequena de escala entre quadros nao muda a espessura.
        widths = {graph.stable_line_width(w) for w in (3.55, 3.6, 3.65, 3.7)}
        self.assertEqual(len(widths), 1)
        highlights = {
            graph.highlight_line_width(w) for w in (3.55, 3.6, 3.65, 3.7)
        }
        self.assertEqual(len(highlights), 1)

    def test_highlight_width_multiple_of_half_pixel(self) -> None:
        for width in (0.5, 1.0, 2.3, 3.6, 6.0, 12.0):
            value = graph.highlight_line_width(width)
            self.assertEqual(value * 2, round(value * 2))
            self.assertGreaterEqual(value, width + 2.0)


class DebounceTests(unittest.TestCase):
    def test_oscillating_signal_becomes_continuous(self) -> None:
        debouncer = graph.HighlightDebouncer(hold_samples=4)
        raw = [True, False, True, False, False, True, False, False]
        stored = [debouncer.feed(value) for value in raw]
        self.assertEqual(stored, [True] * len(raw))

    def test_turns_off_after_hold_expires(self) -> None:
        debouncer = graph.HighlightDebouncer(hold_samples=2)
        stored = [debouncer.feed(v) for v in (True, False, False, False)]
        self.assertEqual(stored, [True, True, True, False])


class DeterministicHistoryTests(unittest.TestCase):
    def test_same_history_same_segments_twice(self) -> None:
        values = [0.9] * 12
        active = [False, True, True, False, True, True, True,
                  False, False, True, True, False]
        first = graph.active_segment_indexes(values, active)
        second = graph.active_segment_indexes(list(values), list(active))
        self.assertEqual(first, second)
        self.assertEqual(
            graph.highlight_line_width(3.6),
            graph.highlight_line_width(3.6),
        )

    def test_appending_samples_never_changes_old_segments(self) -> None:
        # Historico ja desenhado nao muda quando amostra nova chega:
        # segmentos do prefixo sao identicos apos append (so o
        # segmento que cruza a fronteira pode surgir).
        values = [0.9] * 8
        active = [False, True, True, False, False, True, True, False]
        before = graph.active_segment_indexes(values, active)
        after = graph.active_segment_indexes(
            values + [0.9, 0.9], active + [True, True]
        )
        self.assertEqual(
            [segment for segment in after if segment[1] < len(values)],
            [segment for segment in before if segment[1] < len(values)],
        )

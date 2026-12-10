from __future__ import annotations

import unittest

from src.widget.driver_panel.graph_logic import (
    graph_plot_rect,
    graph_point,
    tc_highlight_enabled,
    tc_segment_indexes,
)


class GraphMarginTests(unittest.TestCase):
    def test_full_and_zero_pedal_lines_stay_inside_graph(self) -> None:
        # Grafico de 400x120 com linha de 5 px: a curva em 100% e a
        # em 0% precisam caber inteiras (centro + meia espessura +
        # realce) dentro da area, sem colar/cortar na borda.
        left, top, width, height = 10.0, 20.0, 400.0, 120.0
        line_width = 5.0
        plot = graph_plot_rect(left, top, width, height, line_width)
        _, y_full = graph_point(plot, 0.5, 1.0)
        _, y_zero = graph_point(plot, 0.5, 0.0)
        half_glow = line_width * 2.4 / 2.0
        self.assertGreaterEqual(y_full - half_glow, top)
        self.assertLessEqual(y_zero + half_glow, top + height)
        # E continuam sendo os extremos da escala, nao valores achatados.
        self.assertAlmostEqual(y_full, plot[1])
        self.assertAlmostEqual(y_zero, plot[1] + plot[3])
        self.assertGreater(plot[3], height * 0.7)

    def test_horizontal_ends_stay_inside_graph(self) -> None:
        plot = graph_plot_rect(0.0, 0.0, 300.0, 100.0, 6.0)
        x_start, _ = graph_point(plot, 0.0, 0.5)
        x_end, _ = graph_point(plot, 1.0, 0.5)
        self.assertGreaterEqual(x_start - 3.0, 0.0)
        self.assertLessEqual(x_end + 3.0, 300.0)

    def test_tiny_graph_does_not_invert(self) -> None:
        plot = graph_plot_rect(0.0, 0.0, 20.0, 12.0, 8.0)
        self.assertGreaterEqual(plot[2], 0.0)
        self.assertGreaterEqual(plot[3], 0.0)


class TcSegmentTests(unittest.TestCase):
    def test_pressed_pedal_segment_is_yellow_only_while_tc_active(self) -> None:
        throttle = [0.0, 0.5, 1.0, 1.0, 1.0, 0.8, 0.0]
        tc = [False, False, True, True, False, False, False]
        segments = tc_segment_indexes(throttle, tc)
        # Trechos que encostam nas amostras com TC e pedal pressionado.
        self.assertEqual(segments, [(1, 2), (2, 3), (3, 4)])

    def test_released_pedal_gets_no_highlight(self) -> None:
        # TC atuando com o pedal solto nao pinta a linha daquele pedal;
        # o pedal pressionado no momento e que ganha o amarelo.
        brake = [0.0, 0.0, 0.0, 0.0]
        throttle = [0.9, 0.9, 0.9, 0.9]
        tc = [False, True, True, False]
        self.assertEqual(tc_segment_indexes(brake, tc), [])
        self.assertEqual(
            tc_segment_indexes(throttle, tc), [(0, 1), (1, 2), (2, 3)]
        )

    def test_tuple_samples_from_lap_comparison(self) -> None:
        values = [(0.0, 0.0), (0.1, 0.8), (0.2, 1.0), (0.3, 1.0)]
        tc = [False, True, False, False]
        self.assertEqual(tc_segment_indexes(values, tc), [(0, 1), (1, 2)])

    def test_mismatched_history_is_not_painted(self) -> None:
        self.assertEqual(tc_segment_indexes([0.5, 0.6], [True]), [])
        self.assertEqual(tc_segment_indexes([0.5], [True]), [])

    def test_highlight_option_defaults_on(self) -> None:
        self.assertTrue(tc_highlight_enabled({}))
        self.assertTrue(tc_highlight_enabled({"graph_tc_highlight": True}))
        self.assertFalse(tc_highlight_enabled({"graph_tc_highlight": False}))


if __name__ == "__main__":
    unittest.main()

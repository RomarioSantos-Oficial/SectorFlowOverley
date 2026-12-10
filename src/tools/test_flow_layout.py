from __future__ import annotations

import unittest

from src.ui.layout_logic import columns_for_width


class ColumnsTests(unittest.TestCase):
    def test_wide_window_two_columns(self) -> None:
        self.assertEqual(columns_for_width(1200), 2)
        self.assertEqual(columns_for_width(704), 2)

    def test_narrow_window_one_column(self) -> None:
        self.assertEqual(columns_for_width(700), 1)
        self.assertEqual(columns_for_width(480), 1)


if __name__ == "__main__":
    unittest.main()

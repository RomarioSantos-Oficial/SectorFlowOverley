import unittest

from src.ui.layout_logic import columns_for_width


class ColumnsTests(unittest.TestCase):
    def test_wide_window_four_columns(self) -> None:
        # Janela larga: 4 cartões por fileira (Corrida 7 = 4 + 3).
        self.assertEqual(columns_for_width(1600), 4)
        self.assertEqual(columns_for_width(1200), 4)
        self.assertEqual(columns_for_width(958), 4)

    def test_columns_reduce_without_cutting(self) -> None:
        self.assertEqual(columns_for_width(957), 3)
        self.assertEqual(columns_for_width(716), 3)
        self.assertEqual(columns_for_width(715), 2)
        self.assertEqual(columns_for_width(474), 2)
        self.assertEqual(columns_for_width(473), 1)
        self.assertEqual(columns_for_width(320), 1)


if __name__ == "__main__":
    unittest.main()

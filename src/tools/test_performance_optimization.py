"""Testes das otimizacoes de CPU/RAM (logica pura, sem Qt/LMU)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.ui.performance import BoundedCache
from src.widget.base.classes import canonical_class
from src.widget.driver_panel.graph_logic import MAX_HISTORY_SAMPLES, history_plan


class BoundedCacheTests(unittest.TestCase):
    def test_evicts_least_recently_used(self) -> None:
        cache = BoundedCache(3)
        for key in "abcd":
            cache[key] = key.upper()
        self.assertEqual(len(cache), 3)
        self.assertNotIn("a", cache)
        self.assertEqual(cache["d"], "D")

    def test_get_refreshes_recency(self) -> None:
        cache = BoundedCache(2)
        cache["a"] = 1
        cache["b"] = 2
        self.assertEqual(cache.get("a"), 1)
        cache["c"] = 3
        self.assertIn("a", cache)
        self.assertNotIn("b", cache)

    def test_clear_and_missing(self) -> None:
        cache = BoundedCache(2)
        cache["a"] = 1
        cache.clear()
        self.assertEqual(len(cache), 0)
        self.assertIsNone(cache.get("a"))


class HistoryPlanTests(unittest.TestCase):
    def test_short_interval_keeps_rate(self) -> None:
        size, interval = history_plan(10, 60)
        self.assertEqual(size, 600)
        self.assertAlmostEqual(interval, 1 / 60)

    def test_session_interval_is_capped_but_covered(self) -> None:
        size, interval = history_plan(3600, 120)
        self.assertEqual(size, MAX_HISTORY_SAMPLES)
        # Cobertura temporal inteira: tamanho x intervalo >= sessao.
        self.assertGreaterEqual(size * interval, 3600)

    def test_long_interval_capped(self) -> None:
        size, interval = history_plan(600, 120)
        self.assertLessEqual(size, MAX_HISTORY_SAMPLES)
        self.assertGreaterEqual(size * interval, 600)


class CanonicalClassCacheTests(unittest.TestCase):
    def test_categories_unchanged(self) -> None:
        self.assertEqual(canonical_class("IC Hendrick Motorsport Camaro")[0], "IC")
        self.assertEqual(canonical_class("LMP2_ELMS Oreca 07")[0], "P2E")
        self.assertEqual(canonical_class("LMP2 Oreca 07")[0], "LMP2")
        self.assertEqual(canonical_class("Hypercar Toyota")[0], "HYPERCAR")

    def test_custom_color_applied_over_cache(self) -> None:
        config = {"class_colors": {"P2E": "#ABCDEF"}}
        self.assertEqual(
            canonical_class("LMP2_ELMS Oreca", config)[2], "#ABCDEF"
        )
        # Sem config, volta a cor padrao (cache nao guarda cor custom).
        self.assertEqual(canonical_class("LMP2_ELMS Oreca")[2], "#1B9AAA")

    def test_legacy_custom_color(self) -> None:
        config = {"class_colors": {"LMP2": "#111111"}}
        self.assertEqual(
            canonical_class("LMP2_ELMS Oreca", config)[2], "#111111"
        )


if __name__ == "__main__":
    unittest.main()

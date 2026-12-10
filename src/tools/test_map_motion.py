"""Testes puros do movimento/redesenho do mapa (sem Qt)."""
from __future__ import annotations

import unittest

from src.widget.map.map_motion import (
    RepaintGate,
    config_fingerprint,
    interpolate_position,
    is_teleport,
    kept_point_indices,
    leader_marker_kind,
    PitExitTracker,
    marker_colors,
    pit_exit_blue_number,
    nearest_index_by_distance,
    normalize_map_fps,
    normalized_leader_text,
    static_layer_key,
)


class InterpolationTests(unittest.TestCase):
    def test_smooth_midpoint(self) -> None:
        pos = interpolate_position((0.0, 0.0, 100.0), (10.0, 20.0, 120.0), 0.5)
        self.assertEqual(pos, (5.0, 10.0, 110.0))

    def test_progress_clamped_no_extrapolation(self) -> None:
        start, target = (0.0, 0.0, 100.0), (10.0, 0.0, 120.0)
        self.assertEqual(interpolate_position(start, target, -1.0), start)
        self.assertEqual(interpolate_position(start, target, 2.5), target)

    def test_lap_wrap_crosses_start_line(self) -> None:
        pos = interpolate_position(
            (0.0, 0.0, 990.0), (10.0, 20.0, 10.0), 0.5, 1000.0
        )
        self.assertAlmostEqual(pos[2], 0.0)

    def test_teleport_to_pit_detected(self) -> None:
        # 800 m em 50 ms nao e movimento: e pit/garagem/reset.
        self.assertTrue(
            is_teleport((0.0, 0.0, 5000.0), (800.0, 0.0, 5800.0), 0.05, 13626.0)
        )

    def test_fast_car_is_not_teleport(self) -> None:
        # 90 m/s a 20 Hz = 4,5 m por amostra.
        self.assertFalse(
            is_teleport((0.0, 0.0, 100.0), (4.5, 0.0, 104.5), 0.05, 13626.0)
        )

    def test_lap_wrap_is_not_teleport(self) -> None:
        self.assertFalse(
            is_teleport(
                (0.0, 0.0, 13620.0), (5.0, 0.0, 4.0), 0.05, 13626.0
            )
        )

    def test_distance_only_jump_detected(self) -> None:
        self.assertTrue(
            is_teleport((0.0, 0.0, 100.0), (1.0, 0.0, 900.0), 0.05, 13626.0)
        )


class RepaintGateTests(unittest.TestCase):
    def test_normalize_map_fps(self) -> None:
        self.assertEqual(normalize_map_fps(30), 30)
        self.assertEqual(normalize_map_fps("60"), 60)
        self.assertEqual(normalize_map_fps(999), 30)
        self.assertEqual(normalize_map_fps(None), 30)

    def test_same_signature_skips(self) -> None:
        gate = RepaintGate(30)
        self.assertEqual(gate.request(0.0, ("a", 1)), "paint")
        self.assertEqual(gate.request(1.0, ("a", 1)), "skip")

    def test_fps_limit_defers_not_drops(self) -> None:
        gate = RepaintGate(30)
        self.assertEqual(gate.request(0.0, "a"), "paint")
        self.assertEqual(gate.request(0.010, "b"), "defer")
        self.assertGreater(gate.defer_delay_s(0.010), 0.0)
        self.assertEqual(gate.request(0.040, "b"), "paint")

    def test_force_always_paints(self) -> None:
        gate = RepaintGate(15)
        gate.request(0.0, "a")
        self.assertEqual(gate.request(0.001, "a", force=True), "paint")

    def test_invalidate_forgets_signature(self) -> None:
        gate = RepaintGate(30)
        gate.request(0.0, "a")
        gate.invalidate()
        self.assertEqual(gate.request(0.001, "a"), "paint")


def _key(**overrides):
    base = dict(
        width=480,
        height=480,
        device_pixel_ratio=1.0,
        responsive_scale=1.0,
        edit_mode=False,
        config_fingerprint_value="abc",
        track_key="le_mans_13626",
        track_name="Le Mans",
        complete=True,
        loaded_from_cache=True,
        coverage_percent=100,
        points_id=123,
        points_count=757,
        sector_points_count=2,
    )
    base.update(overrides)
    return static_layer_key(**base)


class StaticLayerKeyTests(unittest.TestCase):
    def test_same_inputs_same_key(self) -> None:
        self.assertEqual(_key(), _key())

    def test_resize_invalidates(self) -> None:
        self.assertNotEqual(_key(), _key(width=640))
        self.assertNotEqual(_key(), _key(device_pixel_ratio=1.5))

    def test_theme_config_invalidates(self) -> None:
        self.assertNotEqual(_key(), _key(config_fingerprint_value="xyz"))

    def test_new_track_or_completion_invalidates(self) -> None:
        self.assertNotEqual(_key(), _key(track_key="spa_7004"))
        self.assertNotEqual(_key(), _key(complete=False, points_count=0))
        self.assertNotEqual(_key(), _key(coverage_percent=42))

    def test_config_fingerprint_ignores_window_geometry(self) -> None:
        a = {"theme": "alto_contraste", "position": {"x": 0.1}}
        b = {"theme": "alto_contraste", "position": {"x": 0.9}}
        self.assertEqual(config_fingerprint(a), config_fingerprint(b))
        c = {"theme": "outro", "position": {"x": 0.1}}
        self.assertNotEqual(config_fingerprint(a), config_fingerprint(c))


class GeometryHelperTests(unittest.TestCase):
    def test_kept_indices_decimates_and_keeps_ends(self) -> None:
        self.assertEqual(kept_point_indices(10, 4), [0, 4, 8, 9])
        self.assertEqual(kept_point_indices(0, 4), [])
        self.assertEqual(kept_point_indices(3, 1), [0, 1, 2])

    def test_nearest_index_by_distance(self) -> None:
        distances = [0.0, 100.0, 200.0, 300.0]
        self.assertEqual(nearest_index_by_distance(distances, 140.0), 1)
        self.assertEqual(nearest_index_by_distance(distances, 160.0), 2)
        self.assertEqual(nearest_index_by_distance(distances, -5.0), 0)
        self.assertEqual(nearest_index_by_distance(distances, 999.0), 3)
        self.assertEqual(nearest_index_by_distance([], 10.0), 0)


class LeaderMarkerTests(unittest.TestCase):
    def test_legacy_emoji_defaults_become_vector(self) -> None:
        self.assertEqual(leader_marker_kind("👑", ""), "vector")
        self.assertEqual(leader_marker_kind("🏆", ""), "vector")
        self.assertEqual(leader_marker_kind("", ""), "vector")
        self.assertEqual(normalized_leader_text("👑"), "")

    def test_custom_symbol_and_image_respected(self) -> None:
        self.assertEqual(leader_marker_kind("🥇", ""), "text")
        self.assertEqual(leader_marker_kind("🥇", "/tmp/x.png"), "image")
        self.assertEqual(normalized_leader_text("🥇"), "🥇")


class MarkerColorTests(unittest.TestCase):
    """Contorno/preenchimento = cor da categoria, sem excecoes."""

    def test_same_class_same_fill_and_outline(self) -> None:
        # Mesmo com estados diferentes, a bolinha nao muda de cor.
        plain = marker_colors("LMGT3", {})
        lapped = marker_colors("LMGT3", {}, lap_difference=-2)
        ahead = marker_colors("LMGT3", {}, lap_difference=1)
        in_pit = marker_colors("LMGT3", {}, in_pit=True)
        yellow = marker_colors("LMGT3", {}, under_yellow=True)
        blue = marker_colors("LMGT3", {}, flag=6)
        for marker in (plain, lapped, ahead, in_pit, yellow, blue):
            self.assertEqual(marker.fill, "#058B12")
            self.assertEqual(marker.outline, marker.fill)

    def test_classes_use_standings_colors(self) -> None:
        expected = {
            "HYPERCAR": "#D81736",
            "LMP2": "#1265A8",
            "LMP2_ELMS": "#1B9AAA",
            "LMGT3": "#058B12",
            "Innovative": "#5A5B5D",
        }
        seen = set()
        for class_name, color in expected.items():
            marker = marker_colors(class_name, {})
            self.assertEqual((marker.fill, marker.outline), (color, color))
            seen.add(marker.fill)
        self.assertEqual(len(seen), len(expected))

    def test_player_ring_does_not_recolor_others(self) -> None:
        player = marker_colors("LMP2", {}, is_player=True)
        rival = marker_colors("LMP2", {})
        self.assertEqual(player.fill, rival.fill)
        self.assertEqual(player.outline, rival.outline)
        self.assertIsNotNone(player.player_ring)
        self.assertIsNone(rival.player_ring)

    def test_lap_indicator_is_opt_in_and_separate(self) -> None:
        off = marker_colors("HYPERCAR", {}, lap_difference=1)
        self.assertIsNone(off.lap_indicator)
        on = marker_colors(
            "HYPERCAR",
            {"show_lap_difference_outline": True},
            lap_difference=1,
        )
        self.assertIsNotNone(on.lap_indicator)
        self.assertEqual(on.outline, on.fill)

    def test_no_small_dots_by_default_or_old_config(self) -> None:
        # Mapa limpo: sem pontinhos com o padrao nem com config antiga
        # salva (sem as chaves novas), em nenhum estado.
        for config in ({}, {"show_lap_difference_outline": False}):
            for state in (
                {"under_yellow": True},
                {"flag": 6},
                {"in_pit": True},
                {"lap_difference": 1},
                {"lap_difference": -1, "under_yellow": True},
            ):
                marker = marker_colors("IC", config, **state)
                self.assertIsNone(marker.flag_indicator)
                self.assertIsNone(marker.pit_indicator)
                self.assertIsNone(marker.lap_indicator)

    def test_flag_and_pit_indicators_are_opt_in(self) -> None:
        on = {"show_flag_indicator": True, "show_pit_indicator": True}
        yellow = marker_colors("HYPERCAR", on, under_yellow=True)
        self.assertEqual(yellow.flag_indicator, "#FFD21F")
        blue = marker_colors("HYPERCAR", on, flag=6)
        self.assertEqual(blue.flag_indicator, "#1E88E5")
        pit = marker_colors("HYPERCAR", on, in_pit=True, under_yellow=True)
        self.assertIsNotNone(pit.pit_indicator)
        self.assertIsNone(pit.flag_indicator)
        for marker in (yellow, blue, pit):
            self.assertEqual(marker.outline, marker.fill)

    def test_indicator_defaults_are_off_in_factory_configs(self) -> None:
        import json
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]
        defaults = json.loads(
            (root / "src/config/map_defaults.json").read_text(
                encoding="utf-8"
            )
        )
        for key in (
            "show_lap_difference_outline",
            "show_flag_indicator",
            "show_pit_indicator",
        ):
            self.assertIs(defaults[key], False, key)

    def test_no_class_colors_mode_is_uniform(self) -> None:
        config = {"enable_multi_class_styling": False}
        hyper = marker_colors("HYPERCAR", config, lap_difference=2)
        gt = marker_colors("LMGT3", config, in_pit=True)
        self.assertEqual(hyper.fill, gt.fill)
        self.assertEqual(hyper.outline, gt.outline)

    def test_custom_class_color_respected(self) -> None:
        config = {"class_colors": {"LMGT3": "#123456"}}
        marker = marker_colors("LMGT3", config)
        self.assertEqual((marker.fill, marker.outline), ("#123456", "#123456"))



class PitExitBlueNumberTests(unittest.TestCase):
    def test_blue_for_configured_laps_then_normal(self) -> None:
        tracker = PitExitTracker()
        tracker.update("car", True, 10)
        tracker.update("car", False, 10)
        self.assertTrue(pit_exit_blue_number({}, tracker, "car", 10))
        self.assertTrue(pit_exit_blue_number({}, tracker, "car", 11))
        self.assertFalse(pit_exit_blue_number({}, tracker, "car", 12))

    def test_adjustable_laps_and_disabled_option(self) -> None:
        tracker = PitExitTracker()
        tracker.update("car", True, 3)
        tracker.update("car", False, 3)
        config = {"pit_exit_blue_laps": 4}
        self.assertTrue(pit_exit_blue_number(config, tracker, "car", 6))
        self.assertFalse(pit_exit_blue_number(config, tracker, "car", 7))
        off = {"show_pit_exit_blue_number": False}
        self.assertFalse(pit_exit_blue_number(off, tracker, "car", 3))

    def test_unseen_exit_and_reentry(self) -> None:
        tracker = PitExitTracker()
        tracker.update("car", False, 5)
        self.assertFalse(pit_exit_blue_number({}, tracker, "car", 5))
        tracker.update("car", True, 6)
        self.assertFalse(pit_exit_blue_number({}, tracker, "car", 6))
        tracker.update("car", False, 6)
        self.assertTrue(pit_exit_blue_number({}, tracker, "car", 6))

    def test_blue_number_keeps_category_ball_yellow_causer_ball(self) -> None:
        blue = marker_colors("IC", {}, pit_exit_blue=True)
        self.assertEqual((blue.fill, blue.outline), ("#5A5B5D", "#5A5B5D"))
        self.assertEqual(blue.number_color, "#1E88E5")
        causer = marker_colors("IC", {}, yellow_causer=True)
        self.assertEqual(
            (causer.fill, causer.outline), ("#FFD21F", "#FFD21F")
        )
        both = marker_colors(
            "IC", {}, yellow_causer=True, pit_exit_blue=True
        )
        self.assertEqual(both.fill, "#FFD21F")
        self.assertEqual(both.number_color, "#1E88E5")
        normal = marker_colors("IC", {})
        self.assertIsNone(normal.number_color)


if __name__ == "__main__":
    unittest.main()

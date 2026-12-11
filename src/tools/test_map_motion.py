"""Testes puros do movimento/redesenho do mapa (sem Qt)."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from src.widget.map.map_motion import (
    GARAGE_DNF_GRAY,
    RepaintGate,
    config_fingerprint,
    garage_dnf_state,
    hide_garage_dnf_cars,
    interpolate_position,
    is_teleport,
    kept_point_indices,
    leader_badge_rect_top,
    leader_marker_kind,
    PitExitTracker,
    marker_colors,
    pit_exit_blue_number,
    nearest_index_by_distance,
    effective_map_fps,
    normalize_map_fps,
    predict_position,
    normalized_leader_text,
    star_polygon_points,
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
        self.assertEqual(normalize_map_fps(999), 60)
        self.assertEqual(normalize_map_fps(None), 60)

    def test_effective_map_fps_migrates_old_factory_default(self) -> None:
        # Config antiga com o padrao de fabrica 30 migra para 60;
        # 30 escolhido no editor (map_fps_user_set) e respeitado.
        self.assertEqual(effective_map_fps({"map_fps": 30}), 60)
        self.assertEqual(
            effective_map_fps({"map_fps": 30, "map_fps_user_set": True}), 30
        )
        self.assertEqual(effective_map_fps({"map_fps": 20}), 20)
        self.assertEqual(effective_map_fps({}), 60)

    def test_predict_position_continues_smoothly_past_sample(self) -> None:
        start, target = (0.0, 0.0, 100.0), (10.0, 0.0, 110.0)
        # Dentro do trecho, igual a interpolacao.
        self.assertEqual(predict_position(start, target, 0.5), (5.0, 0.0, 105.0))
        self.assertEqual(predict_position(start, target, 1.0), target)
        # Alem da amostra continua avancando, amortecido: nunca passa
        # de meia amostra extra, sem parar de repente.
        past = predict_position(start, target, 1.5)
        self.assertGreater(past[0], 10.0)
        self.assertLess(past[0], 15.0)
        far = predict_position(start, target, 10.0)
        self.assertLessEqual(far[0], 15.0)
        # Velocidade continua na juncao: passos iguais ao redor de 1.
        before = predict_position(start, target, 0.99)[0]
        at = predict_position(start, target, 1.0)[0]
        after = predict_position(start, target, 1.01)[0]
        self.assertAlmostEqual(at - before, after - at, places=2)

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
        player = marker_colors("LMGT3", {}, is_player=True)
        for marker in (plain, player):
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

    def test_no_small_dots_even_with_old_saved_config_on(self) -> None:
        # Pontinhos removidos de vez (relato da Joana): mesmo com a
        # configuracao salva antiga com os indicadores LIGADOS, o
        # marcador nao tem campo de pontinho e a bolinha fica limpa
        # na cor da categoria.
        old_saved = {
            "show_lap_difference_outline": True,
            "show_flag_indicator": True,
            "show_pit_indicator": True,
            "colors": {
                "vehicle_outline_laps_ahead": "#8B4DFF",
                "vehicle_outline_laps_behind": "#757575",
                "vehicle_in_pit": "#E8E8E8",
            },
        }
        for class_name, color in (
            ("HYPERCAR", "#D81736"), ("IC", "#5A5B5D"),
            ("LMGT3", "#058B12"),
        ):
            marker = marker_colors(class_name, old_saved)
            self.assertEqual((marker.fill, marker.outline), (color, color))
            self.assertFalse(hasattr(marker, "lap_indicator"))
            self.assertFalse(hasattr(marker, "flag_indicator"))
            self.assertFalse(hasattr(marker, "pit_indicator"))
        # Nem o desenho nem o editor conhecem mais os pontinhos.
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]
        for relative in (
            "src/widget/map/map_widget.py",
            "src/widget/map/map_editor.py",
            "src/widget/map/map_motion.py",
            "src/config/map_defaults.json",
        ):
            source = (root / relative).read_text(encoding="utf-8")
            for key in (
                "show_lap_difference_outline",
                "show_flag_indicator",
                "show_pit_indicator",
                "lap_indicator",
                "flag_indicator",
                "pit_indicator",
            ):
                if relative.endswith("map_motion.py") and key in (
                    "show_lap_difference_outline",
                ):
                    continue  # citado no comentario de migracao
                self.assertNotIn(key, source, f"{key} em {relative}")

    def test_no_class_colors_mode_is_uniform(self) -> None:
        config = {"enable_multi_class_styling": False}
        hyper = marker_colors("HYPERCAR", config)
        gt = marker_colors("LMGT3", config)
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


class GarageDnfTests(unittest.TestCase):
    """Garagem/DNF cinza neutro, ignorável, número com contorno."""

    def test_state_identification_matches_standings(self) -> None:
        self.assertEqual(
            garage_dnf_state(SimpleNamespace(in_garage=True)), "garage"
        )
        self.assertEqual(
            garage_dnf_state(SimpleNamespace(finish_status=2)), "dnf"
        )
        self.assertEqual(
            garage_dnf_state(
                SimpleNamespace(finish_status_name="DNF")
            ),
            "dnf",
        )
        self.assertEqual(
            garage_dnf_state(SimpleNamespace(finish_status=3)), "dnf"
        )
        # Box (pit stop) continua em corrida; chegada normal tambem.
        self.assertEqual(
            garage_dnf_state(
                SimpleNamespace(in_pits=True, in_garage=False)
            ),
            "",
        )
        self.assertEqual(
            garage_dnf_state(SimpleNamespace(finish_status=1)), ""
        )
        self.assertEqual(garage_dnf_state(SimpleNamespace()), "")

    def test_gray_independent_of_category_and_yellow(self) -> None:
        for class_name in ("HYPERCAR", "LMGT3", "IC"):
            for state in ("garage", "dnf"):
                marker = marker_colors(
                    class_name,
                    {},
                    yellow_causer=True,
                    pit_exit_blue=True,
                    inactive_state=state,
                )
                self.assertEqual(marker.fill, GARAGE_DNF_GRAY)
                self.assertTrue(marker.inactive)
                self.assertIsNone(marker.number_color)
        # Cinza neutro distinguivel do cinza da categoria IC.
        self.assertNotEqual(GARAGE_DNF_GRAY, "#5A5B5D")
        # Em corrida a cor da categoria nao muda.
        racing = marker_colors("IC", {})
        self.assertEqual(racing.fill, "#5A5B5D")
        self.assertFalse(racing.inactive)

    def test_gray_color_editable_in_editor_config(self) -> None:
        config = {"colors": {"vehicle_garage_dnf": "#334455"}}
        marker = marker_colors(
            "HYPERCAR", config, inactive_state="garage"
        )
        self.assertEqual(marker.fill, "#334455")

    def test_hide_option_default_off(self) -> None:
        self.assertFalse(hide_garage_dnf_cars({}))
        self.assertFalse(hide_garage_dnf_cars(None))
        self.assertTrue(
            hide_garage_dnf_cars({"hide_garage_dnf_cars": True})
        )
        self.assertTrue(
            hide_garage_dnf_cars({"hide_garage_dnf_cars": "true"})
        )

    def test_number_black_outline_white_and_blue(self) -> None:
        normal = marker_colors("LMGT3", {})
        self.assertEqual(normal.number_outline, "#000000")
        blue = marker_colors("LMGT3", {}, pit_exit_blue=True)
        self.assertEqual(blue.number_color, "#1E88E5")
        self.assertEqual(blue.number_outline, "#000000")
        self.assertEqual(normal.edge, "#10151D")

    def test_overall_leader_number_white_blue_on_pit_exit(self) -> None:
        # Print da Joana: coroa ok, mas o "1" do lider geral preto.
        # O numero dele e branco com contorno preto, como os demais,
        # e azul com contorno preto nas voltas de saida do box.
        leader = marker_colors("P2E", {}, is_overall_leader=True)
        self.assertEqual(leader.number_color, "#FFFFFF")
        self.assertEqual(leader.number_outline, "#000000")
        exiting = marker_colors(
            "P2E", {}, is_overall_leader=True, pit_exit_blue=True
        )
        self.assertEqual(exiting.number_color, "#1E88E5")
        self.assertEqual(exiting.number_outline, "#000000")
        # Cor de texto configurada escura nao pinta o lider de preto.
        dark = marker_colors(
            "P2E",
            {"colors": {"vehicle_text": "#000000"}},
            is_overall_leader=True,
        )
        self.assertEqual(dark.number_color, "#FFFFFF")

    def test_leader_badge_above_ball_without_touching(self) -> None:
        for ball in (12.0, 18.0, 30.0):
            for badge in (10.0, 14.0, 24.0):
                top = leader_badge_rect_top(100.0, ball, badge, 1.0)
                badge_bottom = top + badge
                ball_top = 100.0 - ball / 2.0
                self.assertLess(badge_bottom, ball_top)

    def test_class_leader_star_geometry(self) -> None:
        points = star_polygon_points(50.0, 50.0, 10.0)
        self.assertEqual(len(points), 10)
        # Ponta de cima centrada e mais alta que o centro.
        self.assertAlmostEqual(points[0][0], 50.0)
        self.assertAlmostEqual(points[0][1], 40.0)


if __name__ == "__main__":
    unittest.main()

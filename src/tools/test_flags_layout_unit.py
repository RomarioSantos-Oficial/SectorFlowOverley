from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication

from src.telemetry.models import DriverData, SessionData
from src.ui.overlay_manager import OverlayManager
from src.widget.flags.flags_editor import FlagsEditor
from src.widget.flags.flags_widget import FlagsWidget, RadarWidget
from src.widget.flags.flags_models import FlagAlert, FlagCar, FlagsSnapshot


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class FlagsLayoutUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    @staticmethod
    def _config() -> dict:
        return json.loads(
            (PROJECT_ROOT / "src/config/flags_v3_defaults.json").read_text(
                encoding="utf-8"
            )
        )

    def test_flags_can_shrink_to_110_pixels_with_proportional_content(self) -> None:
        widget = FlagsWidget("flags", self._config())
        widget.set_edit_mode(True)
        widget.resize(110, max(50, widget.height()))
        widget._apply_responsive_metrics()
        self.app.processEvents()
        widget._fit_content()
        self.app.processEvents()

        self.assertEqual(widget.minimumWidth(), 110)
        self.assertEqual(widget.width(), 110)
        self.assertLessEqual(widget.main_layout.minimumSize().width(), 110)
        self.assertAlmostEqual(widget._responsive_scale, 110 / 420, places=3)
        # Radar reduzido: metade do tamanho linear (cerca de
        # 30% da area), como a Joana pediu, com minimo de 56px
        # para LS/RS nao quebrarem no menor tamanho.
        self.assertEqual(widget.yellow_radar.width(), 56)
        widget.close()

    def test_legacy_minimum_scale_does_not_restore_old_220_pixel_limit(self) -> None:
        config = self._config()
        config["responsive_min_scale"] = 0.48
        widget = FlagsWidget("flags", config)
        widget.set_edit_mode(True)
        widget.resize(110, max(50, widget.height()))
        widget._apply_responsive_metrics()
        self.app.processEvents()

        self.assertEqual(widget.width(), 110)
        self.assertLess(widget._responsive_scale, 0.48)
        widget.close()

    def test_resize_uses_one_horizontal_pixel_without_vertical_jump(self) -> None:
        self.assertEqual(
            FlagsWidget._resize_width_from_delta(160, QPoint(3, 20)),
            163,
        )
        self.assertEqual(
            FlagsWidget._resize_width_from_delta(160, QPoint(-4, -20)),
            156,
        )
        self.assertEqual(
            FlagsWidget._resize_width_from_delta(160, QPoint(0, 30)),
            160,
        )

    def test_saved_geometry_does_not_enlarge_flags_on_high_resolution(self) -> None:
        self.assertEqual(
            OverlayManager._geometry_minimum_ratios("flags"),
            (0.01, 0.01),
        )

    def test_no_order_number_badge_over_flag_cars(self) -> None:
        # Pedido da Joana: nenhum número sobre o carro no radar das
        # flags; identificação é pelo anel de destaque e pelo cartão.
        self.assertFalse(hasattr(RadarWidget, "_show_radar_order_badge"))
        self.assertFalse(hasattr(RadarWidget, "_draw_order_badge"))

    def test_yellow_reopens_after_isolated_host_hid_window(self) -> None:
        # Contrato de produção: o host habilita o widget e marca a
        # sessão ativa; sem isso ele não pode reabrir (ver teste de
        # sessão inativa abaixo).
        config = self._config()
        config["enabled"] = True
        widget = FlagsWidget("flags", config)
        widget.set_session_active(True)
        widget.show()
        widget.widget_visivel = True
        widget.hide()
        session = SessionData(
            connected=True,
            session=10,
            game_phase=5,
            track_length_m=5000.0,
            sector_flags=(1, 0, 0),
            drivers=[
                DriverData(
                    slot_id=1,
                    driver_name="Player",
                    vehicle_class="LMGT3",
                    position=1,
                    is_player=True,
                    speed_kmh=180.0,
                    lap_distance_m=1000.0,
                ),
                DriverData(
                    slot_id=2,
                    driver_name="Confirmed Hazard",
                    vehicle_class="LMGT3",
                    position=2,
                    speed_kmh=60.0,
                    lap_distance_m=1300.0,
                    under_yellow=True,
                ),
            ],
        )

        widget.update_from_session(session)
        self.app.processEvents()

        self.assertTrue(widget.yellow_ativa)
        self.assertTrue(widget.isVisible())
        widget.close()

    def test_simultaneous_yellow_and_blue_use_one_mixed_color_radar(self) -> None:
        widget = FlagsWidget("flags", self._config())
        yellow_car = FlagCar(driver="YELLOW", category="LMGT3", raw_pos_y=-20.0)
        blue_car = FlagCar(
            driver="BLUE",
            category="HYPER",
            raw_pos_y=25.0,
            is_blue_context=True,
        )
        widget.snapshot = FlagsSnapshot(
            yellow=FlagAlert(
                active=True,
                driver="YELLOW",
                category="LMGT3",
                distance=100.0,
                tempo_gap=2.0,
                cars=[yellow_car],
            ),
            blue=FlagAlert(
                active=True,
                driver="BLUE",
                category="HYPER",
                distance=-50.0,
                tempo_gap=1.5,
                cars=[blue_car],
            ),
        )

        widget._render_snapshot()

        self.assertFalse(widget.yellow_card.isHidden())
        self.assertTrue(widget.blue_card.isHidden())
        self.assertEqual(widget.yellow_radar.cars_data, [yellow_car, blue_car])
        self.assertTrue(widget.blue_ativa)
        widget.close()

    def test_blue_only_alert_sends_cars_to_blue_radar(self) -> None:
        widget = FlagsWidget("flags", self._config())
        blue_car = FlagCar(
            driver="BLUE",
            category="HYPER",
            raw_pos_y=25.0,
            is_blue_context=True,
        )
        widget.snapshot = FlagsSnapshot(
            blue=FlagAlert(
                active=True,
                driver="BLUE",
                category="HYPER",
                cars=[blue_car],
            )
        )

        widget._render_snapshot()

        self.assertTrue(widget.blue_ativa)
        self.assertFalse(widget.blue_card.isHidden())
        self.assertEqual(widget.blue_radar.cars_data, [blue_car])
        widget.close()

    def test_compact_distance_panel_keeps_width_and_self_hazard_values(self) -> None:
        widget = FlagsWidget("flags", self._config())
        widget.resize(176, max(50, widget.height()))
        session = SessionData(
            connected=True,
            session=10,
            game_phase=5,
            track_length_m=5000.0,
            sector_flags=(1, 0, 0),
            drivers=[
                DriverData(
                    slot_id=1,
                    driver_name="Player",
                    vehicle_class="HYPER",
                    position=15,
                    is_player=True,
                    speed_kmh=0.0,
                    lap_distance_m=1000.0,
                    under_yellow=True,
                )
            ],
        )

        widget.update_from_session(session)
        widget._apply_responsive_metrics()
        self.app.processEvents()

        self.assertEqual(widget.yellow_distance.text(), "0m | 0.0s")
        self.assertGreater(widget.yellow_distance_frame.width(), 100)
        widget.close()

    def test_inactive_session_clears_stale_flag_and_prevents_reopen(self) -> None:
        config = self._config()
        config["enabled"] = True
        widget = FlagsWidget("flags", config)
        widget.set_session_active(True)
        session = SessionData(
            connected=True,
            session=10,
            game_phase=5,
            track_length_m=5000.0,
            sector_flags=(1, 0, 0),
            drivers=[
                DriverData(
                    slot_id=1,
                    driver_name="Player",
                    vehicle_class="HYPER",
                    position=1,
                    is_player=True,
                    speed_kmh=180.0,
                    lap_distance_m=1000.0,
                ),
                DriverData(
                    slot_id=2,
                    driver_name="Confirmed Hazard",
                    vehicle_class="HYPER",
                    position=2,
                    speed_kmh=30.0,
                    lap_distance_m=1200.0,
                    under_yellow=True,
                ),
            ],
        )

        widget.update_from_session(session)
        self.app.processEvents()
        self.assertTrue(widget.isVisible())

        widget.set_session_active(False)
        widget.verificar_visibilidade_widget()
        self.app.processEvents()

        self.assertFalse(widget.yellow_ativa)
        self.assertFalse(widget.widget_visivel)
        self.assertFalse(widget.isVisible())
        widget.close()


    def test_radar_lines_are_wide_and_show_inside_outside_track(self) -> None:
        radar = RadarWidget()
        left, right = radar.lane_positions(200.0)
        # Linhas bem afastadas do meio (antes 20%/80%).
        self.assertEqual((left, right), (18.0, 182.0))

        inside_left = FlagCar(path_lateral_m=-3.5, track_edge_m=7.0)
        outside_left = FlagCar(path_lateral_m=-8.4, track_edge_m=7.0)
        inside_right = FlagCar(path_lateral_m=3.5, track_edge_m=7.0)
        outside_right = FlagCar(path_lateral_m=8.4, track_edge_m=7.0)
        self.assertGreater(radar.car_x(inside_left, 200.0), left)
        self.assertLess(radar.car_x(outside_left, 200.0), left)
        self.assertLess(radar.car_x(inside_right, 200.0), right)
        self.assertGreater(radar.car_x(outside_right, 200.0), right)
        radar.close()

    def test_radar_car_far_outside_uses_border_without_clipping(self) -> None:
        radar = RadarWidget()
        width, height = 200.0, 150.0
        margin = radar.car_margin()
        far_left = FlagCar(path_lateral_m=-30.0, track_edge_m=7.0)
        far_right = FlagCar(path_lateral_m=30.0, track_edge_m=7.0)
        # Usa o espaco todo ate a borda, sem cortar carro nem anel.
        self.assertAlmostEqual(radar.car_x(far_left, width), margin)
        self.assertAlmostEqual(
            radar.car_x(far_right, width), width - margin
        )
        # LS/RS embaixo da pista, fora das linhas, maiores.
        left_lane, right_lane = radar.lane_positions(width)
        left_label, right_label = radar.lane_label_rects(width, height)
        self.assertLess(left_label.center().x(), left_lane)
        self.assertGreater(right_label.center().x(), right_lane)
        self.assertGreater(left_label.top(), radar.track_bottom(height))
        self.assertGreater(right_label.top(), radar.track_bottom(height))
        self.assertGreaterEqual(left_label.width(), 20.0)
        self.assertGreaterEqual(left_label.left(), 0.0)
        self.assertLessEqual(right_label.right(), width)
        self.assertLessEqual(left_label.bottom(), height)
        radar.close()

    def test_radar_ls_rs_outside_and_whole_at_every_size(self) -> None:
        # LS/RS quebravam conforme o tamanho do overlay: em
        # tamanho pequeno caiam para dentro das linhas. Em toda
        # escala do cartao e todo percentual do radar no editor,
        # ficam embaixo da pista, centro fora da linha do seu
        # lado, caixa inteira dentro do radar e texto cabendo.
        from PySide6.QtGui import QFontMetricsF

        for scale in (0.26, 0.4, 0.6, 1.0, 1.6, 2.2):
            for percent in (30.0, 50.0, 100.0):
                radar = RadarWidget()
                radar.set_appearance(
                    {"radar_size_percent": percent}
                )
                radar.set_ui_scale(scale)
                width = float(radar.width())
                height = float(radar.height())
                left_lane, right_lane = radar.lane_positions(width)
                left_label, right_label = radar.lane_label_rects(
                    width, height
                )
                font = radar.lane_label_font(width)
                text_w = QFontMetricsF(font).horizontalAdvance("LS")
                with self.subTest(scale=scale, percent=percent):
                    self.assertLess(left_label.center().x(), left_lane)
                    self.assertGreater(
                        right_label.center().x(), right_lane
                    )
                    self.assertGreaterEqual(left_label.left(), 0.0)
                    self.assertLessEqual(right_label.right(), width)
                    self.assertGreater(
                        left_label.top(), radar.track_bottom(height)
                    )
                    self.assertLessEqual(left_label.bottom(), height)
                    self.assertGreaterEqual(
                        left_label.width(), text_w
                    )
                    self.assertGreaterEqual(font.pixelSize(), 6)
                radar.close()

    def test_radar_side_does_not_swap_with_player_position_or_curve(self) -> None:
        radar = RadarWidget()
        # Causador parado fora da pista em LS. A jogadora muda de
        # faixa/faz a curva (player_path_lateral e projecao fisica
        # mudam), mas o lado na pista continua LS.
        car = FlagCar(
            distance=120.0,
            raw_pos_x=30.0,
            raw_pos_y=45.0,
            path_lateral_m=-8.4,
            track_edge_m=7.0,
            player_path_lateral_m=-6.0,
        )
        first = radar.car_x(car, 200.0)
        car.player_path_lateral_m = 6.0
        car.raw_pos_x = -30.0
        car.raw_pos_y = -45.0
        car.relative_orientation_rad = 2.5
        self.assertEqual(radar.car_x(car, 200.0), first)
        self.assertLess(first, radar.lane_positions(200.0)[0])
        # Vertical tambem e pela pista, nao pela projecao fisica.
        self.assertEqual(RadarWidget.car_track_distance(car), 120.0)
        radar.close()

    def test_simple_black_style_and_no_player_car_by_default(self) -> None:
        config = self._config()
        # Config antiga, sem as chaves novas: nasce simples preto e
        # sem o carro preto da jogadora.
        for key in (
            "simple_black_style",
            "show_player_marker",
            "track_half_width_percent",
        ):
            config.pop(key, None)
        config["colors"] = {
            k: v for k, v in config["colors"].items()
            if not k.startswith("radar_")
        }
        widget = FlagsWidget("flags", config)
        widget.set_edit_mode(True)
        widget._apply_responsive_metrics()
        self.app.processEvents()
        self.assertFalse(widget.yellow_radar.show_player_marker)
        self.assertEqual(
            widget.yellow_radar.background_color.name(), "#000000"
        )
        self.assertIn("background-color: #000000", widget.styleSheet())
        widget.close()

        editor = FlagsEditor(self._config())
        from PySide6.QtWidgets import QLabel

        labels = {label.text() for label in editor.findChildren(QLabel)}
        self.assertIn("Estilo simples de fundo preto:", labels)
        self.assertIn("Faixa superior posição/categoria:", labels)
        self.assertIn("Mostrar seu carro no radar:", labels)
        self.assertIn("Largura da pista no radar:", labels)
        self.assertIn("Tamanho do radar:", labels)
        self.assertIn("radar_background", editor.color_buttons)
        self.assertIn("radar_line", editor.color_buttons)
        self.assertIn("radar_text", editor.color_buttons)
        editor.close()

    def test_top_band_shows_category_position_in_flag_color(self) -> None:
        widget = FlagsWidget("flags", self._config())
        widget.snapshot = FlagsSnapshot(
            yellow=FlagAlert(
                active=True,
                driver="EXEMPLO",
                category="GT3",
                position=21,
                distance=184.0,
                tempo_gap=3.2,
                sector=2,
                cars=[FlagCar(driver="EXEMPLO", category="GT3")],
            )
        )
        widget._render_snapshot()
        widget._apply_responsive_metrics()
        self.app.processEvents()
        self.assertEqual(widget.yellow_band.text(), "P21 - GT3")
        self.assertIn("QFrame#YellowBand", widget.styleSheet())
        self.assertIn("background-color: #FFEA00", widget.styleSheet())
        self.assertIn("184m", widget.yellow_distance.text())
        self.assertTrue(widget.yellow_driver_frame.isHidden())
        self.assertTrue(widget.yellow_distance_title.isHidden())
        self.assertIn("color: #FFEA00", widget.yellow_distance.styleSheet())
        self.assertEqual(widget.yellow_radar.yellow_color.name(), "#ffea00")
        self.assertEqual(widget.blue_radar.blue_color.name(), "#1e88e5")
        widget.resize(320, 200)
        widget._metrics_gate = type(widget._metrics_gate)()
        widget._apply_responsive_metrics()
        widget._fit_content()
        # Sem quadrado forcado: com o radar reduzido o cartao
        # fica cerca de 40% mais baixo que a largura.
        self.assertLess(widget.height(), widget.width() * 0.75)
        self.assertGreater(widget.height(), widget.width() * 0.45)
        # Radar com cerca de 30% da area original (metade linear).
        radar = widget.yellow_radar
        scale = widget._responsive_scale
        self.assertAlmostEqual(
            radar.width() * radar.height()
            / (400 * scale * 300 * scale),
            0.50 * 0.50,
            delta=0.03,
        )
        self.assertFalse(widget.yellow_band_frame.isHidden())
        widget.close()

        config = self._config()
        config["show_flag_top_band"] = False
        widget = FlagsWidget("flags", config)
        widget.snapshot = FlagsSnapshot(
            blue=FlagAlert(
                active=True,
                driver="AZUL",
                category="HYPER",
                position=2,
                cars=[FlagCar(driver="AZUL", category="HYPER")],
            )
        )
        widget._render_snapshot()
        widget._apply_responsive_metrics()
        self.app.processEvents()
        self.assertEqual(widget.blue_band.text(), "P2 - HYPER")
        self.assertTrue(widget.blue_band_frame.isHidden())
        widget.close()

if __name__ == "__main__":
    unittest.main()

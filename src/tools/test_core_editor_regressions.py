"""Regressões do núcleo de editores (lógica pura, sem Qt).

Cobre: save atômico/round-trip e leitura defensiva da config, restore
preservando enabled/geometria, ``due`` não-consumível dentro do tick
(fonte URL de map/flags/radar congelava), preset preservando cor
manual (tema conservador) enquanto a troca manual segue explícita, e
o orçamento de FPS escalando intervalos de isolados/driver.
"""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.ui import config_io
from src.ui.config_io import (
    atomic_write_json,
    geometry_affecting_changed,
    read_json_object,
    restored_widget_config,
    widget_config_from_root,
)
from src.ui.performance import UpdateGate, budget_scaled_interval, normalize_fps
from src.ui.presets import preset_theme
from src.ui.theme import apply_theme_to_widgets, get_theme


class AtomicWriteTests(unittest.TestCase):
    def test_round_trip_and_overwrite_without_leftovers(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "widgets.json"
            atomic_write_json(path, {"widgets": {"delta": {"enabled": True}}})
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8")),
                {"widgets": {"delta": {"enabled": True}}},
            )
            atomic_write_json(path, {"widgets": {}, "fps_budget": 30})
            self.assertEqual(read_json_object(path)["fps_budget"], 30)
            # Nenhum temporário sobra no diretório.
            self.assertEqual([p.name for p in Path(directory).iterdir()], ["widgets.json"])

    def test_failed_replace_keeps_previous_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "widgets.json"
            atomic_write_json(path, {"version": 1})
            with mock.patch.object(
                config_io.os, "replace", side_effect=OSError("disco cheio")
            ):
                with self.assertRaises(OSError):
                    atomic_write_json(path, {"version": 2})
            self.assertEqual(read_json_object(path), {"version": 1})
            self.assertEqual([p.name for p in Path(directory).iterdir()], ["widgets.json"])

    def test_transient_permission_error_is_retried(self) -> None:
        # Windows: destino aberto para leitura por um processo isolado.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "widgets.json"
            atomic_write_json(path, {"version": 1})
            real_replace = config_io.os.replace
            attempts = {"count": 0}

            def flaky_replace(source, destination):
                attempts["count"] += 1
                if attempts["count"] < 3:
                    raise PermissionError("em uso")
                return real_replace(source, destination)

            with mock.patch.object(config_io.os, "replace", flaky_replace):
                atomic_write_json(path, {"version": 2})
            self.assertEqual(read_json_object(path), {"version": 2})

    def test_unserializable_data_does_not_touch_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "widgets.json"
            atomic_write_json(path, {"version": 1})
            with self.assertRaises(TypeError):
                atomic_write_json(path, {"bad": object()})
            self.assertEqual(read_json_object(path), {"version": 1})


class DefensiveReadTests(unittest.TestCase):
    def test_root_must_be_object(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "widgets.json"
            for payload in ("[1, 2, 3]", '"texto"', "42", "{quebrado"):
                path.write_text(payload, encoding="utf-8")
                self.assertIsNone(read_json_object(path), payload)
            self.assertIsNone(read_json_object(Path(directory) / "nada.json"))

    def test_widget_config_tolerates_wrong_types(self) -> None:
        self.assertIsNone(widget_config_from_root([1], "delta"))
        self.assertIsNone(widget_config_from_root({"widgets": [1]}, "delta"))
        self.assertIsNone(
            widget_config_from_root({"widgets": {"delta": "x"}}, "delta")
        )
        self.assertIsNone(widget_config_from_root({"widgets": {}}, "delta"))
        root = {"widgets": {"delta": {"enabled": True}}}
        config = widget_config_from_root(root, "delta")
        config["enabled"] = False
        self.assertTrue(root["widgets"]["delta"]["enabled"])  # cópia


class RestoreTests(unittest.TestCase):
    def test_restore_preserves_enabled_and_geometry(self) -> None:
        default = {
            "enabled": False,
            "position": {"x": 0.5, "y": 0.05},
            "size": {"width": 0.2, "height": 0.1},
            "scale": 1.0,
            "monitor": 0,
            "opacity": 1.0,
            "colors": {"accent": "#FFD21F"},
        }
        current = {
            "enabled": True,
            "position": {"x": 0.31, "y": 0.42},
            "size": {"width": 0.27, "height": 0.18},
            "scale": 1.25,
            "monitor": 1,
            "column_width_reference_total": 640.0,
            "opacity": 0.5,
            "colors": {"accent": "#00FF00"},
        }
        restored = restored_widget_config(default, current)
        # Não desliga nem move: toggle do menu e arraste ficam sincronizados.
        self.assertTrue(restored["enabled"])
        self.assertEqual(restored["position"], current["position"])
        self.assertEqual(restored["size"], current["size"])
        self.assertEqual(restored["scale"], 1.25)
        self.assertEqual(restored["monitor"], 1)
        self.assertEqual(restored["column_width_reference_total"], 640.0)
        # Ajustes voltam ao padrão.
        self.assertEqual(restored["opacity"], 1.0)
        self.assertEqual(restored["colors"], {"accent": "#FFD21F"})
        # Entradas intactas.
        self.assertEqual(default["enabled"], False)
        self.assertEqual(current["opacity"], 0.5)

    def test_restore_without_current_or_default(self) -> None:
        self.assertEqual(
            restored_widget_config({"enabled": True}, None), {"enabled": True}
        )
        self.assertIsNone(restored_widget_config("lixo", {"enabled": True}))
        self.assertIsNone(restored_widget_config(None, None))

    def test_geometry_affecting_keys(self) -> None:
        base = {"position": {"x": 0.1}, "lock_aspect_ratio": True}
        self.assertTrue(
            geometry_affecting_changed(base, {**base, "lock_aspect_ratio": False})
        )
        self.assertTrue(
            geometry_affecting_changed(base, {**base, "auto_fit_content": False})
        )
        self.assertTrue(geometry_affecting_changed(base, {**base, "monitor": 1}))
        self.assertFalse(
            geometry_affecting_changed(base, {**base, "opacity": 0.5})
        )
        self.assertFalse(geometry_affecting_changed("lixo", None))


class UpdateGateTests(unittest.TestCase):
    def test_same_tick_is_not_consumed_twice(self) -> None:
        # Cenário do congelamento: atualização local e fonte URL consultam
        # o mesmo widget com o mesmo ``now`` no mesmo tick.
        gate = UpdateGate()
        self.assertTrue(gate.due("map", 10.0, 0.05))    # local
        self.assertTrue(gate.due("map", 10.0, 0.05))    # fonte URL
        self.assertTrue(gate.due("flags", 10.0, 0.10))
        self.assertTrue(gate.due("flags", 10.0, 0.10))
        # Tick seguinte dentro do intervalo: ninguém atualiza, nas duas
        # consultas.
        self.assertFalse(gate.due("map", 10.02, 0.05))
        self.assertFalse(gate.due("map", 10.02, 0.05))
        # Depois do intervalo, volta a atualizar (e a fonte junto).
        self.assertTrue(gate.due("map", 10.06, 0.05))
        self.assertTrue(gate.due("map", 10.06, 0.05))

    def test_clear_resets_gate(self) -> None:
        gate = UpdateGate()
        self.assertTrue(gate.due("radar", 5.0, 0.05))
        self.assertFalse(gate.due("radar", 5.01, 0.05))
        gate.clear()
        self.assertTrue(gate.due("radar", 5.01, 0.05))


class FpsBudgetTests(unittest.TestCase):
    def test_budget_scales_isolated_interval(self) -> None:
        self.assertAlmostEqual(budget_scaled_interval(0.05, 60), 0.05)
        self.assertAlmostEqual(budget_scaled_interval(0.05, 30), 0.10)
        self.assertAlmostEqual(budget_scaled_interval(0.05, 120), 0.025)
        self.assertAlmostEqual(budget_scaled_interval(0.016, 30), 0.032)
        # Inválido cai para 60, sem quebrar menu nem processo filho.
        self.assertAlmostEqual(budget_scaled_interval(0.05, "abc"), 0.05)
        self.assertAlmostEqual(budget_scaled_interval(0.05, None), 0.05)

    def test_normalize_fps_is_defensive(self) -> None:
        self.assertEqual(normalize_fps("abc"), 60)
        self.assertEqual(normalize_fps([30]), 60)
        self.assertEqual(normalize_fps(0), 60)
        self.assertEqual(normalize_fps(30), 30)


class PresetThemeTests(unittest.TestCase):
    def _widgets_and_baseline(self) -> tuple[dict, dict]:
        baseline = {
            "delta": {
                "enabled": True,
                "colors": {"background": "#000000", "accent": "#FFD21F"},
            }
        }
        widgets = copy.deepcopy(baseline)
        # Cor manual da usuária depois da última aplicação de tema.
        widgets["delta"]["colors"]["accent"] = "#00FF00"
        return widgets, baseline

    def test_preset_preserves_manual_color(self) -> None:
        widgets, baseline = self._widgets_and_baseline()
        theme = get_theme(preset_theme("streamer"))  # broadcast
        themed, _ = apply_theme_to_widgets(
            widgets, theme, baselines=baseline, explicit=False
        )
        self.assertEqual(themed["delta"]["colors"]["accent"], "#00FF00")
        # O que não foi personalizado acompanha o tema do preset.
        self.assertEqual(
            themed["delta"]["colors"]["background"],
            theme["colors"]["background"],
        )

    def test_manual_theme_choice_stays_explicit(self) -> None:
        widgets, baseline = self._widgets_and_baseline()
        theme = get_theme(preset_theme("streamer"))
        themed, _ = apply_theme_to_widgets(
            widgets, theme, baselines=baseline, explicit=True
        )
        self.assertEqual(
            themed["delta"]["colors"]["accent"], theme["colors"]["accent"]
        )


if __name__ == "__main__":
    unittest.main()

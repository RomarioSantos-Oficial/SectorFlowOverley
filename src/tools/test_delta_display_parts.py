"""Partes exibidas do Delta combináveis (sem Qt de verdade).

Cabeçalho, barra de ganho/perda, voltas/tempos (setores), histórico e
anúncio de volta mais rápida são interruptores independentes no
editor: só cabeçalho, só voltas, só volta mais rápida, tudo junto —
e a altura acompanha o que está visível, sem buraco vazio onde a
parte desligada estava. Config antiga sem as chaves = como hoje.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class _Rect:
    def __init__(self, x=0.0, y=0.0, w=0.0, h=0.0):
        self._x, self._y, self._w, self._h = x, y, w, h

    def left(self):
        return self._x

    def top(self):
        return self._y

    def width(self):
        return self._w

    def height(self):
        return self._h


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_qt = types.ModuleType("PySide6")
_qt_core = types.ModuleType("PySide6.QtCore")
_qt_core.QRectF = _Rect
_qt.QtCore = _qt_core
sys.modules.setdefault("PySide6", _qt)
sys.modules.setdefault("PySide6.QtCore", _qt_core)

defaults = _load("parts_config_defaults", "src/widget/base/config_defaults.py")
delta_bar_enabled = defaults.delta_bar_enabled
delta_element_enabled = defaults.delta_element_enabled

_pkg = types.ModuleType("delta_parts_pkg")
_pkg.__path__ = []
sys.modules["delta_parts_pkg"] = _pkg
_load("delta_parts_pkg.delta_animation", "src/widget/delta/delta_animation.py")
layout_mod = _load(
    "delta_parts_pkg.delta_layout", "src/widget/delta/delta_layout.py"
)
Engine = layout_mod.DeltaLayoutEngine


def cfg(**elements):
    return {
        "show_gain_loss": elements.pop("show_gain_loss", True),
        "elements": {
            key: {"enabled": value} for key, value in elements.items()
        },
    }


def height(config, fastest=0):
    return Engine().preferred_height(1200, config, fastest)


class BarEnabledTests(unittest.TestCase):
    def test_old_config_keeps_bar(self):
        self.assertTrue(delta_bar_enabled({}))
        self.assertTrue(delta_bar_enabled(None))
        self.assertTrue(delta_bar_enabled({"elements": {}}))

    def test_either_key_turns_bar_off(self):
        self.assertFalse(delta_bar_enabled({"show_gain_loss": False}))
        self.assertFalse(delta_bar_enabled(cfg(delta_bar=False)))
        self.assertFalse(delta_bar_enabled({"show_gain_loss": "false"}))

    def test_parts_default_like_today(self):
        for key in ("header", "sectors", "fastest_lap", "delta_bar"):
            self.assertTrue(delta_element_enabled({}, key), key)
        self.assertFalse(delta_element_enabled({}, "history"))


class LayoutCombinationTests(unittest.TestCase):
    def test_all_on_is_tallest(self):
        full = height(cfg(history=True), fastest=1)
        self.assertGreater(full, height(cfg(), fastest=1))
        self.assertGreater(height(cfg(), fastest=1), height(cfg()))

    def test_bar_off_collapses_without_hole(self):
        self.assertLess(height(cfg(show_gain_loss=False)), height(cfg()))
        layout = Engine().build(
            _Rect(0, 0, 1200, 2000), cfg(show_gain_loss=False), 0
        )
        self.assertIsNone(layout.delta_bar)
        self.assertIsNotNone(layout.header)

    def test_header_only(self):
        only = cfg(
            show_gain_loss=False,
            history=False,
            sectors=False,
            fastest_lap=False,
        )
        layout = Engine().build(_Rect(0, 0, 1200, 2000), only, 0)
        self.assertIsNotNone(layout.header)
        self.assertIsNone(layout.delta_bar)
        self.assertIsNone(layout.sectors)
        self.assertIsNone(layout.fastest)
        self.assertLess(height(only), height(cfg()))

    def test_laps_only(self):
        only = cfg(
            header=False,
            show_gain_loss=False,
            history=False,
            fastest_lap=False,
        )
        layout = Engine().build(_Rect(0, 0, 1200, 2000), only, 0)
        self.assertIsNone(layout.header)
        self.assertIsNotNone(layout.sectors)

    def test_fastest_only(self):
        only = cfg(
            header=False,
            show_gain_loss=False,
            history=False,
            sectors=False,
        )
        layout = Engine().build(_Rect(0, 0, 1200, 2000), only, 1)
        self.assertIsNotNone(layout.fastest)
        self.assertIsNone(layout.header)
        self.assertIsNone(layout.delta_bar)
        self.assertLess(height(only, fastest=0), height(only, fastest=1))
        self.assertLessEqual(height(only, fastest=0), 48)

    def test_history_independent_of_bar(self):
        layout = Engine().build(
            _Rect(0, 0, 1200, 2000),
            cfg(show_gain_loss=False, history=True),
            0,
        )
        self.assertIsNone(layout.delta_bar)
        self.assertIsNotNone(layout.history)


class EditorAndDefaultsTests(unittest.TestCase):
    def test_editor_exposes_each_part(self):
        source = (ROOT / "src/widget/delta/delta_editor.py").read_text(
            encoding="utf-8"
        )
        for label in (
            "Cabeçalho",
            "Barra de ganho/perda (com o número)",
            "Voltas e tempos (setores S1 / S2 / S3)",
            "Anúncio de melhor volta da categoria",
            "Histórico do Delta",
        ):
            self.assertIn(label, source)
        self.assertIn('self.config["show_gain_loss"] = enabled', source)
        self.assertIn('item["locked"] = False', source)

    def test_factory_bar_unlocked(self):
        defaults_json = json.loads(
            (ROOT / "src/config/delta_v2_defaults.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertFalse(defaults_json["elements"]["delta_bar"]["locked"])
        widgets = json.loads(
            (ROOT / "src/config/widgets.json").read_text(encoding="utf-8")
        )
        found = []

        def walk(node, path=""):
            if isinstance(node, dict):
                if path.rsplit("/", 1)[-1] == "delta":
                    found.append(node)
                for key, value in node.items():
                    walk(value, path + "/" + key)
            elif isinstance(node, list):
                for item in node:
                    walk(item, path)

        walk(widgets)
        self.assertTrue(found)
        for delta in found:
            self.assertFalse(delta["elements"]["delta_bar"]["locked"])

    def test_new_labels_translated(self):
        for lang in ("de", "en", "es", "fr", "it", "ko", "pl", "zh_CN"):
            catalog = json.loads(
                (ROOT / f"src/i18n/locales/{lang}.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertIn("Barra de ganho/perda (com o número)", catalog)
            self.assertIn("Voltas e tempos (setores S1 / S2 / S3)", catalog)


if __name__ == "__main__":
    unittest.main()

"""Badge maior e com tamanho editavel (pedido da Joana, 2026-12-22).

A badge ficava muito pequena na celula. Agora o padrao e 56 px, o
editor do Standings e do Relative tem "Tamanho da badge:" na aba
Geral > Colunas, a largura da coluna e a altura da linha acompanham
o tamanho escolhido (sem cortar nem sobrepor) e a margem
transparente das imagens oficiais e aparada para a arte visivel
ocupar o tamanho escolhido.
"""
from __future__ import annotations

import copy
import json
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[2]

try:
    from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QLabel
except ImportError:  # pragma: no cover
    QApplication = None

if QApplication is not None:
    _APP = QApplication.instance() or QApplication([])
    from src.widget.relative.relative_editor import RelativeEditor
    from src.widget.standings.standings_assets import BadgeImageStore
    from src.widget.standings.standings_editor import StandingsEditor
    from src.widget.standings.standings_models import (
        CategoryBlock,
        StandingRow,
    )
    from src.widget.standings.standings_widget import StandingsWidget


def _factory(name: str = "standings") -> dict:
    data = json.loads(
        (ROOT / "src/config/widgets.json").read_text(encoding="utf-8"))
    return copy.deepcopy(data["widgets"][name])


@unittest.skipIf(QApplication is None, "sem PySide6")
class BadgeSizeTests(unittest.TestCase):
    def _widget(self, overrides: dict | None = None) -> StandingsWidget:
        config = _factory()
        config.pop("badge_size", None)
        if overrides:
            config.update(overrides)
        widget = StandingsWidget("standings", config)
        widget.view.categories = [CategoryBlock(
            class_name="HYPERCAR", class_key="HYPERCAR",
            started=1, total=1, current_lap=1,
            total_laps_text="10", show_count=True,
            rows=[StandingRow(driver_name="Piloto Teste", badge="S397")],
        )]
        widget._layout_cache_enabled = None
        widget._layout_cache_specs = None
        return widget

    def test_default_is_bigger_and_column_and_row_follow(self) -> None:
        widget = self._widget()
        self.assertEqual(widget._badge_size(), 56.0)
        # Coluna cabe a badge escolhida mesmo com largura manual menor.
        self.assertGreaterEqual(
            widget._effective_column_width("badge", 40.0), 66.0)
        specs = dict(
            (key, preferred)
            for key, preferred, _minimum, _manual
            in widget._column_width_specs()
        )
        self.assertGreaterEqual(specs["badge"], 66.0)
        # Linha cresce junto: badge de 56 cabe inteira sem sobrepor.
        self.assertGreaterEqual(widget._design_row_height(), 64.0)

    def test_chosen_size_drives_column_and_row(self) -> None:
        widget = self._widget({"badge_size": 90})
        self.assertEqual(widget._badge_size(), 90.0)
        self.assertGreaterEqual(
            widget._effective_column_width("badge", 66.0), 100.0)
        self.assertGreaterEqual(widget._design_row_height(), 98.0)
        # Largura manual maior continua valendo.
        self.assertEqual(
            widget._effective_column_width("badge", 140.0), 140.0)
        # Sem badge na sessao, a linha volta ao configurado.
        widget.view.categories[0].rows[0].badge = ""
        widget._layout_cache_enabled = None
        self.assertEqual(
            widget._design_row_height(),
            max(14.0, float(widget._value("row_height"))),
        )

    def test_editor_control_exists_and_saves_both_widgets(self) -> None:
        for editor_class, name in (
            (StandingsEditor, "standings"),
            (RelativeEditor, "relative"),
        ):
            with self.subTest(editor=name):
                config = _factory(name)
                config.pop("badge_size", None)
                editor = editor_class(config)
                labels = [
                    label.text()
                    for label in editor.findChildren(QLabel)
                ]
                self.assertIn("Tamanho da badge:", labels)
                spins = [
                    spin for spin in editor.findChildren(QDoubleSpinBox)
                    if spin.suffix() == " px"
                    and spin.minimum() == 24.0
                    and spin.maximum() == 110.0
                ]
                self.assertEqual(len(spins), 1)
                self.assertEqual(spins[0].value(), 56.0)
                spins[0].setValue(80.0)
                self.assertEqual(editor.config["badge_size"], 80.0)
                # Reabre com o valor salvo.
                reopened = editor_class(editor.config)
                reopened_spins = [
                    spin
                    for spin in reopened.findChildren(QDoubleSpinBox)
                    if spin.suffix() == " px"
                    and spin.minimum() == 24.0
                    and spin.maximum() == 110.0
                ]
                self.assertEqual(reopened_spins[0].value(), 80.0)

    def test_transparent_margin_is_trimmed(self) -> None:
        store = BadgeImageStore(ROOT, {"use_badge_images": True})
        pixmap = store.pixmap("Content Creator", 56, 56)
        self.assertIsNotNone(pixmap)
        # Sem aparar, a arte ocuparia ~47 px de altura na caixa de 56.
        self.assertGreaterEqual(pixmap.height(), 54)
        self.assertLessEqual(pixmap.width(), 56)


if __name__ == "__main__":
    unittest.main()

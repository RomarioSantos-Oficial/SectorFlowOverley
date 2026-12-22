"""Botões alternáveis da barra do menu não cortam nem rearranjam.

Regressão de 2026-12-22 (prints da Joana): ao ligar o modo de
edição, o botão roxo cortava nas pontas ("odo edição: LIGADC") e o
grupo Execução subia de linha, rearranjando o menu. Causa: ligado o
texto é mais curto, mas desenha em negrito 800, e o sizeHint do Qt
mede no peso normal. A reserva de largura mede os dois estados nos
dois pesos, então a largura é a mesma ligado e desligado.
"""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtGui import QFont, QFontMetrics  # noqa: E402
from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QWidget  # noqa: E402

from src.ui.main_menu_window import MainMenuWindow  # noqa: E402
from src.ui.theme import build_menu_stylesheet, get_theme  # noqa: E402

LOCALES = ("en", "de", "es", "fr", "it", "ko", "pl", "zh_CN")


def _bold_advance(button: QPushButton, text: str) -> int:
    bold = QFont(button.font())
    bold.setWeight(QFont.Weight(800))
    return QFontMetrics(bold).horizontalAdvance(text)


class ToggleButtonWidthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _button(self, text: str) -> QPushButton:
        host = QWidget()
        host.setStyleSheet(
            build_menu_stylesheet(get_theme("sectorflow_dark"))
        )
        layout = QHBoxLayout(host)
        button = QPushButton(text)
        button.setObjectName("toolbarButton")
        button.setCheckable(True)
        layout.addWidget(button)
        self._host = host
        return button

    def test_edit_mode_width_same_and_fits_both_states(self) -> None:
        on, off = "Modo edição: LIGADO", "Modo edição: DESLIGADO"
        button = self._button(off)
        MainMenuWindow._reserve_toggle_button_width(button, (on, off))
        reserved = button.minimumWidth()
        for checked, text in ((False, off), (True, on)):
            button.setChecked(checked)
            button.setText(text)
            # Largura reservada não muda com o estado (sem rearranjo)
            # e o texto em negrito cabe com padding e borda.
            self.assertEqual(button.minimumWidth(), reserved)
            self.assertGreaterEqual(
                reserved, _bold_advance(button, text) + 26
            )

    def test_demo_button_fits_checked_bold(self) -> None:
        button = self._button("Demonstração")
        MainMenuWindow._reserve_toggle_button_width(
            button, ("Demonstração",)
        )
        button.setChecked(True)
        self.assertGreaterEqual(
            button.minimumWidth(),
            _bold_advance(button, "Demonstração") + 26,
        )

    def test_all_languages_fit_both_states(self) -> None:
        for locale in LOCALES:
            catalog = json.loads(
                (
                    PROJECT_ROOT
                    / "src" / "i18n" / "locales" / f"{locale}.json"
                ).read_text(encoding="utf-8")
            )
            on = catalog["Modo edição: LIGADO"]
            off = catalog["Modo edição: DESLIGADO"]
            button = self._button(off)
            MainMenuWindow._reserve_toggle_button_width(
                button, (on, off)
            )
            for text in (on, off):
                self.assertGreaterEqual(
                    button.minimumWidth(),
                    _bold_advance(button, text) + 26,
                    (locale, text),
                )


if __name__ == "__main__":
    unittest.main()

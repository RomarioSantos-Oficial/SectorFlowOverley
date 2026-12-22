"""Salvamento automatico e leitura fiel ao reabrir (regra da Joana).

Arrastar no modo de edicao grava no widgets.json na hora, sem
"Salvar layout" nem desligar a edicao; ao reiniciar, posicao e
tamanho voltam como foram deixados. Regressao: a bateria (e flags,
tyres, weather) aplicava a geometria com a altura inicial da janela
(480 px do Qt) em vez da altura salva, deslocando o y no clamp e
esticando o fundo; ao reabrir ela mudava de lugar.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QEvent, QPointF, QRect, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover - ambiente sem Qt
    QApplication = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipIf(QApplication is None, "PySide6 ausente")
class AutosavePersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _pump(self) -> None:
        for _ in range(6):
            self.app.processEvents()

    def test_battery_reopens_at_saved_position_without_stretched_background(self):
        from src.widget.battery.battery_widget import BatteryWidget

        config = json.loads(
            (ROOT / "src/config/widgets.json").read_text(encoding="utf-8")
        )["widgets"]["battery"]
        config["display_model"] = "percent"
        config["position"] = {"x": 0.2, "y": 0.65}
        config["size"] = {"width": 0.045, "height": 0.16}
        widget = BatteryWidget("battery", deepcopy(config))
        widget.apply_normalized_geometry(QRect(0, 0, 1920, 1080))
        widget.show()
        self._pump()
        # y salvo (0.65 * 1080 = 702), nao deslocado pela altura
        # inicial de 480 px; fundo abraça o conteudo, sem esticar.
        self.assertAlmostEqual(widget.x(), 384, delta=3)
        self.assertAlmostEqual(widget.y(), 702, delta=3)
        self.assertLess(widget.height(), 220)
        widget.close()

    def test_drag_release_saves_to_json_and_survives_restart(self):
        from src.ui.overlay_manager import OverlayManager

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "widgets.json"
            shutil.copy(ROOT / "src/config/widgets.json", path)
            manager = OverlayManager(path)
            manager.config_data["widgets"]["battery"]["enabled"] = True
            manager.save_config()
            widget = manager.create_widget("battery")
            manager.set_edit_mode(True)
            widget.show()
            self._pump()
            widget.move(500, 400)
            release = QMouseEvent(
                QEvent.Type.MouseButtonRelease,
                QPointF(1, 1),
                QPointF(501, 401),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            )
            self.app.sendEvent(widget, release)
            self._pump()
            saved = json.loads(path.read_text(encoding="utf-8"))
            screen = widget.screen().geometry()
            self.assertAlmostEqual(
                saved["widgets"]["battery"]["position"]["x"],
                500 / screen.width(),
                places=3,
            )
            self.assertAlmostEqual(
                saved["widgets"]["battery"]["position"]["y"],
                400 / screen.height(),
                places=3,
            )
            # Perfil ativo sincronizado com o topo (nada se perde
            # na leitura que prefere o perfil ao reabrir).
            profile = saved["profiles"][saved["active_profile"]]
            self.assertEqual(
                profile["widgets"]["battery"]["position"],
                saved["widgets"]["battery"]["position"],
            )
            manager.close_all()

            reopened = OverlayManager(path)
            self.assertEqual(
                reopened.config_data["widgets"]["battery"]["position"],
                saved["widgets"]["battery"]["position"],
            )
            reopened.close_all()


if __name__ == "__main__":
    unittest.main()

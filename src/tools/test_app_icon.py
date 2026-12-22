from __future__ import annotations

import struct
import unittest
from pathlib import Path

from src.ui.app_icon_image import (
    APP_ICON_SIZES,
    app_icon_png_bytes,
    taskbar_icon_png_bytes,
)

ROOT = Path(__file__).resolve().parents[2]


class AppIconTests(unittest.TestCase):
    def test_master_png_is_square_512(self) -> None:
        data = app_icon_png_bytes()
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (512, 512))

    def test_windows_sizes_cover_tray_to_shortcut(self) -> None:
        self.assertEqual(
            APP_ICON_SIZES,
            (16, 20, 24, 32, 40, 48, 64, 128, 256),
        )

    def test_rounded_corners_and_dark_background(self) -> None:
        try:
            from PySide6.QtGui import QImage
        except ImportError:
            self.skipTest("PySide6 indisponível")
        image = QImage.fromData(app_icon_png_bytes(), "PNG")
        self.assertFalse(image.isNull())
        for x, y in ((0, 0), (511, 0), (0, 511), (511, 511)):
            self.assertEqual(image.pixelColor(x, y).alpha(), 0)
        # Fundo escuro no topo e símbolo branco no centro.
        self.assertLess(image.pixelColor(256, 24).lightness(), 80)
        self.assertGreater(image.pixelColor(256, 256).lightness(), 200)

    def test_taskbar_icon_is_white_without_background(self) -> None:
        data = taskbar_icon_png_bytes()
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (512, 512))
        try:
            from PySide6.QtGui import QImage
        except ImportError:
            self.skipTest("PySide6 indisponível")
        image = QImage.fromData(data, "PNG")
        self.assertFalse(image.isNull())
        # Sem fundo: cantos e bordas transparentes, símbolo branco.
        for x, y in ((0, 0), (256, 8), (8, 256), (511, 511)):
            self.assertEqual(image.pixelColor(x, y).alpha(), 0, (x, y))
        self.assertGreater(image.pixelColor(256, 256).lightness(), 200)

    def test_same_icon_wired_everywhere(self) -> None:
        runtime = (ROOT / "src/tools/run_sector_flow_lmu.py").read_text(
            encoding="utf-8"
        )
        menu = (ROOT / "src/ui/main_menu_window.py").read_text(
            encoding="utf-8"
        )
        generator = (ROOT / "build/create_installer_assets.py").read_text(
            encoding="utf-8"
        )
        spec = (ROOT / "build/SectorFlow.spec").read_text(encoding="utf-8")
        installer = (ROOT / "build/sectorflow_installer.iss").read_text(
            encoding="utf-8"
        )

        # Janela/barra: só branco transparente. Bandeja: escuro arredondado.
        self.assertIn("app.setWindowIcon(taskbar_icon(APPLICATION_ICON))", runtime)
        self.assertIn("icon = application_icon(APPLICATION_ICON)", runtime)
        app_icon = (ROOT / "src/ui/app_icon.py").read_text(encoding="utf-8")
        self.assertIn("def application_icon(", app_icon)
        self.assertIn("def taskbar_icon(", app_icon)
        for name in (
            "src/tools/run_driver_panel_lmu.py",
            "src/ui/isolated_widget_process.py",
            "src/widget/driver_panel/driver_panel_process.py",
        ):
            source = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("app.setWindowIcon(taskbar_icon())", source, name)
        self.assertIn("app_icon_png_bytes", menu)
        # Build gera PNG/ICO/BMP da mesma fonte antes do PyInstaller.
        self.assertIn("create_installer_assets()", spec)
        self.assertIn("images/logo/Logo.ico", spec)
        self.assertIn("AppIcon.png", generator)
        self.assertIn("Logo.ico", generator)
        self.assertIn("Logo.bmp", generator)
        # Instalador, desinstalador e atalhos usam o ícone gerado/exe.
        self.assertIn(r"SetupIconFile=..\images\logo\Logo.ico", installer)
        self.assertIn(r"UninstallDisplayIcon={app}\{#MyAppExeName}", installer)
        self.assertIn(r'IconFilename: "{app}\{#MyAppExeName}"', installer)


if __name__ == "__main__":
    unittest.main()

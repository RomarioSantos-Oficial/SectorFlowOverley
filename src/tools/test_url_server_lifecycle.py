from __future__ import annotations

import os
import socket
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

from src.ui.widget_registry import WIDGET_DEFINITIONS
from src.widget.url.url_editor import AVAILABLE
from src.widget.url.url_server_widget import UrlServerWidget


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class UrlServerLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_editor_lists_every_implemented_publishable_widget(self) -> None:
        expected = {
            definition.widget_id
            for definition in WIDGET_DEFINITIONS
            if definition.implemented and definition.widget_id != "url"
        }
        self.assertEqual(set(AVAILABLE), expected)
        self.assertIn("lap_timer", AVAILABLE)

    def test_disabling_stops_capture_and_closes_listening_port(self) -> None:
        port = free_port()
        enabled = {
            "enabled": True,
            "bind_host": "127.0.0.1",
            "port": port,
            "fps": 10,
            "published_widgets": [],
        }
        widget = UrlServerWidget("url", enabled)
        try:
            self.assertIsNotNone(widget._server)
            with urlopen(f"http://127.0.0.1:{port}/", timeout=1.0) as response:
                self.assertEqual(response.status, 200)
            # Ativar sobe o servidor de verdade: /health responde ja.
            with urlopen(f"http://127.0.0.1:{port}/health", timeout=1.0) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), b"ok")

            widget.update_config({**enabled, "enabled": False})
            self.assertIsNone(widget._server)
            self.assertIsNone(widget._thread)
            self.assertFalse(widget._timer.isActive())
            with self.assertRaises(OSError):
                socket.create_connection(("127.0.0.1", port), timeout=0.2)
        finally:
            widget.stop_server()
            widget.deleteLater()

    def test_reenabling_restores_output_and_first_frame(self) -> None:
        port = free_port()
        enabled = {
            "enabled": True,
            "bind_host": "127.0.0.1",
            "port": port,
            "fps": 10,
            "published_widgets": ["delta"],
        }
        widget = UrlServerWidget("url", enabled)
        source = QLabel("DELTA")
        source.resize(272, 90)
        source.setStyleSheet("background:#112233;color:white")
        try:
            widget.set_sources({"delta": source})
            widget.set_output_active(True)
            self.assertTrue(widget.output_active)
            self.assertFalse(widget.frames.get("delta"))
            widget._mark_client_active("delta")
            widget.capture_frames()
            self.assertTrue(widget.frames.get("delta"))

            widget.update_config({**enabled, "enabled": False})
            self.assertFalse(widget.output_active)
            self.assertFalse(widget.frames)

            widget.update_config(enabled)
            self.assertTrue(widget.output_active)
            widget._mark_client_active("delta")
            widget.capture_frames()
            self.assertTrue(widget.frames.get("delta"))
            with urlopen(
                f"http://127.0.0.1:{port}/frame/delta.png",
                timeout=1.0,
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertGreater(len(response.read()), 100)
        finally:
            widget.stop_server()
            source.deleteLater()
            widget.deleteLater()

    def test_widget_page_preloads_frame_without_flicker(self) -> None:
        # Trocar o src direto apagava a imagem a cada tick no OBS
        # (piscando); sem dados tem que ficar transparente e parado.
        widget = UrlServerWidget(
            "url",
            {"enabled": False, "bind_host": "127.0.0.1", "port": 0, "fps": 10},
        )
        try:
            widget.set_sources({"delta": QLabel("DELTA")})
            page = widget._widget_html("delta")
            self.assertIn("new Image()", page)
            self.assertIn("onload", page)
            self.assertIn("onerror", page)
            self.assertIn("opacity=0", page)
            self.assertNotIn("setInterval", page)
        finally:
            widget.stop_server()
            widget.deleteLater()

    def test_unpublished_widget_has_no_page_and_transparent_frame(self) -> None:
        port = free_port()
        config = {
            "enabled": True,
            "bind_host": "127.0.0.1",
            "port": port,
            "fps": 10,
            "published_widgets": [],
        }
        widget = UrlServerWidget("url", config)
        try:
            with self.assertRaises(HTTPError) as page_error:
                urlopen(f"http://127.0.0.1:{port}/widget/delta", timeout=1.0)
            self.assertEqual(page_error.exception.code, 404)
            # Frame de widget desativado/despublicado: PNG transparente,
            # nunca 404 (HTML de erro no <img> piscava no OBS).
            with urlopen(
                f"http://127.0.0.1:{port}/frame/delta.png", timeout=1.0
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(response.read().startswith(b"\x89PNG"))
        finally:
            widget.stop_server()
            widget.deleteLater()

    def test_protected_widget_source_is_transparent_not_protection_image(
        self,
    ) -> None:
        # Joana 2026-12-22: a fonte do Standings no pit mostrou a
        # logo de protecao. Fonte de widget nunca mostra a imagem;
        # protegido = transparente. Imagem so em /privacy-screen.
        port = free_port()
        config = {
            "enabled": True,
            "bind_host": "127.0.0.1",
            "port": port,
            "fps": 10,
            "published_widgets": ["standings"],
            "hide_setup_in_garage": True,
        }
        widget = UrlServerWidget("url", config)
        source = QLabel("STANDINGS")
        source.resize(272, 90)
        try:
            widget.set_sources({"standings": source})
            widget.set_privacy_desired(True, "active_garage")
            self.assertTrue(widget.privacy_protected)
            with urlopen(
                f"http://127.0.0.1:{port}/frame/standings.png",
                timeout=1.0,
            ) as response:
                payload = response.read()
                self.assertEqual(response.status, 200)
                self.assertTrue(payload.startswith(b"\x89PNG"))
                # PNG 1x1 transparente, nao a imagem de protecao.
                self.assertLess(len(payload), 200)
            with urlopen(
                f"http://127.0.0.1:{port}/widget/standings", timeout=1.0
            ) as response:
                page = response.read().decode("utf-8")
                self.assertIn("/frame/standings.png", page)
                self.assertNotIn("privacy", page)
            with urlopen(
                f"http://127.0.0.1:{port}/privacy-screen", timeout=1.0
            ) as response:
                self.assertIn(
                    "privacy-img", response.read().decode("utf-8")
                )
        finally:
            widget.stop_server()
            source.deleteLater()
            widget.deleteLater()

    def test_published_widget_without_first_frame_returns_transparent(self) -> None:
        port = free_port()
        config = {
            "enabled": True,
            "bind_host": "127.0.0.1",
            "port": port,
            "fps": 10,
            "published_widgets": ["delta"],
        }
        widget = UrlServerWidget("url", config)
        source = QLabel("DELTA")
        source.resize(272, 90)
        try:
            widget.set_sources({"delta": source})
            with urlopen(
                f"http://127.0.0.1:{port}/frame/delta.png",
                timeout=1.0,
            ) as response:
                # Sem primeiro frame: transparente, nunca 204 (o OBS
                # segurava o quadro anterior/piscava com 204).
                self.assertEqual(response.status, 200)
                self.assertTrue(response.read().startswith(b"\x89PNG"))
        finally:
            widget.stop_server()
            source.deleteLater()
            widget.deleteLater()


if __name__ == "__main__":
    unittest.main()


    def test_occupied_port_records_error_instead_of_silent_failure(self) -> None:
        blocker = socket.socket()
        blocker.bind(("0.0.0.0", 0))
        blocker.listen(1)
        port = int(blocker.getsockname()[1])
        try:
            widget = UrlServerWidget("url", {
                "enabled": True, "bind_host": "127.0.0.1", "port": port,
                "fps": 10, "published_widgets": [],
            })
            try:
                self.assertIsNone(widget._server)
                self.assertIn(str(port), widget.last_error)
            finally:
                widget.stop_server()
                widget.deleteLater()
        finally:
            blocker.close()

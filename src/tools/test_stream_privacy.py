"""Tela de protecao para streamer (sem Qt/LMU).

Gatilho e a garagem: o jogo informa in_garage, nao a aba de setup.
Opcao ligada + garagem = so imagem na tela compartilhada; fora da
garagem ou opcao desligada = widgets sempre.
"""
from __future__ import annotations

import os
import tempfile
import types
import unittest

from src.widget.url.network_share import (
    load_privacy_image,
    player_in_garage,
    privacy_active,
    privacy_display_mode,
    privacy_enabled,
    protection_html,
)

ON = {"hide_setup_in_garage": True}
OFF = {"hide_setup_in_garage": False}


class PrivacyStateTests(unittest.TestCase):
    def test_default_off(self) -> None:
        self.assertFalse(privacy_enabled({}))
        self.assertFalse(privacy_active({}, True))

    def test_garage_plus_option_is_image(self) -> None:
        self.assertTrue(privacy_active(ON, True))
        self.assertTrue(privacy_active({"hide_setup_in_garage": "true"}, True))

    def test_outside_garage_is_widgets(self) -> None:
        self.assertFalse(privacy_active(ON, False))

    def test_option_off_is_always_widgets(self) -> None:
        self.assertFalse(privacy_active(OFF, True))
        self.assertFalse(privacy_active({"hide_setup_in_garage": "false"}, True))

    def test_player_in_garage_from_session(self) -> None:
        session = types.SimpleNamespace(drivers=[
            types.SimpleNamespace(is_player=False, in_garage=True),
            types.SimpleNamespace(is_player=True, in_garage=True),
        ])
        self.assertTrue(player_in_garage(session))
        session.drivers[1].in_garage = False
        self.assertFalse(player_in_garage(session))
        self.assertFalse(player_in_garage(types.SimpleNamespace(drivers=[])))
        self.assertFalse(player_in_garage(None))


class PrivacyImageTests(unittest.TestCase):
    def test_default_image_is_sector_flow_logo_jpeg(self) -> None:
        data, mime = load_privacy_image({})
        self.assertEqual(mime, "image/jpeg")
        self.assertTrue(data.startswith(b"\xff\xd8"))
        self.assertGreater(len(data), 1000)

    def test_custom_image_served_as_chosen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "minha.jpg")
            with open(path, "wb") as handle:
                handle.write(b"\xff\xd8fake-jpeg")
            data, mime = load_privacy_image({"privacy_image_path": path})
        self.assertEqual(data, b"\xff\xd8fake-jpeg")
        self.assertEqual(mime, "image/jpeg")

    def test_missing_or_unsupported_falls_back_to_default(self) -> None:
        for config in (
            {"privacy_image_path": "/nao/existe.png"},
            {"privacy_image_path": "/tmp/setup.txt"},
            {"privacy_image_path": ""},
        ):
            data, mime = load_privacy_image(config)
            self.assertEqual(mime, "image/jpeg")
            self.assertTrue(data.startswith(b"\xff\xd8"))


class ProtectionPageTests(unittest.TestCase):
    def test_page_has_only_image_no_widget_or_frame_links(self) -> None:
        page = protection_html()
        self.assertIn("/privacy-image", page)
        self.assertNotIn("/widget/", page)
        self.assertNotIn("/frame/", page)
        self.assertNotIn("standings", page.lower())

    def test_server_routes_protect_panel_widget_and_frame(self) -> None:
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        with open(os.path.join(root, "src/widget/url/url_server_widget.py"),
                  encoding="utf-8") as handle:
            source = handle.read()
        # Painel + widget individual + frame: nenhum dado no protegido.
        self.assertIn("owner.privacy_protected and", source)
        self.assertIn('path.startswith("/widget/")', source)
        self.assertIn("if owner.privacy_protected:", source)
        self.assertIn("self.frames.clear()", source)

    def test_display_mode_default_centered_60(self) -> None:
        self.assertEqual(privacy_display_mode({}), "centered")
        self.assertEqual(
            privacy_display_mode({"privacy_display_mode": "fullscreen"}),
            "fullscreen",
        )
        self.assertEqual(
            privacy_display_mode({"privacy_display_mode": "lixo"}), "centered"
        )
        centered = protection_html(mode="centered")
        self.assertIn("width:60%", centered)
        self.assertIn("justify-content:center", centered)
        full = protection_html(mode="fullscreen")
        self.assertIn("width:100%", full)
        self.assertIn("object-fit:contain", centered)
        self.assertIn("object-fit:contain", full)

    def test_editor_exposes_option_and_image_choice(self) -> None:
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        with open(os.path.join(root, "src/widget/url/url_editor.py"),
                  encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("Esconder setup na transmissão", source)
        self.assertIn("hide_setup_in_garage", source)
        self.assertIn("privacy_image_path", source)
        self.assertIn("getOpenFileName", source)
        self.assertIn("privacy_display_mode", source)
        self.assertIn("Centralizada (60% da tela)", source)
        # Texto honesto: gatilho e a garagem, nao a aba.
        self.assertIn("não em qual aba você está", source)


if __name__ == "__main__":
    unittest.main()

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
    PrivacyGate,
    load_privacy_image,
    privacy_desired,
    privacy_status_reason,
    player_in_garage,
    privacy_active,
    privacy_display_mode,
    PRIVACY_SCREEN_PATH,
    privacy_enabled,
    privacy_url,
    protection_html,
    privacy_screen_html,
    player_driving_evidence,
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


class PrivacyTriggerTests(unittest.TestCase):
    def _session(self, **kw):
        base = dict(
            connected=True, application_location=3, session=1,
            navigation_state="", in_control_of_vehicle=False,
            drivers=[types.SimpleNamespace(is_player=True, in_garage=True)],
        )
        base.update(kw)
        return types.SimpleNamespace(**base)

    def test_desired_only_in_session_garage_without_control(self) -> None:
        self.assertTrue(privacy_desired(ON, self._session()))
        self.assertFalse(privacy_desired(OFF, self._session()))
        self.assertFalse(privacy_desired(ON, self._session(
            drivers=[types.SimpleNamespace(is_player=True, in_garage=False)])))
        # inControl=True parado na garagem (tela de setup) protege;
        # quem libera e sair/mover, nao esse sinal sozinho.
        self.assertTrue(privacy_desired(ON, self._session(
            in_control_of_vehicle=True)))
        self.assertFalse(privacy_desired(ON, self._session(
            navigation_state="NAV_MAIN_MENU", application_location=0,
            connected=False, session=0)))
        # Controle desconhecido na garagem: protege.
        self.assertTrue(privacy_desired(ON, self._session(
            in_control_of_vehicle=None)))

    def test_stuck_garage_signal_releases_when_driving(self) -> None:
        # Print da Joana: imagem presa na pista dirigindo.
        moving = self._session(drivers=[types.SimpleNamespace(
            is_player=True, in_garage=True, in_pits=True, speed_kmh=87.0)])
        self.assertTrue(player_driving_evidence(moving))
        self.assertFalse(privacy_desired(ON, moving))
        self.assertFalse(
            privacy_desired(ON, moving, overlays_active=False))
        # Parado na garagem fora dos boxes, sessao sincronizada:
        # localizacao nao e evidencia de direcao, protecao aparece
        # (antes esse sinal fazia ela nunca mostrar).
        parked = self._session(player_synced=True, in_monitor=False,
            drivers=[types.SimpleNamespace(
                is_player=True, in_garage=True, in_pits=False, speed_kmh=0.0)])
        self.assertTrue(
            privacy_desired(ON, parked, overlays_active=False))
        # Garagem explicita vence overlays_active=True: na tela de
        # monitor/setup o REST pode dizer inControl=True e o
        # standings do jogo estar visivel (print da Joana).
        self.assertTrue(
            privacy_desired(ON, parked, overlays_active=True))

    def test_tied_to_standings_detection(self) -> None:
        # Logica da Joana: na sessao, standings ainda nao ativo
        # (fora do carro/garagem) = imagem, mesmo com in_garage
        # falso ou piloto ausente da lista.
        garage = self._session(
            application_location=2, in_monitor=True,
            drivers=[types.SimpleNamespace(
                is_player=True, in_garage=False)])
        self.assertTrue(
            privacy_desired(ON, garage, overlays_active=False))
        no_driver = self._session(drivers=[])
        self.assertTrue(
            privacy_desired(ON, no_driver, overlays_active=False))
        # Monitor/garagem explicito vence standings ativo.
        self.assertTrue(
            privacy_desired(ON, garage, overlays_active=True))
        # Fora da sessao/menus/loading: nao aparece, igual aos
        # outros widgets.
        for kw in (
            dict(navigation_state="NAV_MAIN_MENU",
                 application_location=0, session=0),
            dict(navigation_state="NAV_LOADING",
                 application_location=1),
            dict(connected=False),
            dict(is_replay_active=True),
            dict(race_finished=True),
        ):
            self.assertFalse(privacy_desired(
                ON, self._session(**kw), overlays_active=False), kw)
        # Opcao desligada: nunca aparece.
        self.assertFalse(
            privacy_desired(OFF, garage, overlays_active=False))

    def test_screenshot_session_garage_screen_activates(self) -> None:
        # Print exato: sessao, tela Posicoes/Configuracao do carro,
        # tudo ativado, exibicao tela cheia, link :8770. REST com
        # veiculo carregado + inControl=True faz overlays_active
        # vir True; garagem/monitor explicitos tem que vencer.
        screen = self._session(
            application_location=2, in_monitor=True,
            in_control_of_vehicle=True, player_vehicle_loaded=True,
            local_api_available=True,
            drivers=[types.SimpleNamespace(
                is_player=True, in_garage=True, in_pits=True,
                speed_kmh=0.0)],
        )
        self.assertEqual(
            privacy_status_reason(ON, screen, overlays_active=True),
            "active_garage",
        )
        self.assertTrue(privacy_desired(ON, screen, overlays_active=True))
        # Dirigindo na pista: some, mesmo com in_garage preso.
        driving = self._session(
            application_location=3, in_monitor=False,
            in_control_of_vehicle=True,
            drivers=[types.SimpleNamespace(
                is_player=True, in_garage=True, speed_kmh=80.0)],
        )
        self.assertEqual(
            privacy_status_reason(ON, driving, overlays_active=True),
            "driving",
        )
        # Dentro do carro parado na pista, sem garagem: some.
        in_car = self._session(
            application_location=3, in_monitor=False,
            in_control_of_vehicle=True,
            drivers=[types.SimpleNamespace(
                is_player=True, in_garage=False, speed_kmh=0.0)],
        )
        self.assertEqual(
            privacy_status_reason(ON, in_car, overlays_active=True),
            "driving",
        )
        self.assertEqual(
            privacy_status_reason(OFF, screen, overlays_active=True),
            "disabled",
        )
        self.assertEqual(
            privacy_status_reason(
                ON, self._session(connected=False, session=0),
                overlays_active=False),
            "outside_session",
        )

    def test_live_status_chain_editor_server_manager(self) -> None:
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        def read(*parts):
            with open(os.path.join(root, *parts), encoding="utf-8") as h:
                return h.read()
        editor = read("src/widget/url/url_editor.py")
        self.assertIn("status_provider", editor)
        self.assertIn("_refresh_privacy_status", editor)
        self.assertIn("Proteção agora: ATIVA — na garagem", editor)
        self.assertIn("_privacy_status_timer.start(500)", editor)
        server = read("src/widget/url/url_server_widget.py")
        self.assertIn("def privacy_status", server)
        self.assertIn("_privacy_screen_requests += 1", server)
        self.assertIn("privacy_screen_last_age_s", server)
        manager = read("src/ui/overlay_manager.py")
        self.assertIn("def privacy_status", manager)
        self.assertIn("_privacy_status_reason", manager)
        menu = read("src/ui/main_menu_window.py")
        self.assertIn(
            "status_provider=self.overlay_manager.privacy_status", menu)
        runner = read("src/tools/run_sector_flow_lmu.py")
        self.assertIn("Sequencia repetida nao pode congelar", runner)

    def test_runner_notifies_privacy_when_overlays_inactive(self) -> None:
        # Causa de nao mostrar: o fluxo retornava na garagem
        # (widgets inativos) sem avisar o servidor de rede.
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        with open(os.path.join(
                root, "src/tools/run_sector_flow_lmu.py"),
                encoding="utf-8") as handle:
            runner = handle.read()
        branch = runner.split(
            "if not self.overlay_manager._session_allows_overlays",
            1)[1][:600]
        self.assertIn("update_privacy_state(session, False)", branch)
        with open(os.path.join(root, "src/ui/overlay_manager.py"),
                  encoding="utf-8") as handle:
            manager = handle.read()
        self.assertIn("def update_privacy_state", manager)
        self.assertIn("overlays_active=bool(overlays_active)", manager)
        self.assertIn(
            "self.update_privacy_state(session, allowed)", manager)

    def test_privacy_screen_transparent_outside_garage(self) -> None:
        page = privacy_screen_html(False)
        self.assertIn("background:transparent", page)
        self.assertNotIn("/privacy-image", page)
        self.assertIn('content="1"', page)
        protected = privacy_screen_html(True)
        self.assertIn("/privacy-image", protected)

    def test_gate_enters_immediately_exits_after_short_debounce(self) -> None:
        gate = PrivacyGate()
        self.assertTrue(gate.update(True, 0.0))
        # Oscilacao breve nao pisca.
        self.assertTrue(gate.update(False, 1.0))
        self.assertTrue(gate.update(True, 1.1))
        self.assertTrue(gate.poll(1.2))
        # Saida de verdade libera em 0,35 s, sem segurar a imagem.
        self.assertTrue(gate.update(False, 2.0))
        self.assertTrue(gate.poll(2.3))
        self.assertFalse(gate.poll(2.36))
        self.assertFalse(gate.update(False, 3.0))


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

    def test_direct_privacy_screen_route_always_only_image(self) -> None:
        # Link direto da tela de protecao: rota propria, pagina so
        # com a imagem no modo escolhido, dentro ou fora da garagem
        # (nunca setup), e link gerado com IP atual/porta.
        self.assertEqual(PRIVACY_SCREEN_PATH, "/privacy-screen")
        self.assertEqual(
            privacy_url({"port": 8899}, ["192.168.1.87"]),
            "http://192.168.1.87:8899/privacy-screen",
        )
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        with open(os.path.join(root, "src/widget/url/url_server_widget.py"),
                  encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("path == PRIVACY_SCREEN_PATH", source)
        route = source.split("path == PRIVACY_SCREEN_PATH", 1)[1][:500]
        # Fonte fixa no OBS: imagem so protegido; fora, transparente.
        self.assertIn("privacy_screen_html(owner.privacy_protected", route)
        self.assertIn("privacy_display_mode(owner.config)", route)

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
        # Link direto da tela de protecao no grupo, com copiar.
        self.assertIn("Link da tela de proteção:", source)
        self.assertIn("privacy_url(self.config, [host])", source)
        self.assertIn("_copy_privacy_url", source)


if __name__ == "__main__":
    unittest.main()

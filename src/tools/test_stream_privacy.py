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
    privacy_diagnostic_text,
    privacy_session_fields,
    privacy_state_payload,
    PRIVACY_STATE_PATH,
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
        self.assertIn('data-protected="0"', page)
        self.assertIn("display:none", page)
        protected = privacy_screen_html(True)
        self.assertIn("/privacy-image", protected)
        self.assertIn('data-protected="1"', protected)

    def test_page_polls_state_instead_of_meta_refresh(self) -> None:
        # Elo quebrado no OBS: pagina transparente dependia de meta
        # refresh; a fonte pode segurar a pagina velha. Agora a
        # pagina consulta /privacy-state sem cache e troca sozinha.
        for page in (privacy_screen_html(False),
                     privacy_screen_html(True), protection_html()):
            self.assertNotIn('http-equiv="refresh"', page)
            self.assertIn("/privacy-state?ts=", page)
            self.assertIn("cache:'no-store'", page)
            self.assertIn("setInterval(poll,400)", page)
            # Sair da garagem limpa html E body: limpar so o body
            # deixava o html #000 do CSS e o OBS mostrava retangulo
            # preto do tamanho da fonte (print da Joana 2026-12-22).
            self.assertIn(
                "document.documentElement.style.background='transparent'",
                page)
            self.assertIn(
                "document.documentElement.style.background='#000'", page)
        self.assertEqual(PRIVACY_STATE_PATH, "/privacy-state")
        self.assertEqual(
            privacy_state_payload(True, "active_garage", 3),
            {"protected": True, "reason": "active_garage", "version": 3},
        )

    def test_garage_not_outside_session_location_zero(self) -> None:
        # Print/status da Joana: servidor respondendo porta 8776,
        # OBS acessou ha 12s, opcao ligada, ela na sessao/garagem
        # standings sumido, motivo "fora da sessao". mOptionsLocation
        # vale 0 em pausa/garagem e a sessao pode vir 0/9 no monitor.
        for kw in (
            dict(application_location=0),
            dict(application_location=0, session=0),
            dict(application_location=1, session=9),
            dict(application_location=0, session=0,
                 navigation_state=""),
        ):
            garage = self._session(
                in_monitor=True, track_name="Silverstone", **kw)
            self.assertEqual(
                privacy_status_reason(ON, garage, overlays_active=False),
                "active_garage", kw)
        # Menu principal de verdade nao ativa, mesmo com pilotos
        # antigos ainda na lista.
        menu = self._session(
            navigation_state="NAV_MAIN_MENU", application_location=0,
            in_monitor=True)
        self.assertEqual(
            privacy_status_reason(ON, menu, overlays_active=False),
            "outside_session")
        # Sem REST, location 0 e sem garagem explicita: menu.
        menu_no_rest = self._session(
            navigation_state="", application_location=0,
            in_monitor=False,
            drivers=[types.SimpleNamespace(
                is_player=True, in_garage=False)])
        self.assertEqual(
            privacy_status_reason(
                ON, menu_no_rest, overlays_active=False),
            "outside_session")

    def test_full_sequence_driving_standings_gone_garage_image(self):
        # Sequencia dela: dirigindo (standings visivel) -> standings
        # some na garagem -> protecao aparece -> rota serve imagem.
        gate = PrivacyGate()
        driving = self._session(
            application_location=3, in_monitor=False,
            in_control_of_vehicle=True, track_name="Silverstone",
            drivers=[types.SimpleNamespace(
                is_player=True, in_garage=False, speed_kmh=120.0)])
        self.assertFalse(gate.update(
            privacy_desired(ON, driving, overlays_active=True), 0.0))
        self.assertIn("transparent", privacy_screen_html(gate.protected))
        garage = self._session(
            application_location=0, session=0, in_monitor=True,
            in_control_of_vehicle=True, track_name="Silverstone")
        self.assertTrue(gate.update(
            privacy_desired(ON, garage, overlays_active=False), 1.0))
        page = privacy_screen_html(gate.protected, version=1)
        self.assertIn("/privacy-image?v=1", page)
        self.assertIn('data-protected="1"', page)

    def test_diagnostic_text_copyable_without_personal_data(self):
        status = {
            "protected": False, "desired": False,
            "reason": "outside_session", "state_version": 2,
            "hide_setup_enabled": True, "sharing_enabled": True,
            "controller_exists": True, "connected": True,
            "session_type": 1, "navigation_state": "NAV_EVENT",
            "application_location": 0, "in_monitor": True,
            "in_control_of_vehicle": True, "player_in_garage": True,
            "speed_kmh": 0.0, "overlays_active": False,
            "server_listening": True, "listening_port": 8776,
            "configured_port": 8776,
            "route_last_response": "transparente",
            "privacy_screen_requests": 5,
            "privacy_screen_last_age_s": 12,
        }
        text = privacy_diagnostic_text(
            status, "http://192.168.1.87:8776/privacy-screen")
        for part in ("outside_session", "8776", "transparente",
                     "ha 12s", "privacy-screen", "garagem"):
            self.assertIn(part, text)
        fields = privacy_session_fields(self._session(in_monitor=True))
        self.assertTrue(fields["player_in_garage"])
        self.assertTrue(fields["in_monitor"])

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

    def test_widget_source_never_shows_protection_image(self) -> None:
        # Regra da Joana (2026-12-22): fonte de widget (Standings e
        # demais) nunca mostra a imagem de protecao; protegido ou
        # sem dados = transparente, igual aos outros overlays. A
        # imagem so aparece na tela propria /privacy-screen.
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        with open(os.path.join(root, "src/widget/url/url_server_widget.py"),
                  encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotIn("_privacy_frame", source)
        self.assertNotIn("privacy_screen_html(True", source)
        frame = source.split('path.startswith("/frame/")', 1)[1][:1600]
        self.assertIn("if owner.privacy_protected:", frame)
        self.assertIn("_TRANSPARENT_PNG", frame)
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
        route = source.split("path == PRIVACY_SCREEN_PATH", 1)[1][:900]
        # Fonte fixa no OBS: imagem so protegido; fora, transparente.
        self.assertIn("privacy_screen_html(protected", route)
        self.assertIn("PRIVACY_STATE_PATH", source)
        self.assertIn("must-revalidate", source)
        self.assertIn("route_last_response", source)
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
        self.assertIn("Copiar diagnóstico da proteção", source)
        self.assertIn("_copy_privacy_diagnostic", source)


if __name__ == "__main__":
    unittest.main()

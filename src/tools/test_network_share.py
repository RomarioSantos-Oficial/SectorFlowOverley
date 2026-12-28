"""Testes puros do compartilhamento de rede (sem Qt/LMU).

Cobrem a causa do teste da Joana no celular (ERR_CONNECTION_TIMED_OUT
com o compartilhamento DESATIVADO no menu): estado impossivel de
confundir, IP atual detectado na hora, QR local valido e diagnostico
na ordem das causas reais.
"""
from __future__ import annotations

import unittest

from src.widget.url.network_share import (
    DIAGNOSTIC_STEPS,
    dashboard_url,
    detect_network_hosts,
    effective_bind_host,
    parse_network_profiles,
    privacy_status_reason,
    privacy_url,
    publish_on_activation,
    probe_server,
    qr_matrix,
    rank_hosts,
    sharing_enabled,
    sorted_widget_ids,
    widget_url,
    windows_network_profiles,
)


class SharingStateTests(unittest.TestCase):
    def test_disabled_by_default_and_text_false(self) -> None:
        self.assertFalse(sharing_enabled({}))
        self.assertFalse(sharing_enabled({"enabled": False}))
        self.assertFalse(sharing_enabled({"enabled": "false"}))
        self.assertFalse(sharing_enabled({"enabled": "0"}))

    def test_enabled_true_and_text_true(self) -> None:
        self.assertTrue(sharing_enabled({"enabled": True}))
        self.assertTrue(sharing_enabled({"enabled": "true"}))


class HostDetectionTests(unittest.TestCase):
    def test_route_ip_comes_first_over_virtual_adapter(self) -> None:
        hosts = detect_network_hosts(
            route_probe=lambda: "192.168.1.87",
            hostname_addresses=lambda: ["172.28.0.1", "192.168.1.87", "127.0.0.1"],
        )
        self.assertEqual(hosts[0], "192.168.1.87")
        self.assertNotIn("127.0.0.1", hosts)

    def test_lan_ranked_before_virtual_and_public(self) -> None:
        ranked = rank_hosts(["8.8.8.8", "172.28.0.1", "192.168.0.10", "10.0.0.5"])
        self.assertEqual(ranked, ["192.168.0.10", "10.0.0.5", "172.28.0.1", "8.8.8.8"])

    def test_fallback_loopback_when_no_network(self) -> None:
        def boom():
            raise OSError("sem rede")

        self.assertEqual(
            detect_network_hosts(route_probe=boom, hostname_addresses=boom),
            ["127.0.0.1"],
        )

    def test_dashboard_url_uses_current_host_and_port(self) -> None:
        self.assertEqual(
            dashboard_url({"port": 8765}, ["192.168.1.99"]),
            "http://192.168.1.99:8765/",
        )
        self.assertEqual(
            dashboard_url({"port": "lixo"}, ["192.168.1.99"]),
            "http://192.168.1.99:8765/",
        )


class DiagnosticTests(unittest.TestCase):
    def test_order_matches_real_causes(self) -> None:
        joined = " ".join(DIAGNOSTIC_STEPS).lower()
        positions = [
            joined.index("ative o compartilhamento"),
            joined.index("firewall"),
            joined.index("link/qr code desta tela"),
            joined.index("mesma rede"),
            joined.index("isolamento de clientes"),
        ]
        self.assertEqual(positions, sorted(positions))


class QrMatrixTests(unittest.TestCase):
    def test_dashboard_link_qr_structure(self) -> None:
        matrix = qr_matrix("http://192.168.1.87:8765/")
        self.assertEqual(len(matrix), 25)  # versao 2
        self.assertTrue(all(len(row) == 25 for row in matrix))
        # Finders nos tres cantos e modulo escuro fixo.
        self.assertTrue(matrix[0][0] and matrix[0][6] and matrix[6][0])
        self.assertTrue(matrix[0][24] and matrix[24][0])
        self.assertTrue(matrix[25 - 8][8])
        # Formato (M, mascara 0) = 101010000010010, LSB primeiro na copia 1.
        fmt = [matrix[i][8] for i in range(6)]
        self.assertEqual(fmt, [False, True, False, False, True, False])

    def test_longer_link_grows_version(self) -> None:
        self.assertEqual(len(qr_matrix("http://192.168.100.200:8765/")), 29)

    def test_too_long_raises(self) -> None:
        with self.assertRaises(ValueError):
            qr_matrix("x" * 200)


if __name__ == "__main__":
    unittest.main()


class BindAndProbeTests(unittest.TestCase):
    def test_localhost_or_stale_ip_bind_falls_back_to_all_interfaces(self) -> None:
        self.assertEqual(effective_bind_host("127.0.0.1", ["192.168.1.87"]), "0.0.0.0")
        self.assertEqual(effective_bind_host("192.168.1.50", ["192.168.1.87"]), "0.0.0.0")
        self.assertEqual(effective_bind_host("192.168.1.87", ["192.168.1.87"]), "192.168.1.87")
        self.assertEqual(effective_bind_host("", []), "0.0.0.0")

    def test_probe_answers_yes_against_live_server_and_no_when_down(self) -> None:
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = b"ok"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            self.assertTrue(probe_server(port)["ok"])
        finally:
            server.shutdown()
            server.server_close()
        down = probe_server(port, timeout=0.5)
        self.assertFalse(down["ok"])
        self.assertTrue(down["error"])


class NetworkProfileTests(unittest.TestCase):
    def test_parse_and_injected_runner(self) -> None:
        profiles = windows_network_profiles(
            runner=lambda: "Casa|Private\nCafe|Public\nlixo\n"
        )
        self.assertEqual(
            profiles,
            [{"name": "Casa", "category": "Private"},
             {"name": "Cafe", "category": "Public"}],
        )
        self.assertEqual(parse_network_profiles(""), [])


class WidgetLinkAndOrderTests(unittest.TestCase):
    def test_direct_link_uses_current_host_and_configured_port(self) -> None:
        self.assertEqual(
            widget_url({"port": 8899}, "standings", ["192.168.1.87"]),
            "http://192.168.1.87:8899/widget/standings",
        )
        # Porta invalida cai para a padrao, igual ao painel.
        self.assertEqual(
            widget_url({"port": "lixo"}, "delta", ["10.0.0.5"]),
            "http://10.0.0.5:8765/widget/delta",
        )

    def test_privacy_screen_link_uses_current_host_and_configured_port(self) -> None:
        self.assertEqual(
            privacy_url({"port": 8899}, ["192.168.1.87"]),
            "http://192.168.1.87:8899/privacy-screen",
        )
        self.assertEqual(
            privacy_url({"port": "lixo"}, ["10.0.0.5"]),
            "http://10.0.0.5:8765/privacy-screen",
        )

    def test_alphabetical_by_displayed_name_ignoring_case_and_accents(self) -> None:
        labels = {
            "standings": "Standings",
            "map": "Mapa",
            "weather": "Clima",
            "delta": "delta",
            "flags": "Bandeiras",
            "battery": "Bateria",
        }
        self.assertEqual(
            sorted_widget_ids(labels, labels),
            ["flags", "battery", "weather", "delta", "map", "standings"],
        )

    def test_index_page_lists_alphabetical_by_displayed_name(self) -> None:
        from src.widget.url.url_page import index_html

        page = index_html(
            ["standings", "map", "delta"],
            {},
            labels={"standings": "Standings", "map": "Mapa", "delta": "Delta"},
        )
        self.assertLess(page.index("Delta"), page.index("Mapa"))
        self.assertLess(page.index("Mapa"), page.index("Standings"))
        self.assertIn('href="/widget/delta"', page)


class PrivacyEnduranceTests(unittest.TestCase):
    def _session(self, **overrides):
        from types import SimpleNamespace as NS

        values = dict(
            connected=True,
            navigation_state="NAV_EVENT",
            session=10,
            game_phase=5,
            application_location=2,
            in_monitor=True,
            in_control_of_vehicle=False,
            player_vehicle_loaded=True,
            is_replay_active=False,
            race_finished=False,
            track_name="Silverstone",
            drivers=[NS(is_player=True, in_garage=False, speed_kmh=180.0)],
            player=NS(speed_kmh=180.0),
        )
        values.update(overrides)
        return NS(**values)

    def test_watching_teammate_fast_keeps_protection(self) -> None:
        # Endurance: colega pilotando rapido, jogador no monitor.
        reason = privacy_status_reason(
            {"hide_setup_in_garage": True},
            self._session(),
            overlays_active=True,
        )
        self.assertEqual(reason, "active_garage")

    def test_driving_fast_releases_protection(self) -> None:
        reason = privacy_status_reason(
            {"hide_setup_in_garage": True},
            self._session(
                application_location=3,
                in_monitor=False,
                in_control_of_vehicle=True,
            ),
            overlays_active=True,
        )
        self.assertEqual(reason, "driving")


class PublishOnActivationTests(unittest.TestCase):
    def test_activated_widget_enters_sharing_menu(self) -> None:
        self.assertEqual(
            publish_on_activation(["battery"], "driver_panel"),
            ["battery", "driver_panel"],
        )
        self.assertEqual(
            publish_on_activation(["battery", "driver_panel"], "driver_panel"),
            ["battery", "driver_panel"],
        )
        self.assertEqual(publish_on_activation([], "url"), [])

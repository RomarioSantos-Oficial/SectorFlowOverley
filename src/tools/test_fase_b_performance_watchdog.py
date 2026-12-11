"""Fase B: performance, widget desativado sem consumo, vigia e log.

Testes puros (sem Qt): gate estrutural, cache do traco do delta,
politica de atualizacao, politica de religamento e log rotativo.
Onde o comportamento vive num widget Qt, o teste confere no fonte
que o caminho comum passa pelo gate/parada de timers.
"""
from __future__ import annotations

import importlib.util
import logging
import sys
import tempfile
import unittest
from pathlib import Path

from src.ui.error_log import get_error_logger, log_error, log_event
from src.ui.performance import (
    StructuralGate,
    set_stylesheet_if_changed,
    structural_signature,
    weather_should_update,
    widget_should_update,
)
from src.ui.watchdog import RestartPolicy

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# Direto do arquivo: o pacote src.widget.delta importa Qt no __init__.
_pb = _load(
    "delta_personal_best_fase_b", "src/widget/delta/delta_personal_best.py"
)
reference_delta = _pb.reference_delta
reset_trace_cache = _pb.reset_trace_cache
trace_cache_stats = _pb.trace_cache_stats


def source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


class StructuralGateTests(unittest.TestCase):
    def test_common_update_does_not_reapply_style(self) -> None:
        gate = StructuralGate()
        config = {"colors": {"background": "#111"}, "font_size": 16}
        first = structural_signature(800, config, (True, 5))
        self.assertTrue(gate.should_apply(first))
        # Atualizacoes comuns: mesmos estruturais, so valores mudam
        # (valor nao entra na assinatura) -> nao reaplica.
        for _ in range(100):
            same = structural_signature(800, dict(config), (True, 5))
            self.assertFalse(gate.should_apply(same))
        self.assertEqual(gate.applied_count, 1)
        self.assertEqual(gate.skipped_count, 100)

    def test_structural_change_reapplies(self) -> None:
        gate = StructuralGate()
        config = {"colors": {"background": "#111"}}
        self.assertTrue(
            gate.should_apply(structural_signature(800, config, (True,)))
        )
        # Largura (escala), config (cor/tema) e bloco visivel mudam.
        self.assertTrue(
            gate.should_apply(structural_signature(900, config, (True,)))
        )
        changed = {"colors": {"background": "#222"}}
        self.assertTrue(
            gate.should_apply(structural_signature(900, changed, (True,)))
        )
        self.assertTrue(
            gate.should_apply(structural_signature(900, changed, (False,)))
        )
        self.assertEqual(gate.applied_count, 4)

    def test_stylesheet_only_when_semantic_color_changes(self) -> None:
        class FakeLabel:
            def __init__(self) -> None:
                self.css = ""
                self.applies = 0

            def styleSheet(self) -> str:
                return self.css

            def setStyleSheet(self, css: str) -> None:
                self.css = css
                self.applies += 1

        label = FakeLabel()
        for _ in range(50):
            set_stylesheet_if_changed(label, "color: #FFD32A;")
        self.assertEqual(label.applies, 1)
        set_stylesheet_if_changed(label, "color: #EF4444;")
        self.assertEqual(label.applies, 2)

    def test_weather_tyres_battery_gate_metrics(self) -> None:
        for relative in (
            "src/widget/weather/weather_widget.py",
            "src/widget/tyres/tyres_widget.py",
            "src/widget/battery/battery_widget.py",
        ):
            text = source(relative)
            self.assertIn("self._metrics_gate = StructuralGate()", text)
            gate_at = text.index("self._metrics_gate.should_apply(")
            style_at = text.index("self._apply_style(s)", gate_at)
            self.assertLess(gate_at, style_at, relative)


class DeltaTraceCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_trace_cache()

    def trace(self, lap: float = 100.0, points: int = 4000):
        return [
            {
                "distance": index / (points - 1),
                "elapsed_s": lap * index / (points - 1),
            }
            for index in range(points)
        ]

    def test_trace_rebuilt_once_for_many_updates(self) -> None:
        trace = self.trace()
        for step in range(200):
            fraction = step / 200
            delta = reference_delta(trace, fraction, 100.0 * fraction, 100.0)
            self.assertAlmostEqual(delta, 0.0, places=5)
        stats = trace_cache_stats()
        self.assertEqual(stats["rebuilds"], 1)
        self.assertEqual(stats["hits"], 199)

    def test_new_reference_trace_rebuilds(self) -> None:
        reference_delta(self.trace(100.0), 0.5, 50.0, 100.0)
        other = self.trace(90.0)
        delta = reference_delta(other, 0.5, 50.0, 90.0)
        self.assertAlmostEqual(delta, 5.0, places=5)
        self.assertEqual(trace_cache_stats()["rebuilds"], 2)


class DisabledWidgetTests(unittest.TestCase):
    def test_disabled_does_not_update(self) -> None:
        self.assertFalse(widget_should_update(enabled=False))
        self.assertTrue(widget_should_update(enabled=True))

    def test_weather_network_exception(self) -> None:
        # Desativado/oculto localmente, publicado com cliente: atualiza.
        self.assertTrue(
            weather_should_update(
                enabled=False,
                visible=False,
                url_client_active=True,
                edit_mode=True,
            )
        )
        # Desativado sem cliente: nao consome, nem em modo editar.
        self.assertFalse(
            weather_should_update(
                enabled=False,
                visible=False,
                url_client_active=False,
                edit_mode=True,
            )
        )
        # Habilitado oculto (modo editar/auto-ocultacao): atualiza.
        self.assertTrue(
            weather_should_update(
                enabled=True,
                visible=False,
                url_client_active=False,
                edit_mode=False,
            )
        )

    def test_manager_stops_timers_and_gates_updates(self) -> None:
        text = source("src/ui/overlay_manager.py")
        # Desativar para os timers; reativar religa os que estavam ativos.
        self.assertIn("def _set_widget_timers_active(", text)
        self.assertIn("timer.stop()", text)
        self.assertIn("self._set_widget_timers_active(widget, False)", text)
        self.assertIn("self._set_widget_timers_active(widget, True)", text)
        # Atualizacao de sessao exige enabled explicito nos widgets
        # antes so condicionados a visibilidade.
        for widget_id in (
            "tires",
            "damage",
            "fuel_time",
            "lap_timer",
            "relative",
            "delta",
        ):
            self.assertIn(f'self._widget_enabled("{widget_id}")', text)
        # Fonte URL: sem cliente e desativado para timers; com
        # cliente (clima na rede) religa.
        self.assertIn("controller.is_client_active(widget_id)", text)

    def test_isolated_processes_only_for_enabled(self) -> None:
        text = source("src/tools/run_sector_flow_lmu.py")
        self.assertIn("def _sync_isolated_widget_processes(", text)
        self.assertIn("controller.close()", text)
        self.assertIn("def _sync_driver_panel_process(", text)


class WatchdogTests(unittest.TestCase):
    def test_backoff_and_limit(self) -> None:
        policy = RestartPolicy(
            max_restarts=3, window_s=300, base_delay_s=1, max_delay_s=30
        )
        delays = []
        now = 1000.0
        for _ in range(3):
            decision = policy.decide(now=now, started_at=now - 5, exit_code=1)
            self.assertTrue(decision.should_restart)
            self.assertIn("codigo de saida 1", decision.reason)
            delays.append(decision.delay_s)
            now += decision.delay_s + 5
        self.assertEqual(delays, [1.0, 2.0, 4.0])
        decision = policy.decide(now=now, started_at=now - 5, exit_code=1)
        self.assertFalse(decision.should_restart)
        self.assertTrue(decision.give_up)
        self.assertIn("loop", decision.reason)

    def test_stable_process_resets_history(self) -> None:
        policy = RestartPolicy(max_restarts=2, stable_after_s=120)
        policy.decide(now=0, started_at=-5, exit_code=1)
        policy.decide(now=10, started_at=5, exit_code=1)
        # Ficou estavel por muito tempo antes de cair: religa de novo.
        decision = policy.decide(now=1000, started_at=100, exit_code=-9)
        self.assertTrue(decision.should_restart)
        self.assertEqual(decision.attempt, 1)

    def test_watchdog_wired_in_main_loop(self) -> None:
        text = source("src/tools/run_sector_flow_lmu.py")
        self.assertIn("def _check_isolated_watchdog(", text)
        self.assertIn("self._check_isolated_watchdog()", text)
        self.assertIn("log_event(", text)
        for relative in (
            "src/ui/isolated_widget_process.py",
            "src/widget/driver_panel/driver_panel_process.py",
        ):
            controller = source(relative)
            self.assertIn("def is_alive(", controller)
            self.assertIn("def exit_code(", controller)
            self.assertIn("def _spawn(", controller)


class ErrorLogTests(unittest.TestCase):
    def test_rotating_log_writes_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "logs" / "sectorflow.log"
            log_event("vigia: widget isolado 'map' caiu", path=path)
            try:
                raise ValueError("quebrou")
            except ValueError as exc:
                log_error("teste", exc, path=path)
            for handler in get_error_logger(path).handlers:
                handler.flush()
            text = path.read_text(encoding="utf-8")
            self.assertIn("vigia: widget isolado 'map' caiu", text)
            self.assertIn("ValueError: quebrou", text)
            handlers = get_error_logger(path).handlers
            self.assertTrue(
                any(
                    isinstance(h, logging.handlers.RotatingFileHandler)
                    for h in handlers
                )
            )
            # Fecha o arquivo antes de sair do TemporaryDirectory:
            # no Windows arquivo aberto não pode ser apagado e a
            # limpeza do diretório temporário falhava no CI.
            for handler in list(handlers):
                get_error_logger(path).removeHandler(handler)
                handler.close()

    def test_log_failure_never_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "arquivo"
            blocker.write_text("x", encoding="utf-8")
            # Pai e um arquivo: mkdir falha, log vira no-op.
            log_event("nao pode quebrar", path=blocker / "x.log")
            log_error("tambem nao", RuntimeError("x"), path=blocker / "x.log")


if __name__ == "__main__":
    unittest.main()

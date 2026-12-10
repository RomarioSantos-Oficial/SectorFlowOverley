"""Auditoria dos editores do grupo 3 + revalidação pós-merge.

Editores: weather, tyres, battery, damage, fuel_time, lap_timer, map,
radar, flags, driver_panel, url.

Regressões cobertas:

1. Tabelas de cores de ``config_defaults`` == catálogo de fábrica
   (``widgets.json``) == ``*_defaults.json`` (antes o botão de cor
   mostrava/abria em branco ``#FFFFFF`` quando a chave faltava).
2. Auditoria estática: toda chave que um editor grava tem leitor no
   widget/renderer/lógica — exceções justificadas e explícitas.
   Controles mortos corrigidos nesta rodada: limiares de RPM do driver
   (faixa 0-1.20 com valor x100 destruía o limiar), distâncias
   nearby/critical do radar, ``preview_mode`` das flags, contorno por
   diferença de volta do mapa, cor ``panel`` morta do weather,
   ``always_show`` da battery em carro sem híbrido, cores mortas do
   driver (panel/rpm_background/steering_*/rpm_graph).
3. Nenhum ``bool(config.get(...))`` no grupo 3: ``"false"`` em texto
   nunca é lido como ligado.
4. ``lap_timer`` presente no catálogo (widgets/defaults/perfis): fora
   dele, migração não entregava chaves novas, o restaurar podia
   reverter a padrão velho e preset podia falhar.
5. ``update_config`` do lap_timer não muta a config (0.98 -> 1.0
   fazia o widget divergir do valor salvo/editado).

Testes puros (sem Qt): editores analisados via AST; lógica pura
(battery tracker, flags logic) importada direto.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


defaults = _load(
    "group3_config_defaults", "src/widget/base/config_defaults.py"
)

WIDGETS = json.loads(
    (ROOT / "src/config/widgets.json").read_text(encoding="utf-8")
)
FACTORY = WIDGETS["defaults"]

SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")


def _tree(relative: str) -> ast.Module:
    return ast.parse((ROOT / relative).read_text(encoding="utf-8"))


def _string_literals(tree: ast.AST) -> set[str]:
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            body = getattr(node, "body", [])
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                docstrings.add(id(body[0].value))
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    }


def _written_keys(tree: ast.AST) -> set[str]:
    """Chaves gravadas pelo editor (mesmos padrões do grupo 2)."""
    written: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            name = node.func.attr
            args = node.args
            if name in {"_set", "_set_root", "_set_geometry_root"} and args:
                if isinstance(args[0], ast.Constant) and isinstance(
                    args[0].value, str
                ):
                    written.add(args[0].value)
            elif name in {"_set_nested", "_set_geometry_nested"} and len(args) >= 2:
                section, key = args[0], args[1]
                if isinstance(section, ast.Constant):
                    sub = (
                        key.value
                        if isinstance(key, ast.Constant)
                        and isinstance(key.value, str)
                        else "*"
                    )
                    written.add(f"{section.value}.{sub}")
        elif isinstance(node, ast.Tuple) and node.elts:
            first = node.elts[0]
            if (
                isinstance(first, ast.Constant)
                and isinstance(first.value, str)
                and SNAKE.match(first.value)
                and len(node.elts) >= 2
                and isinstance(node.elts[1], ast.Constant)
                and isinstance(node.elts[1].value, str)
                and not SNAKE.match(node.elts[1].value)
            ):
                written.add(first.value)
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if (
                    isinstance(key, ast.Constant)
                    and isinstance(key.value, str)
                    and SNAKE.match(key.value)
                    and isinstance(value, ast.Constant)
                    and isinstance(value.value, str)
                    and not SNAKE.match(value.value)
                ):
                    written.add(key.value)
    return written


COMMON_READERS = [
    "src/ui/overlay_manager.py",
    "src/ui/isolated_widget_process.py",
    "src/widget/base/style.py",
]

EDITORS: dict[str, tuple[str, list[str]]] = {
    "weather": (
        "src/widget/weather/weather_editor.py",
        [
            "src/widget/weather/weather_widget.py",
            "src/widget/weather/weather_layout.py",
        ],
    ),
    "tyres": (
        "src/widget/tyres/tyres_editor.py",
        [
            "src/widget/tyres/tyres_widget.py",
            "src/widget/tyres/tyres_logic.py",
        ],
    ),
    "battery": (
        "src/widget/battery/battery_editor.py",
        [
            "src/widget/battery/battery_widget.py",
            "src/widget/battery/battery_tracker.py",
        ],
    ),
    "damage": (
        "src/widget/damage/damage_editor.py",
        ["src/widget/damage/damage_widget.py"],
    ),
    "fuel_time": (
        "src/widget/fuel_time/fuel_time_editor.py",
        [
            "src/widget/fuel_time/fuel_time_widget.py",
            "src/widget/fuel_time/fuel_time_tracker.py",
        ],
    ),
    "lap_timer": (
        "src/widget/lap_timer/lap_timer_editor.py",
        [
            "src/widget/lap_timer/lap_timer_widget.py",
            "src/widget/lap_timer/lap_timer_tracker.py",
        ],
    ),
    "map": (
        "src/widget/map/map_editor.py",
        [
            "src/widget/map/map_widget.py",
            "src/widget/map/map_builder.py",
            "src/widget/map/map_motion.py",
        ],
    ),
    "radar": (
        "src/widget/radar/radar_editor.py",
        ["src/widget/radar/radar_widget.py"],
    ),
    "flags": (
        "src/widget/flags/flags_editor.py",
        [
            "src/widget/flags/flags_widget.py",
            "src/widget/flags/flags_logic.py",
            "src/widget/flags/flags_renderer.py",
        ],
    ),
    "driver_panel": (
        "src/widget/driver_panel/driver_panel_editor.py",
        [
            "src/widget/driver_panel/driver_panel_widget.py",
            "src/widget/driver_panel/driver_panel_renderer.py",
            "src/widget/driver_panel/driver_panel_process.py",
            "src/widget/driver_panel/graph_logic.py",
        ],
    ),
    "url": (
        "src/widget/url/url_editor.py",
        [
            "src/widget/url/url_server_widget.py",
            "src/widget/url/url_page.py",
            "src/widget/url/network_share.py",
        ],
    ),
}

# Chaves gravadas sem leitor literal direto, com o motivo. A auditoria
# falha se a exceção deixar de ser gravada ou ganhar leitor literal.
EXCEPTIONS: dict[str, dict[str, str]] = {
    "driver_panel": {
        "throttle_line_width": "lido via f-string f'{base}_line_width'",
        "brake_line_width": "lido via f-string f'{base}_line_width'",
        "clutch_line_width": "lido via f-string f'{base}_line_width'",
    },
}


class StaticAuditTests(unittest.TestCase):
    def test_editor_keys_have_readers(self) -> None:
        for widget, (editor, readers) in EDITORS.items():
            with self.subTest(widget=widget):
                written = _written_keys(_tree(editor))
                reader_keys: set[str] = set()
                for relative in readers + COMMON_READERS:
                    reader_keys |= _string_literals(_tree(relative))

                def has_reader(key: str) -> bool:
                    return (
                        key in reader_keys
                        or key.split(".")[-1] in reader_keys
                        or key.split(".")[0] in reader_keys
                    )

                exceptions = EXCEPTIONS.get(widget, {})
                unread = {
                    key
                    for key in written
                    if not has_reader(key) and key not in exceptions
                }
                self.assertEqual(
                    unread,
                    set(),
                    f"{widget}: editor grava chave sem leitor: {sorted(unread)}",
                )
                stale = {
                    key
                    for key in exceptions
                    if key not in written or has_reader(key)
                }
                self.assertEqual(
                    stale,
                    set(),
                    f"{widget}: exceção de auditoria velha: {sorted(stale)}",
                )

    def test_no_bool_config_get_in_group3(self) -> None:
        offenders = []
        files = set()
        for editor, readers in EDITORS.values():
            files.add(editor)
            files.update(readers)
        files.update(
            [
                "src/ui/overlay_manager.py",
                "src/ui/isolated_widget_process.py",
                "src/ui/main_menu_window.py",
            ]
        )
        for relative in sorted(files):
            for node in ast.walk(_tree(relative)):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "bool"
                    and node.args
                    and ".get(" in ast.unparse(node.args[0])
                    and "getattr" not in ast.unparse(node.args[0])
                ):
                    offenders.append(f"{relative}:{node.lineno}")
        self.assertEqual(offenders, [])


COLOR_TABLES = {
    "weather": "WEATHER_COLOR_DEFAULTS",
    "tires": "TYRES_COLOR_DEFAULTS",
    "battery": "BATTERY_COLOR_DEFAULTS",
    "damage": "DAMAGE_COLOR_DEFAULTS",
    "fuel_time": "FUEL_TIME_COLOR_DEFAULTS",
    "lap_timer": "LAP_TIMER_COLOR_DEFAULTS",
    "map": "MAP_COLOR_DEFAULTS",
    "radar": "RADAR_COLOR_DEFAULTS",
    "flags": "FLAGS_COLOR_DEFAULTS",
    "driver_panel": "DRIVER_PANEL_COLOR_DEFAULTS",
}

DEFAULTS_FILES = {
    "weather": "weather_defaults.json",
    "tires": "tyres_defaults.json",
    "battery": "battery_defaults.json",
    "damage": "damage_defaults.json",
    "fuel_time": "fuel_time_defaults.json",
    "lap_timer": "lap_timer_defaults.json",
    "map": "map_defaults.json",
    "radar": "radar_defaults.json",
    # flags_defaults/flags_reference_defaults são legados de
    # instaladores antigos, sem leitor no código atual.
    "flags": "flags_v3_defaults.json",
    "driver_panel": "driver_panel_defaults.json",
    "url": "url_defaults.json",
}


class CatalogSyncTests(unittest.TestCase):
    def test_color_tables_match_factory(self) -> None:
        for widget_id, table_name in COLOR_TABLES.items():
            with self.subTest(widget=widget_id):
                self.assertEqual(
                    getattr(defaults, table_name),
                    FACTORY[widget_id].get("colors", {}),
                )
        self.assertEqual(
            defaults.MAP_CLASS_COLOR_DEFAULTS,
            FACTORY["map"].get("class_colors", {}),
        )

    def test_defaults_files_match_factory(self) -> None:
        for widget_id, filename in DEFAULTS_FILES.items():
            with self.subTest(widget=widget_id):
                data = json.loads(
                    (ROOT / "src/config" / filename).read_text(
                        encoding="utf-8"
                    )
                )
                self.assertEqual(data, FACTORY[widget_id])

    def test_lap_timer_in_catalog_and_profiles(self) -> None:
        self.assertIn("lap_timer", WIDGETS["widgets"])
        self.assertIn("lap_timer", FACTORY)
        for profile in WIDGETS["profiles"].values():
            self.assertIn("lap_timer", profile["widgets"])

    def test_url_publishes_lap_timer_by_default(self) -> None:
        self.assertIn(
            "lap_timer", FACTORY["url"].get("published_widgets", [])
        )


class RegressionTests(unittest.TestCase):
    def test_config_bool_text_false_is_off(self) -> None:
        for value in ("false", "False", "0", "off", "não", ""):
            self.assertFalse(defaults.config_bool(value, True), value)
        for value in ("true", "1", "on", "sim"):
            self.assertTrue(defaults.config_bool(value, False), value)

    def test_driver_rpm_threshold_range_is_percent(self) -> None:
        source = (
            ROOT / "src/widget/driver_panel/driver_panel_editor.py"
        ).read_text(encoding="utf-8")
        self.assertIn("spin.setRange(minimum * 100.0, 120.0)", source)
        self.assertNotIn("spin.setRange(minimum, 1.20)", source)

    def test_dead_controls_removed_or_wired(self) -> None:
        weather_editor = (
            ROOT / "src/widget/weather/weather_editor.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn('"panel":', weather_editor)
        driver_editor = (
            ROOT / "src/widget/driver_panel/driver_panel_editor.py"
        ).read_text(encoding="utf-8")
        for dead in (
            "rpm_background",
            "steering_background",
            "steering_border",
            "rpm_graph",
        ):
            self.assertNotIn(f'("{dead}",', driver_editor)
        radar_widget = (
            ROOT / "src/widget/radar/radar_widget.py"
        ).read_text(encoding="utf-8")
        self.assertIn("nearby_side_distance_m", radar_widget)
        self.assertIn("critical_side_distance_m", radar_widget)
        flags_widget = (
            ROOT / "src/widget/flags/flags_widget.py"
        ).read_text(encoding="utf-8")
        self.assertIn('self.config.get("preview_mode", "yellow")', flags_widget)
        # Pontinhos indicadores removidos de vez: nem a logica pura
        # do mapa nem o editor conhecem as chaves antigas.
        map_motion = (
            ROOT / "src/widget/map/map_motion.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("vehicle_outline_laps_ahead", map_motion)
        self.assertNotIn("vehicle_outline_laps_behind", map_motion)
        self.assertNotIn("lap_indicator", map_motion)

    def test_lap_timer_update_config_does_not_mutate_opacity(self) -> None:
        source = (
            ROOT / "src/widget/lap_timer/lap_timer_widget.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn('self.config["opacity"] = 1.0', source)

    def test_battery_always_show_without_hybrid(self) -> None:
        from src.widget.battery.battery_tracker import BatteryLapTracker

        row = SimpleNamespace(vehicle_class="LMGT3", lap_distance_m=0.0, is_player=True)
        session = SimpleNamespace(
            track_name="Teste",
            session_type="Race",
            current_time_s=10.0,
            track_length_m=5000.0,
            player=SimpleNamespace(),
            player_row=row,
            drivers=[row],
        )
        forced = BatteryLapTracker({"always_show": True})
        self.assertTrue(forced.update(session).available)
        normal = BatteryLapTracker({"always_show": False})
        self.assertFalse(normal.update(session).available)
        text = BatteryLapTracker({"always_show": "false"})
        self.assertFalse(text.update(session).available)

    def test_flags_preview_modes(self) -> None:
        from src.widget.flags.flags_logic import FlagsLogic

        logic = FlagsLogic({})
        self.assertTrue(logic.preview("yellow").yellow.active)
        self.assertTrue(logic.preview("blue").blue.active)
        both = logic.preview("yellow_blue")
        self.assertTrue(both.yellow.active and both.blue.active)


if __name__ == "__main__":
    unittest.main()

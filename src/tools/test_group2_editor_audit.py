"""Auditoria dos editores do grupo 2: Standings, Relative e Delta.

Regressões da auditoria de editores (controles mortos, defaults
divergentes editor x layout/renderer x fábrica, booleanos em texto):

1. Tabela única de defaults (``config_defaults``) == catálogo de
   fábrica (``widgets.json``) == ``*_defaults.json``.
2. Auditoria estática: toda chave que um editor grava tem leitor no
   widget/renderer/lógica correspondente — exceções justificadas e
   explícitas abaixo. Controle novo sem leitor quebra este teste.
3. Nenhum ``bool(config.get(...))`` nos três widgets: ``"false"`` em
   texto não pode virar ligado.
4. Fonte de dados única, faixa real do poll local, piso de opacidade
   do Delta e recálculo da expiração do anúncio de setor.

Testes puros (sem Qt): os editores são analisados via AST.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


defaults = _load(
    "group2_config_defaults", "src/widget/base/config_defaults.py"
)
animation = _load("group2_delta_animation", "src/widget/delta/delta_animation.py")

WIDGETS = json.loads(
    (ROOT / "src/config/widgets.json").read_text(encoding="utf-8")
)
FACTORY = WIDGETS["defaults"]

SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")


def _tree(relative: str) -> ast.Module:
    return ast.parse((ROOT / relative).read_text(encoding="utf-8"))


def _string_literals(tree: ast.AST) -> set[str]:
    """Literais de texto do código, sem docstrings."""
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
    """Chaves que um editor grava, extraídas dos padrões de escrita.

    - ``_set("chave", ...)`` / ``_set_root`` / ``_set_geometry_root``
    - ``_set_nested("secao", "chave", ...)`` -> ``secao.chave``
    - tuplas/dicionários de opções ``("chave", "Rótulo", ...)`` e
      ``{"chave": "Rótulo"}`` (checkboxes, cores, elementos, seções)
    """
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
            elif name == "_choose_section_style_color" and len(args) >= 2:
                if isinstance(args[1], ast.Constant):
                    written.add(f"section_styles.*.{args[1].value}")
            elif name == "_set_column_width":
                written.add("column_widths")
            elif name == "_set_section_style" and len(args) >= 2:
                if isinstance(args[1], ast.Constant):
                    written.add(f"section_styles.*.{args[1].value}")
            elif name == "_set_element":
                written.add("elements")
        elif isinstance(node, ast.Tuple) and node.elts:
            first = node.elts[0]
            if (
                isinstance(first, ast.Constant)
                and first.value in {"position", "size"}
                and len(node.elts) >= 3
                and isinstance(node.elts[1], ast.Constant)
                and node.elts[1].value in {"x", "y", "width", "height"}
            ):
                written.add(f"{first.value}.*")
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


def _method(tree: ast.Module, name: str) -> ast.AST:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"método {name} não encontrado")


def _reader_keys(relative_files: list[str]) -> set[str]:
    keys: set[str] = set()
    for relative in relative_files:
        keys |= _string_literals(_tree(relative))
    # Tabelas de defaults são leitoras (fallback) das chaves que listam.
    keys |= set(defaults.DELTA_ELEMENT_DEFAULTS)
    keys |= set(defaults.DELTA_DEFAULTS)
    keys |= set(defaults.DELTA_COLOR_DEFAULTS)
    keys |= set(defaults.DELTA_SECTION_STYLE_DEFAULTS)
    keys |= set(defaults.STANDINGS_DEFAULTS)
    keys |= set(defaults.RELATIVE_DEFAULTS)
    keys |= set(defaults.STANDINGS_COLOR_DEFAULTS)
    return keys


# Chaves gravadas pelo editor sem leitor direto no widget, com o motivo.
# A auditoria falha se uma exceção deixar de ser gravada ou ganhar
# leitor (exceção velha escondendo controle morto novo).
EXCEPTIONS: dict[str, dict[str, str]] = {
    "delta": {
        "position.*": "geometria aplicada pelo overlay_manager",
        "size.*": "geometria aplicada pelo overlay_manager",
        "font.family": "lido via config['font'] no renderer",
        "header_font.family": "lido via config['header_font'] no renderer",
        "header_labels.*": "lido via labels.get(chave) no renderer",
        "section_styles.*.enabled": "lido via delta_section_style no renderer",
        "section_styles.*.background": "lido via delta_section_style no renderer",
        "section_styles.*.opacity": "lido via delta_section_style no renderer",
        "section_styles.*.border_enabled": "lido via delta_section_style",
        "section_styles.*.border": "lido via delta_section_style no renderer",
        "section_styles.*.border_width": "lido via delta_section_style",
        "section_styles.*.radius": "lido via delta_section_style no renderer",
    },
    "standings": {},
    "relative": {},
}

# Controles do editor do Standings que o Relative NÃO mostra (herança
# com override/ocultação): sem cabeçalho de categoria, sem DELTA, sem
# melhor volta e com a fonte de dados única do Standings.
HIDDEN_IN_RELATIVE = {
    "category_header_height",
    "category_header_font_size",
    "category_header_background",
    "delta_gain",
    "delta_loss",
    "personal_best",
    "enable_local_api",
    "local_poll_interval_seconds",
    "local_api_timeout_seconds",
    "online_enrichment",
    "use_cloud_profiles",
    "online_refresh_seconds",
}


class StaticAuditTests(unittest.TestCase):
    def _audit(self, widget: str, written: set[str], readers: set[str]):
        exceptions = EXCEPTIONS[widget]
        unread = {
            key
            for key in written
            if key not in readers and key not in exceptions
        }
        self.assertEqual(
            unread,
            set(),
            f"{widget}: editor grava chave sem leitor: {sorted(unread)}",
        )
        stale = {
            key
            for key in exceptions
            if key not in written or key in readers
        }
        self.assertEqual(
            stale,
            set(),
            f"{widget}: exceção de auditoria velha: {sorted(stale)}",
        )

    def test_delta_editor_keys_have_readers(self) -> None:
        written = _written_keys(_tree("src/widget/delta/delta_editor.py"))
        readers = _reader_keys(
            [
                "src/widget/delta/delta_renderer.py",
                "src/widget/delta/delta_widget.py",
                "src/widget/delta/delta_layout.py",
                "src/widget/delta/delta_models.py",
                "src/widget/delta/delta_animation.py",
                "src/ui/overlay_manager.py",
            ]
        )
        self._audit("delta", written, readers)

    def test_standings_editor_keys_have_readers(self) -> None:
        written = _written_keys(
            _tree("src/widget/standings/standings_editor.py")
        )
        readers = _reader_keys(
            [
                "src/widget/standings/standings_widget.py",
                "src/widget/standings/standings_logic.py",
                "src/widget/standings/standings_online.py",
                "src/widget/standings/lmu_online_client.py",
                "src/widget/standings/standings_assets.py",
                "src/ui/overlay_manager.py",
            ]
        )
        self._audit("standings", written, readers)

    def test_relative_editor_keys_have_readers(self) -> None:
        standings_editor = _tree("src/widget/standings/standings_editor.py")
        # Relative sobrescreve regras/colunas/fonte; herda dimensões e
        # cores do Standings (com os mortos ocultos via IS_RELATIVE).
        written = _written_keys(_tree("src/widget/relative/relative_editor.py"))
        for method in ("_build_dimensions", "_build_colors"):
            written |= _written_keys(_method(standings_editor, method))
        written -= HIDDEN_IN_RELATIVE
        readers = _reader_keys(
            [
                "src/widget/relative/relative_widget.py",
                "src/widget/standings/standings_widget.py",
                "src/widget/standings/standings_logic.py",
                "src/widget/standings/standings_online.py",
                "src/widget/standings/lmu_online_client.py",
                "src/widget/standings/standings_assets.py",
                "src/ui/overlay_manager.py",
            ]
        )
        self._audit("relative", written, readers)

    def test_no_bool_config_get_in_group2(self) -> None:
        files = [
            "src/widget/delta/delta_editor.py",
            "src/widget/delta/delta_renderer.py",
            "src/widget/delta/delta_widget.py",
            "src/widget/delta/delta_layout.py",
            "src/widget/delta/delta_models.py",
            "src/widget/standings/standings_editor.py",
            "src/widget/standings/standings_widget.py",
            "src/widget/standings/standings_logic.py",
            "src/widget/standings/standings_online.py",
            "src/widget/standings/lmu_online_client.py",
            "src/widget/standings/standings_assets.py",
            "src/widget/relative/relative_editor.py",
            "src/widget/relative/relative_widget.py",
        ]
        offenders = []
        for relative in files:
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


class DefaultsSyncTests(unittest.TestCase):
    def test_delta_element_table_matches_factory_everywhere(self) -> None:
        sections = [WIDGETS["widgets"], WIDGETS["defaults"]]
        sections += [p["widgets"] for p in WIDGETS["profiles"].values()]
        for section in sections:
            elements = section["delta"]["elements"]
            for key, enabled in defaults.DELTA_ELEMENT_DEFAULTS.items():
                self.assertIn(key, elements, key)
                self.assertEqual(
                    elements[key]["enabled"], enabled, key
                )
        # O Split existe no catálogo e nasce ligado em todo lugar.
        self.assertTrue(FACTORY["delta"]["elements"]["split"]["enabled"])
        self.assertTrue(defaults.delta_element_enabled({}, "split"))
        self.assertTrue(defaults.delta_element_enabled(None, "split"))
        self.assertFalse(
            defaults.delta_element_enabled(
                {"split": {"enabled": "false"}}, "split"
            )
        )
        self.assertFalse(defaults.delta_element_enabled({}, "history"))

    def test_delta_defaults_match_factory(self) -> None:
        factory = FACTORY["delta"]
        for key, value in defaults.DELTA_DEFAULTS.items():
            if key == "font_family":
                self.assertEqual(factory["font"]["family"], value)
            else:
                self.assertEqual(factory[key], value, key)
        self.assertEqual(factory["colors"], defaults.DELTA_COLOR_DEFAULTS)
        self.assertEqual(
            factory["section_styles"],
            defaults.DELTA_SECTION_STYLE_DEFAULTS,
        )
        # header_accent no catálogo, com a cor do accent do tema padrão.
        self.assertEqual(factory["colors"]["header_accent"], "#FFD21F")

    def test_standings_relative_defaults_match_factory(self) -> None:
        for name, table in (
            ("standings", defaults.STANDINGS_DEFAULTS),
            ("relative", defaults.RELATIVE_DEFAULTS),
        ):
            for key, value in table.items():
                self.assertEqual(FACTORY[name][key], value, f"{name}.{key}")
            self.assertEqual(
                FACTORY[name]["colors"], defaults.STANDINGS_COLOR_DEFAULTS
            )

    def test_defaults_files_match_widgets_json(self) -> None:
        for filename, name in (
            ("standings_defaults.json", "standings"),
            ("relative_defaults.json", "relative"),
            ("delta_v2_defaults.json", "delta"),
        ):
            data = json.loads(
                (ROOT / "src/config" / filename).read_text(encoding="utf-8")
            )
            self.assertEqual(data, FACTORY[name], filename)
            self.assertEqual(data, WIDGETS["widgets"][name], filename)


class BehaviorTests(unittest.TestCase):
    def test_config_bool_text_false_is_off(self) -> None:
        self.assertFalse(defaults.config_bool("false", True))
        self.assertFalse(defaults.config_bool("0", True))
        self.assertTrue(defaults.config_bool("true"))
        self.assertTrue(defaults.config_bool(None, True))

    def test_local_poll_interval_range_is_real(self) -> None:
        self.assertEqual(defaults.LOCAL_POLL_MIN_SECONDS, 15.0)
        self.assertEqual(defaults.LOCAL_POLL_MAX_SECONDS, 60.0)
        self.assertEqual(
            defaults.local_poll_interval_seconds(
                {"local_poll_interval_seconds": 0.5}
            ),
            15.0,
        )
        self.assertEqual(
            defaults.local_poll_interval_seconds(
                {"local_poll_interval_seconds": 30}
            ),
            30.0,
        )
        self.assertEqual(
            defaults.local_poll_interval_seconds(
                {"local_poll_interval_seconds": 999}
            ),
            60.0,
        )
        self.assertEqual(defaults.local_poll_interval_seconds({}), 15.0)
        editor = (ROOT / "src/widget/standings/standings_editor.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("LOCAL_POLL_MIN_SECONDS", editor)
        self.assertNotIn("setRange(0.5, 15.0)", editor)
        worker = (ROOT / "src/widget/standings/standings_online.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("local_poll_interval_seconds(config)", worker)

    def test_shared_source_config_is_standings(self) -> None:
        standings = {"online_enrichment": False, "local_poll_interval_seconds": 20}
        relative = {"online_enrichment": True, "local_poll_interval_seconds": 15}
        self.assertEqual(
            defaults.shared_source_config(standings, relative), standings
        )
        self.assertEqual(defaults.shared_source_config(None, relative), relative)
        self.assertEqual(defaults.shared_source_config(None, None), {})
        overlay = (ROOT / "src/ui/overlay_manager.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("shared_source_config(standings_config, config)", overlay)

    def test_sector_expiry_recalculates_on_change(self) -> None:
        # Anúncio na tela (expira em 105), tempo muda de 5 para 2:
        # janela nova a partir de agora, como o fastest lap.
        self.assertEqual(
            animation.sector_visible_until(100.0, 105.0, 5.0, 2.0), 102.0
        )
        self.assertEqual(
            animation.sector_visible_until(100.0, 105.0, 5.0, 5.0), 105.0
        )
        self.assertEqual(
            animation.sector_visible_until(100.0, 99.0, 5.0, 2.0), 99.0
        )
        widget = (ROOT / "src/widget/delta/delta_widget.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("_reconfigure_sector_announcement", widget)

    def test_delta_background_mode_and_opacity_floor(self) -> None:
        self.assertEqual(defaults.delta_background_mode({}), "sections")
        self.assertEqual(
            defaults.delta_background_mode({"background_mode": "group"}),
            "group",
        )
        self.assertEqual(
            defaults.delta_background_mode({"background_mode": "x"}),
            "sections",
        )
        # Piso do editor == piso do desenho (base/style.py).
        style_tree = _tree("src/widget/base/style.py")
        floor = None
        for node in ast.walk(style_tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "MIN_PANEL_OPACITY"
                for t in node.targets
            ):
                floor = ast.literal_eval(node.value)
        self.assertEqual(floor, defaults.DELTA_MIN_PANEL_OPACITY)
        editor = (ROOT / "src/widget/delta/delta_editor.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('"background_mode"', editor)
        self.assertIn("DELTA_MIN_PANEL_OPACITY * 100.0", editor)
        self.assertNotIn("header_highlight_text", editor)

    def test_relative_editor_surface(self) -> None:
        editor = (ROOT / "src/widget/relative/relative_editor.py").read_text(
            encoding="utf-8"
        )
        for key in (
            "driver_name_format",
            "position_change_in_class",
        ):
            self.assertIn(key, editor, key)
        self.assertIn("IS_RELATIVE = True", editor)
        standings_editor = (
            ROOT / "src/widget/standings/standings_editor.py"
        ).read_text(encoding="utf-8")
        self.assertIn('"use_cloud_profiles"', standings_editor)
        # Fonte dos dados removida a pedido da Joana. A coluna STS
        # continua existindo (so a legenda dela saiu): opcoes dela
        # presentes nos editores e lidas pelo desenho, com config
        # antiga valendo.
        widget = (ROOT / "src/widget/standings/standings_widget.py").read_text(
            encoding="utf-8"
        )
        for removed in ("show_header_source",):
            self.assertNotIn(removed, editor, removed)
            self.assertNotIn(removed, standings_editor, removed)
            self.assertNotIn(removed, widget, removed)
        for kept in ("show_penalty_column", "detach_penalty_column"):
            self.assertIn(kept, editor, kept)
            self.assertIn(kept, standings_editor, kept)
            self.assertIn(kept, widget, kept)


if __name__ == "__main__":
    unittest.main()

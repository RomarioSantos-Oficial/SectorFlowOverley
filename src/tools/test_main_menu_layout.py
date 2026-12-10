"""Auditoria pura do menu inicial reorganizado (sem Qt).

Garante que a reorganização visual (cabeçalho compacto, barra agrupada
por sentido, cartões uniformes, rodapé de status) não perdeu nenhum
controle nem função, que os grupos existem na ordem combinada, que a
folha de estilo do tema cobre os novos elementos em todos os temas e
que os títulos novos estão traduzidos nos 8 idiomas.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.ui.layout_logic import columns_for_width
from src.ui.theme import build_menu_stylesheet, get_theme, theme_items

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MENU_SOURCE = (
    PROJECT_ROOT / "src" / "ui" / "main_menu_window.py"
).read_text(encoding="utf-8")
ROW_SOURCE = (
    PROJECT_ROOT / "src" / "ui" / "menu_row.py"
).read_text(encoding="utf-8")
LOCALES = ("en", "de", "es", "fr", "it", "ko", "pl", "zh_CN")


class ToolbarGroupsTests(unittest.TestCase):
    def test_groups_exist_in_order(self) -> None:
        positions = [
            MENU_SOURCE.index(f'_toolbar_group(\n            "{title}"')
            if f'_toolbar_group(\n            "{title}"' in MENU_SOURCE
            else MENU_SOURCE.index(f'_toolbar_group("{title}")')
            for title in ("Perfil", "Aparência", "Execução", "Desempenho")
        ]
        self.assertEqual(positions, sorted(positions))

    def test_no_control_lost(self) -> None:
        # Cada controle/função do menu anterior continua presente e
        # ligado ao mesmo comportamento.
        expected = [
            "self.profile_combo",
            "self.add_profile_button",
            "self.rename_profile_button",
            "self.delete_profile_button",
            "self._create_profile",
            "self._rename_profile",
            "self._delete_profile",
            "self._switch_profile",
            "self.theme_combo",
            "self._change_theme",
            "self.language_combo",
            "self._change_language",
            "self.preset_combo",
            "self._apply_preset",
            "self.edit_mode_button",
            "self._set_edit_mode",
            "self.save_layout_button",
            "self.overlay_manager.save_config",
            "self.demo_button",
            "self._toggle_demo",
            "self.performance_combo",
            "self._set_performance_profile",
            "self.fps_combo",
            "self._set_fps_budget",
            "self.content_tabs",
            'tr("Overlays")',
            'tr("Voltas")',
            "Notas da versão",
            "Doações",
            "self.discord_button",
            "self.releases_button",
            "self.connection_label",
            "self.diagnostics_label",
            "F12 alterna o modo de edição",
            "self._toggle_widget",
            "self._open_editor",
        ]
        for marker in expected:
            self.assertIn(marker, MENU_SOURCE, marker)

    def test_cards_uniform_and_aligned(self) -> None:
        self.assertIn("setMinimumHeight(58)", ROW_SOURCE)
        self.assertIn("status_label.setMinimumWidth(88)", ROW_SOURCE)
        self.assertIn("edit_button.setMinimumWidth(88)", ROW_SOURCE)
        self.assertIn('"Ativo"', ROW_SOURCE)
        self.assertIn('"Desativado"', ROW_SOURCE)
        self.assertIn('"Editar"', ROW_SOURCE)


class ResponsiveTests(unittest.TestCase):
    def test_grid_columns_break_without_cutting(self) -> None:
        # Tela cheia/larga: 2 colunas. Janela menor ou escala alta
        # (largura lógica menor): 1 coluna, nada cortado.
        self.assertEqual(columns_for_width(1600), 2)
        self.assertEqual(columns_for_width(1100), 2)
        self.assertEqual(columns_for_width(704), 2)
        self.assertEqual(columns_for_width(700), 1)
        self.assertEqual(columns_for_width(640), 1)
        self.assertEqual(columns_for_width(480), 1)


class MenuStylesheetTests(unittest.TestCase):
    def test_every_theme_styles_the_new_structure(self) -> None:
        for theme_id, _name in theme_items():
            css = build_menu_stylesheet(get_theme(theme_id))
            for selector in (
                "QFrame#headerBox",
                "QFrame#toolbarGroup",
                "QLabel#toolbarGroupTitle",
                "QLabel#toolbarFieldLabel",
                "QFrame#menuRow",
                "QLabel#categoryHeader",
                "QFrame#footerBox",
                "QLabel#diagnosticsLabel",
            ):
                self.assertIn(selector, css, (theme_id, selector))
            # Hover sem deslocar layout: borda do hover continua 1px
            # (a de 2px do QR code é estática e não entra aqui).
            for line in css.splitlines():
                if ":hover" in line:
                    self.assertIn("border: 1px", line, (theme_id, line))


class GroupTitleI18nTests(unittest.TestCase):
    def test_group_titles_translated_in_all_locales(self) -> None:
        for locale in LOCALES:
            data = json.loads(
                (
                    PROJECT_ROOT
                    / "src"
                    / "i18n"
                    / "locales"
                    / f"{locale}.json"
                ).read_text(encoding="utf-8")
            )
            for key in ("Perfil", "Aparência", "Execução", "Desempenho"):
                self.assertIn(key, data, (locale, key))
                self.assertTrue(str(data[key]).strip(), (locale, key))


if __name__ == "__main__":
    unittest.main()

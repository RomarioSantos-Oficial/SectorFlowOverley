"""Auditoria pura do menu inicial reorganizado (sem Qt).

Garante que a reorganização visual não perdeu nenhum controle nem
função, que os grupos existem na ordem combinada, que a rolagem do
miolo é única (grupos e cartões juntos) com cabeçalho fixo no topo
e rodapé fixo embaixo, fora dela, que o visual é
achatado (sem caixa dentro de caixa), que a grade é 4/3/2/1 colunas
conforme a largura, que as abas seguem o padrão do modo edição e que
os títulos estão traduzidos nos 8 idiomas.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.ui.layout_logic import columns_for_width
from src.ui.theme import build_menu_stylesheet, get_theme, theme_items
from src.ui.widget_registry import WIDGET_DEFINITIONS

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
            "F11 alterna o modo de edição",
            "self._toggle_widget",
            "self._open_editor",
        ]
        for marker in expected:
            self.assertIn(marker, MENU_SOURCE, marker)

    def test_cards_uniform_and_aligned(self) -> None:
        # Cartão compacto de duas linhas (nome+toggle / estado+Editar)
        # para caber 4 por fileira sem apertar nenhum elemento.
        self.assertIn("setMinimumHeight(84)", ROW_SOURCE)
        self.assertIn("edit_button.setMinimumWidth(72)", ROW_SOURCE)
        self.assertIn('"rowEditButton"', ROW_SOURCE)
        self.assertIn('"Ativo"', ROW_SOURCE)
        self.assertIn('"Desativado"', ROW_SOURCE)
        self.assertIn('"Editar"', ROW_SOURCE)


class SingleScrollTests(unittest.TestCase):
    def test_one_scroll_for_the_middle_only(self) -> None:
        # Uma única QScrollArea no menu, só para o miolo: grupos
        # (Perfil/Aparência/Execução/Desempenho) e abas/grade rolam
        # juntos; a grade não tem rolagem própria.
        self.assertEqual(MENU_SOURCE.count("QScrollArea()"), 1)
        self.assertIn('page_scroll.setObjectName("menuPageScroll")', MENU_SOURCE)
        self.assertNotIn("_grid_scroll", MENU_SOURCE)
        order = [
            MENU_SOURCE.index("page_layout.addWidget(self._build_toolbar())"),
            MENU_SOURCE.index("page_layout.addWidget(self.content_tabs)"),
            MENU_SOURCE.index("page_scroll.setWidget(page)"),
        ]
        self.assertEqual(order, sorted(order))

    def test_header_fixed_outside_scroll(self) -> None:
        # Cabeçalho (logo, nome, subtítulo, Versão/Notas,
        # Apoie/Doações) fora da área de rolagem: fixo no topo do
        # layout raiz, antes da rolagem, sempre visível.
        self.assertNotIn(
            "page_layout.addWidget(self._build_header())", MENU_SOURCE
        )
        self.assertLess(
            MENU_SOURCE.index("root.addWidget(self._menu_header, 0)"),
            MENU_SOURCE.index("root.addWidget(page_scroll, 1)"),
        )
        # Altura fixa e referência explícita: não pode voltar para
        # dentro da página rolável nem encolher com o miolo.
        self.assertIn("self._menu_header = self._build_header()", MENU_SOURCE)
        self.assertIn('setProperty("menuRegion", "header")', MENU_SOURCE)
        for marker in (
            '"headerLogo"',
            '"mainTitle"',
            '"subtitle"',
            "self.version_label",
            '"updateNotesButton"',
            '"donationLabel"',
            '"donationButton"',
        ):
            self.assertIn(marker, MENU_SOURCE, marker)

    def test_footer_fixed_outside_scroll(self) -> None:
        # Rodapé (LMU, Discord/Atualizações, F11) fora
        # da área de rolagem: fixo embaixo no layout raiz, depois da
        # rolagem, sempre visível e sem rolar junto.
        self.assertNotIn(
            "page_layout.addWidget(self._build_footer())", MENU_SOURCE
        )
        self.assertLess(
            MENU_SOURCE.index("root.addWidget(page_scroll, 1)"),
            MENU_SOURCE.index("root.addWidget(self._menu_footer, 0)"),
        )
        self.assertIn("self._menu_footer = self._build_footer()", MENU_SOURCE)
        self.assertIn('setProperty("menuRegion", "footer")', MENU_SOURCE)
        # Os dois com altura fixa (stretch 0 no raiz, miolo stretch 1).
        self.assertEqual(
            MENU_SOURCE.count("QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed"),
            2,
        )


    def test_footer_without_telemetry_and_f11_on_right(self) -> None:
        self.assertNotIn("diagnostics_label", MENU_SOURCE)
        self.assertNotIn("quadros", MENU_SOURCE)
        footer = MENU_SOURCE[MENU_SOURCE.index("def _build_footer"):]
        order = [
            footer.index("layout.addWidget(self.connection_label)"),
            footer.index("layout.addStretch(1)"),
            footer.index("layout.addWidget(self.discord_button)"),
            footer.index("layout.addWidget(self.releases_button)"),
            footer.index("layout.addWidget(shortcut_label)"),
        ]
        self.assertEqual(order, sorted(order))
        self.assertIn('tr("F11 alterna o modo de edição")', MENU_SOURCE)

    def test_update_check_only_on_open(self) -> None:
        self.assertNotIn("_UPDATE_CHECK_INTERVAL_S", MENU_SOURCE)
        self.assertNotIn("_update_repeat_timer", MENU_SOURCE)
        self.assertEqual(MENU_SOURCE.count("self._check_update_async()"), 1)


class ResponsiveTests(unittest.TestCase):
    def test_grid_columns_break_without_cutting(self) -> None:
        # Larga: 4 colunas. Estreitando (janela menor/escala alta):
        # 3, 2 e 1, sempre com o cartão acima da largura mínima.
        self.assertEqual(columns_for_width(1600), 4)
        self.assertEqual(columns_for_width(1088), 4)
        self.assertEqual(columns_for_width(958), 4)
        self.assertEqual(columns_for_width(957), 3)
        self.assertEqual(columns_for_width(716), 3)
        self.assertEqual(columns_for_width(715), 2)
        self.assertEqual(columns_for_width(608), 2)
        self.assertEqual(columns_for_width(474), 2)
        self.assertEqual(columns_for_width(473), 1)
        self.assertEqual(columns_for_width(320), 1)

    def test_corrida_seven_cards_four_plus_three(self) -> None:
        corrida = [d for d in WIDGET_DEFINITIONS if d.category == "Corrida"]
        self.assertEqual(len(corrida), 7)
        columns = columns_for_width(1088)
        self.assertEqual(columns, 4)
        self.assertEqual(len(corrida) - columns, 3)


class MenuStylesheetTests(unittest.TestCase):
    def test_every_theme_styles_the_new_structure(self) -> None:
        for theme_id, _name in theme_items():
            css = build_menu_stylesheet(get_theme(theme_id))
            for selector in (
                "QFrame#headerBox",
                "QFrame#toolbarBox",
                "QFrame#toolbarGroup",
                "QLabel#toolbarGroupTitle",
                "QLabel#toolbarFieldLabel",
                "QFrame#menuRow",
                "QLabel#categoryHeader",
                "QFrame#footerBox",
                "QLabel#diagnosticsLabel",
                "QPushButton#rowEditButton",
                "QTabWidget::pane",
                "QTabBar::tab",
                "QTabBar::tab:selected",
            ):
                self.assertIn(selector, css, (theme_id, selector))
            # Achatado, sem caixa dentro de caixa: painéis e grupos
            # transparentes, rótulos transparentes, aba sem painel.
            self.assertIn("QLabel { background: transparent; }", css)
            for selector in (
                "QFrame#headerBox",
                "QFrame#toolbarBox",
                "QFrame#toolbarGroup",
                "QFrame#headerInfoBox",
            ):
                line = next(
                    ln for ln in css.splitlines()
                    if ln.strip().startswith(selector + " ")
                )
                self.assertIn("background: transparent", line, (theme_id, line))
            pane = next(
                ln for ln in css.splitlines()
                if "QTabWidget::pane" in ln
            )
            self.assertIn("border: none", pane, (theme_id, pane))
            self.assertIn("background: transparent", pane, (theme_id, pane))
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

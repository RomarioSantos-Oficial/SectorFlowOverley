"""Regressão: trocar o tema no menu tem que recolorir na hora.

Cenário real (Windows, config antiga): as cores genéricas salvas diferem
dos ``defaults`` salvos antes dos temas existirem. No modo conservador
(linha de base), nenhuma chave mudava e a troca de tema parecia quebrada.
A escolha explícita do usuário deve recolorir as chaves genéricas
(``COLOR_KEY_TOKENS``) de todos os widgets, preservando cores semânticas,
geometria e opções; e a migração deve atualizar os defaults salvos sem
apagar perfil/geometria/personalizações.
"""

from __future__ import annotations

import copy
import unittest

from src.ui.config_migration import (
    CURRENT_DEFAULTS_MIGRATION_VERSION,
    MIGRATION_MARKER,
    migrate_saved_config,
)
from src.ui.theme import (
    COLOR_KEY_TOKENS,
    apply_theme_to_widget_config,
    apply_theme_to_widgets,
    build_editor_stylesheet,
    build_menu_stylesheet,
    get_theme,
)

# Cores semânticas: fora de COLOR_KEY_TOKENS de propósito, nunca recolorem.
SEMANTIC_COLORS = {
    "tyre_hot": "#C62828",
    "brake_hot": "#FF5722",
    "track_temp": "#FFAA00",
    "yellow_bg": "#FFEA00",
    "player_background": "#B51B69",
    "wet_background": "#0C274A",
}


def old_saved_widgets() -> dict:
    """Widgets como numa config antiga: genéricas != defaults salvos."""
    return {
        "delta": {
            "enabled": True,
            "position": {"x": 0.42, "y": 0.08},
            "size": {"width": 0.20, "height": 0.12},
            "opacity": 0.9,
            "font_name": "Arial",
            "border_radius": 4,
            "max_delta_seconds": 5,
            "colors": {
                "background": "#101820",
                "panel": "#1B2430",
                "border": "#33404F",
                "text": "#EEEEEE",
                "muted": "#99A3AD",
                "accent": "#123456",
                "gain": "#2E7D32",
                "loss": "#B71C1C",
                **SEMANTIC_COLORS,
            },
        },
        "tires": {
            "enabled": False,
            "position": {"x": 0.02, "y": 0.70},
            "size": {"width": 0.15, "height": 0.25},
            "colors": {
                "background": "#141414",
                "text": "#FAFAFA",
                "accent": "#654321",
                **SEMANTIC_COLORS,
            },
        },
    }


def old_saved_defaults() -> dict:
    """Defaults de antes dos temas (a linha de base que bloqueava tudo)."""
    return {
        "delta": {
            "colors": {
                "background": "#090D12",
                "panel": "#12171D",
                "border": "#26303A",
                "text": "#F4F6F8",
                "muted": "#A7B0BA",
                "accent": "#8B4DFF",
                "gain": "#55D98A",
                "loss": "#FF5E6B",
            }
        },
        "tires": {
            "colors": {
                "background": "#090D12",
                "text": "#F4F6F8",
                "accent": "#43BDCA",
            }
        },
    }


class ExplicitThemeApplyTests(unittest.TestCase):
    def test_semantic_colors_are_outside_generic_mapping(self) -> None:
        for key in SEMANTIC_COLORS:
            self.assertNotIn(key, COLOR_KEY_TOKENS)

    def test_conservative_mode_reproduces_old_bug(self) -> None:
        # Sem explicit, cores diferentes da linha de base não mudam:
        # era exatamente o comportamento que a usuária via como bug.
        widgets = old_saved_widgets()
        themed, _ = apply_theme_to_widgets(
            widgets, get_theme("broadcast"), baselines=old_saved_defaults()
        )
        self.assertEqual(themed["delta"]["colors"]["background"], "#101820")
        self.assertEqual(themed["delta"]["colors"]["accent"], "#123456")

    def test_explicit_choice_recolors_generic_keys_despite_baseline(
        self,
    ) -> None:
        widgets = old_saved_widgets()
        original = copy.deepcopy(widgets)
        theme = get_theme("broadcast")
        themed, new_baseline = apply_theme_to_widgets(
            widgets,
            theme,
            baselines=old_saved_defaults(),
            explicit=True,
        )
        tokens = theme["colors"]
        for widget_id in ("delta", "tires"):
            colors = themed[widget_id]["colors"]
            for key, token in COLOR_KEY_TOKENS.items():
                if key in original[widget_id]["colors"]:
                    self.assertEqual(
                        colors[key],
                        tokens[token],
                        f"{widget_id}.colors.{key}",
                    )
            # Semânticas intactas.
            for key, value in SEMANTIC_COLORS.items():
                self.assertEqual(colors[key], value)
        # Fonte/raio do tema também aplicam na escolha explícita.
        self.assertEqual(themed["delta"]["font_name"], theme["font_family"])
        self.assertEqual(
            themed["delta"]["border_radius"], theme["border_radius"]
        )
        # Geometria e opções intactas; original não alterado.
        for key in ("position", "size", "opacity", "max_delta_seconds"):
            self.assertEqual(themed["delta"][key], original["delta"][key])
        self.assertEqual(themed["tires"]["enabled"], False)
        self.assertEqual(widgets, original)
        # Nova linha de base = resultado aplicado.
        self.assertEqual(new_baseline, themed)

    def test_explicit_choice_overrides_manual_generic_customization(
        self,
    ) -> None:
        config = old_saved_widgets()["delta"]
        themed = apply_theme_to_widget_config(
            config,
            get_theme("alto_contraste"),
            baseline=old_saved_defaults()["delta"],
            user_overrides={"colors.accent", "colors.text", "font_name"},
            explicit=True,
        )
        self.assertEqual(themed["colors"]["accent"], "#FFD21F")
        self.assertEqual(themed["colors"]["text"], "#FFFFFF")
        self.assertEqual(themed["font_name"], "Segoe UI")

    def test_explicit_switch_back_and_forth_keeps_recoloring(self) -> None:
        widgets = old_saved_widgets()
        themed, baseline = apply_theme_to_widgets(
            widgets,
            get_theme("broadcast"),
            baselines=old_saved_defaults(),
            explicit=True,
        )
        # Personalização manual depois da troca...
        themed["delta"]["colors"]["accent"] = "#00FF00"
        # ...é substituída na próxima escolha explícita de tema.
        rethemed, _ = apply_theme_to_widgets(
            themed,
            get_theme("minimalista"),
            baselines=baseline,
            explicit=True,
        )
        self.assertEqual(
            rethemed["delta"]["colors"]["accent"],
            get_theme("minimalista")["colors"]["accent"],
        )
        self.assertEqual(
            rethemed["delta"]["colors"]["background"],
            get_theme("minimalista")["colors"]["background"],
        )

    def test_menu_and_editor_stylesheets_follow_theme_tokens(self) -> None:
        broadcast = get_theme("broadcast")
        menu = build_menu_stylesheet(broadcast)
        editor = build_editor_stylesheet(broadcast)
        for stylesheet in (menu, editor):
            self.assertIn(broadcast["colors"]["accent"], stylesheet)
            self.assertIn(broadcast["colors"]["background"], stylesheet)
            self.assertIn(broadcast["colors"]["panel"], stylesheet)
            # Nada do Alto contraste fixo vazando para outro tema.
            self.assertNotIn("#FFD21F", stylesheet)
        self.assertNotEqual(
            build_menu_stylesheet(get_theme("alto_contraste")), menu
        )
        # Tema defeituoso não deixa a janela sem estilo.
        self.assertIn("#000000", build_menu_stylesheet(None))
        self.assertIn("#000000", build_editor_stylesheet({"colors": {}}))


def factory_config() -> dict:
    return {
        "version": 22,
        "theme": "alto_contraste",
        "widgets": {
            "delta": {
                "enabled": True,
                "position": {"x": 0.5, "y": 0.05},
                "size": {"width": 0.2, "height": 0.1},
                "new_option": "novo",
                "colors": {
                    "background": "#000000",
                    "accent": "#FFD21F",
                    "new_color": "#ABCDEF",
                },
            },
            "radar": {"enabled": False, "colors": {"background": "#000000"}},
        },
        "defaults": {
            "delta": {
                "enabled": True,
                "position": {"x": 0.5, "y": 0.05},
                "size": {"width": 0.2, "height": 0.1},
                "new_option": "novo",
                "colors": {
                    "background": "#000000",
                    "accent": "#FFD21F",
                    "new_color": "#ABCDEF",
                },
            },
            "radar": {"enabled": False, "colors": {"background": "#000000"}},
        },
        "profiles": {
            "standard": {"name": "Padrão", "mode": "standard", "widgets": {}}
        },
        "active_profile": "standard",
    }


def old_saved_config() -> dict:
    widgets = old_saved_widgets()
    return {
        "version": 9,
        "theme": "sectorflow_dark",
        "theme_baseline": old_saved_defaults(),
        "widgets": widgets,
        "defaults": old_saved_defaults(),
        "profiles": {
            "standard": {
                "name": "Padrão",
                "mode": "standard",
                "widgets": copy.deepcopy(widgets),
            },
            "meu_perfil": {
                "name": "Meu perfil",
                "mode": "engineer",
                "widgets": copy.deepcopy(widgets),
            },
        },
        "active_profile": "meu_perfil",
    }


class ConfigMigrationTests(unittest.TestCase):
    def test_migration_updates_defaults_preserving_user_data(self) -> None:
        data = old_saved_config()
        factory = factory_config()
        self.assertTrue(migrate_saved_config(data, factory))

        # Defaults salvos antigos viram os defaults atuais da fábrica
        # (entrada de widget desconhecido da fábrica é mantida).
        for widget_id, factory_default in factory["defaults"].items():
            self.assertEqual(data["defaults"][widget_id], factory_default)
        self.assertIn("tires", data["defaults"])
        # Perfil ativo, nomes e modos intactos.
        self.assertEqual(data["active_profile"], "meu_perfil")
        self.assertEqual(data["profiles"]["meu_perfil"]["name"], "Meu perfil")
        self.assertEqual(data["profiles"]["meu_perfil"]["mode"], "engineer")
        self.assertEqual(data["theme"], "sectorflow_dark")
        # Geometria, opções e personalizações (inclusive cor) intactas:
        # migrar não recolore; quem recolore é a escolha explícita.
        delta = data["widgets"]["delta"]
        self.assertEqual(delta["position"], {"x": 0.42, "y": 0.08})
        self.assertEqual(delta["size"], {"width": 0.20, "height": 0.12})
        self.assertEqual(delta["opacity"], 0.9)
        self.assertEqual(delta["colors"]["accent"], "#123456")
        self.assertEqual(delta["colors"]["tyre_hot"], "#C62828")
        profile_delta = data["profiles"]["meu_perfil"]["widgets"]["delta"]
        self.assertEqual(profile_delta["position"], {"x": 0.42, "y": 0.08})
        self.assertEqual(profile_delta["colors"]["accent"], "#123456")
        # Chaves/widgets novos da fábrica chegam a widgets e perfis.
        self.assertEqual(delta["new_option"], "novo")
        self.assertEqual(delta["colors"]["new_color"], "#ABCDEF")
        self.assertEqual(profile_delta["new_option"], "novo")
        self.assertIn("radar", data["widgets"])
        self.assertIn("radar", data["profiles"]["meu_perfil"]["widgets"])
        # Linha de base velha descartada e marcador gravado.
        self.assertNotIn("theme_baseline", data)
        self.assertEqual(
            data[MIGRATION_MARKER], CURRENT_DEFAULTS_MIGRATION_VERSION
        )

    def test_migration_is_idempotent(self) -> None:
        data = old_saved_config()
        factory = factory_config()
        self.assertTrue(migrate_saved_config(data, factory))
        migrated_once = copy.deepcopy(data)
        self.assertFalse(migrate_saved_config(data, factory))
        self.assertEqual(data, migrated_once)

    def test_migration_after_explicit_theme_keeps_baseline(self) -> None:
        # Depois da primeira migração, a linha de base nova (da escolha
        # explícita) não é descartada nas aberturas seguintes.
        data = old_saved_config()
        factory = factory_config()
        migrate_saved_config(data, factory)
        data["theme_baseline"] = {"delta": {"colors": {"accent": "#FFD21F"}}}
        migrate_saved_config(data, factory)
        self.assertIn("theme_baseline", data)

    def test_migration_is_defensive(self) -> None:
        factory = factory_config()
        # Entradas que não são dict não quebram nem são tocadas.
        self.assertFalse(migrate_saved_config(None, factory))
        self.assertFalse(migrate_saved_config("lixo", factory))
        self.assertFalse(migrate_saved_config({}, None))
        self.assertFalse(migrate_saved_config({}, {}))
        # Seções corrompidas são repovoadas a partir da fábrica.
        data = {
            "widgets": "corrompido",
            "defaults": [1, 2, 3],
            "profiles": "corrompido",
            "active_profile": "standard",
        }
        self.assertTrue(migrate_saved_config(data, factory))
        self.assertEqual(data["defaults"], factory["defaults"])
        self.assertEqual(
            data["widgets"]["delta"]["colors"]["accent"], "#FFD21F"
        )
        self.assertEqual(data["profiles"], {})
        # Widget individual corrompido nasce do padrão; os demais ficam.
        data = old_saved_config()
        data["widgets"]["delta"] = "corrompido"
        self.assertTrue(migrate_saved_config(data, factory))
        self.assertEqual(
            data["widgets"]["delta"]["colors"]["accent"], "#FFD21F"
        )
        self.assertEqual(data["widgets"]["tires"]["colors"]["accent"], "#654321")


if __name__ == "__main__":
    unittest.main()


class EditorThemeStylesheetTests(unittest.TestCase):
    """Todos os editores seguem o tema escolhido.

    Regressao do print da Joana: menu em Broadcast (azul escuro) e o
    editor de Compartilhamento de rede preto com amarelo. A config do
    URL nao tem cores nem tema, a folha base do editor nascia no Alto
    contraste e, com seletores mais especificos, vencia a folha do
    tema empilhada depois. A folha do tema agora e completa, escopada
    em ``QDialog#sectorflowEditor`` e substitui a base.
    """

    def test_every_theme_editor_stylesheet_is_complete_and_scoped(self) -> None:
        for theme_id in (
            "alto_contraste", "broadcast", "sectorflow_dark", "minimalista"
        ):
            theme = get_theme(theme_id)
            css = build_editor_stylesheet(theme)
            for token in ("background", "panel", "border", "text",
                          "muted", "accent", "success"):
                self.assertIn(theme["colors"][token], css, (theme_id, token))
            # Completa: mesmas regras da base, incluindo rotulos de
            # secao/nota e slider, para substituir a base sem perder
            # nada nem deixar cor do tema anterior.
            for selector in ("QLabel#sectionTitle", "QLabel#mutedNote",
                             "QGroupBox::title", "QTabBar::tab:selected",
                             "QCheckBox::indicator:checked",
                             "QSlider::handle:horizontal",
                             "QScrollBar::handle:vertical"):
                self.assertIn(selector, css, (theme_id, selector))
            # Todo seletor escopado no editor: especificidade igual a
            # da base, entao a folha do tema vence em qualquer config.
            for line in css.splitlines():
                line = line.strip()
                if "{" in line:
                    selector = line.split("{")[0].strip()
                    for part in selector.split(","):
                        self.assertTrue(
                            part.strip().startswith(
                                "QDialog#sectorflowEditor"
                            ),
                            (theme_id, part),
                        )

    def test_broadcast_editor_has_no_alto_contraste_leak(self) -> None:
        css = build_editor_stylesheet(get_theme("broadcast"))
        # Preto/amarelo do Alto contraste nao vazam para o Broadcast.
        self.assertNotIn("#000000", css)
        self.assertNotIn("#FFD21F", css)
        self.assertIn("#0A101C", css)
        self.assertIn("#00C2FF", css)

    def test_all_editors_apply_shared_editor_style(self) -> None:
        # Auditoria: nenhum editor com estilo fixo proprio; todos
        # montam a base compartilhada (que o menu substitui pela folha
        # do tema escolhido) ou herdam de um editor que monta.
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]
        editors = sorted(root.glob("src/widget/*/*_editor.py"))
        self.assertGreaterEqual(len(editors), 13)
        for path in editors:
            text = path.read_text(encoding="utf-8")
            self.assertTrue(
                "apply_editor_style" in text
                or "StandingsEditor" in text,
                path.name,
            )
            # Sem cor fixa de chrome do editor (preto/amarelo etc.):
            # hex so pode aparecer como padrao de cor semantica do
            # widget (botao de cor), nunca em stylesheet do dialogo.
            self.assertNotIn("setStyleSheet", text.replace(
                "button.setStyleSheet", ""
            ), path.name)

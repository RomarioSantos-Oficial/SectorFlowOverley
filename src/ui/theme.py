"""Catálogo central de temas visuais do SectorFlow.

Módulo puro (sem Qt): carrega ``src/config/themes.json``, valida os tokens,
resolve o tema escolhido pelo usuário (com fallback para o tema padrão,
Alto contraste) e aplica os tokens sobre dicionários de configuração de
widget sem apagar personalizações explícitas do usuário.

Regra de personalização: ao aplicar um tema, só são alteradas as chaves
genéricas conhecidas (ver ``COLOR_KEY_TOKENS``) e, quando uma linha de base
(``baseline``) é informada, somente as chaves cujo valor atual ainda é igual
ao da linha de base — ou seja, que o usuário não alterou manualmente desde
a última aplicação de tema. Chaves listadas em ``user_overrides`` nunca são
alteradas. Cores semânticas específicas de cada widget (bandeiras, compostos
e temperaturas de pneu/freio, badges, cores de mapa etc.) não fazem parte do
mapeamento e permanecem intactas em qualquer tema.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterable, Mapping

DEFAULT_THEME_ID = "alto_contraste"

_CATALOG_PATH = Path(__file__).resolve().parents[1] / "config" / "themes.json"
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")

REQUIRED_COLOR_TOKENS = (
    "background",
    "panel",
    "border",
    "text",
    "muted",
    "accent",
    "success",
    "warning",
    "danger",
    "class_hypercar",
    "class_lmp2",
    "class_gt3",
)

# Chave genérica de cor nos widgets -> token do tema. Somente chaves com
# significado visual genérico entram aqui; cores semânticas de cada widget
# ficam fora de propósito (ver docstring do módulo e docs/THEMES.md).
COLOR_KEY_TOKENS: dict[str, str] = {
    # Fundo
    "background": "background",
    "header_background": "background",
    "legend_background": "background",
    "fastest_panel": "background",
    "graph_background": "background",
    "pedals_background": "background",
    "rpm_background": "background",
    "steering_background": "background",
    "map_background": "background",
    # Painel / superfícies
    "panel": "panel",
    "alternate_row_background": "panel",
    "category_header_background": "panel",
    "row_background": "panel",
    "header_cell_background": "panel",
    "bar_background": "panel",
    "pedal_track": "panel",
    "rpm_value_background": "panel",
    "wheel": "panel",
    # Bordas e separadores
    "border": "border",
    "panel_border": "border",
    "grid": "border",
    "header_separator": "border",
    "column_separator": "border",
    "row_separator": "border",
    "gauge_border": "border",
    "tyre_border": "border",
    "graph_border": "border",
    "pedals_border": "border",
    "rpm_border": "border",
    "rpm_value_border": "border",
    "steering_border": "border",
    "radar_lane": "border",
    # Texto
    "text": "text",
    "title": "text",
    "header_value": "text",
    "header_highlight_text": "text",
    "brand_text": "text",
    "forecast_text": "text",
    "air_temp": "text",
    "current": "text",
    "last_lap": "text",
    "speed": "text",
    "same_lap": "text",
    "radar_player": "text",
    "start_line": "text",
    "vehicle_text": "text",
    "vehicle_text_player": "text",
    "vehicle_outline_player": "text",
    # Texto secundário / neutro
    "muted": "muted",
    "header_label": "muted",
    "gauge_terminal": "muted",
    "graph_reference": "muted",
    "neutral": "muted",
    "sector_neutral": "muted",
    "in_pit": "muted",
    "outline": "muted",
    "vehicle_in_pit": "muted",
    "mode_idle": "muted",
    # Destaque
    "accent": "accent",
    "edit_border": "accent",
    "header_accent": "accent",
    "header_line": "accent",
    "player_accent": "accent",
    "current_accent": "accent",
    "vehicle_player": "accent",
    "vehicle_player_marker": "accent",
    "bar_center": "accent",
    "predicted": "accent",
    "best": "accent",
    "fastest": "accent",
    "best_lap": "accent",
    "sector_session_best": "accent",
    "rpm_flash": "accent",
    "steering_graph": "accent",
    # Sucesso / ganho
    "gain": "success",
    "delta_gain": "success",
    "position_gain": "success",
    "sector_better": "success",
    "better": "success",
    "good": "success",
    "personal_best": "success",
    "status_ready": "success",
    "mode_regen": "success",
    "regen": "success",
    # Alerta
    "warning": "warning",
    "sector_worse": "warning",
    "theoretical": "warning",
    "energy_mid": "warning",
    "damage_mid": "warning",
    "wear_warning": "warning",
    "nearby": "warning",
    "vehicle_yellow": "warning",
    "sector_line": "warning",
    "rpm_shift": "warning",
    "rpm_yellow": "warning",
    "graph_marker": "warning",
    "steering_marker": "warning",
    "gear": "warning",
    "rpm_graph": "warning",
    "status_recording": "warning",
    # Perigo / perda
    "loss": "danger",
    "delta_loss": "danger",
    "position_loss": "danger",
    "invalid": "danger",
    "invalid_lap": "danger",
    "header_limit_danger": "danger",
    "energy_low": "danger",
    "damage_high": "danger",
    "critical": "danger",
    "wear_critical": "danger",
    "worse": "danger",
    "brake": "danger",
    "impact": "danger",
    "rpm_high": "danger",
    "body_heavy": "danger",
    # Classes (somente as que têm token no tema)
    "HYPERCAR": "class_hypercar",
    "LMP2": "class_lmp2",
    "LMGT3": "class_gt3",
    "GTE": "class_gt3",
}

_FONT_KEYS = ("font_name", "font_family")


def validate_catalog(catalog: Any) -> dict[str, Any]:
    """Valida a estrutura do catálogo; levanta ``ValueError`` se inválido."""
    if not isinstance(catalog, dict):
        raise ValueError("Catálogo de temas deve ser um objeto JSON.")
    themes = catalog.get("themes")
    if not isinstance(themes, dict) or not themes:
        raise ValueError("Catálogo de temas sem nenhum tema.")
    default = catalog.get("default_theme")
    if default not in themes:
        raise ValueError("Tema padrão do catálogo não existe na lista de temas.")
    for theme_id, theme in themes.items():
        if not isinstance(theme, dict):
            raise ValueError(f"Tema {theme_id!r} deve ser um objeto.")
        if not str(theme.get("name", "")).strip():
            raise ValueError(f"Tema {theme_id!r} sem nome.")
        if not str(theme.get("font_family", "")).strip():
            raise ValueError(f"Tema {theme_id!r} sem font_family.")
        radius = theme.get("border_radius")
        if not isinstance(radius, (int, float)) or isinstance(radius, bool) or radius < 0:
            raise ValueError(f"Tema {theme_id!r} com border_radius inválido.")
        spacing = theme.get("spacing")
        if not isinstance(spacing, dict) or not spacing:
            raise ValueError(f"Tema {theme_id!r} sem escala de espaçamento.")
        for step, value in spacing.items():
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
                raise ValueError(
                    f"Tema {theme_id!r} com espaçamento {step!r} inválido."
                )
        colors = theme.get("colors")
        if not isinstance(colors, dict):
            raise ValueError(f"Tema {theme_id!r} sem cores.")
        for token in REQUIRED_COLOR_TOKENS:
            value = colors.get(token)
            if not isinstance(value, str) or not _HEX_COLOR.match(value):
                raise ValueError(
                    f"Tema {theme_id!r} com token de cor {token!r} inválido: {value!r}."
                )
    return catalog


def load_catalog(path: str | Path | None = None) -> dict[str, Any]:
    """Carrega e valida o catálogo de temas do disco."""
    catalog_path = Path(path) if path is not None else _CATALOG_PATH
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    return validate_catalog(data)


_CATALOG_CACHE: dict[str, Any] | None = None


def catalog() -> dict[str, Any]:
    """Catálogo empacotado, carregado uma única vez."""
    global _CATALOG_CACHE
    if _CATALOG_CACHE is None:
        _CATALOG_CACHE = load_catalog()
    return _CATALOG_CACHE


def theme_items(cat: Mapping[str, Any] | None = None) -> list[tuple[str, str]]:
    """Lista ``(id, nome)`` dos temas, com o padrão primeiro."""
    data = cat if cat is not None else catalog()
    themes = data["themes"]
    default = str(data.get("default_theme", DEFAULT_THEME_ID))
    ordered = [default] + [tid for tid in themes if tid != default]
    return [(tid, str(themes[tid].get("name", tid))) for tid in ordered]


def resolve_theme_id(
    theme_id: Any, cat: Mapping[str, Any] | None = None
) -> str:
    """Resolve um id de tema; desconhecido/vazio cai no tema padrão."""
    data = cat if cat is not None else catalog()
    candidate = str(theme_id or "").strip()
    if candidate in data["themes"]:
        return candidate
    return str(data.get("default_theme", DEFAULT_THEME_ID))


def get_theme(
    theme_id: Any = None, cat: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Retorna uma cópia do tema resolvido (fallback: Alto contraste)."""
    data = cat if cat is not None else catalog()
    resolved = resolve_theme_id(theme_id, data)
    theme = deepcopy(data["themes"][resolved])
    theme["id"] = resolved
    return theme


def _same_value(current: Any, baseline: Any) -> bool:
    if isinstance(current, str) and isinstance(baseline, str):
        return current.strip().casefold() == baseline.strip().casefold()
    return current == baseline


def apply_theme_to_widget_config(
    config: Mapping[str, Any],
    theme: Mapping[str, Any],
    *,
    baseline: Mapping[str, Any] | None = None,
    user_overrides: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Aplica os tokens do tema a uma configuração de widget.

    Retorna um novo dicionário; o original não é alterado. Só chaves já
    existentes são recoloridas (nenhuma chave nova é inventada). Com
    ``baseline``, uma chave só muda se o valor atual ainda for igual ao da
    linha de base — valores alterados manualmente pelo usuário são
    preservados. ``user_overrides`` aceita caminhos como ``"colors.text"``,
    ``"font_name"`` ou ``"font.family"``.
    """
    result = deepcopy(dict(config))
    overrides = set(user_overrides or ())
    colors = theme.get("colors", {})

    def may_change(path: str, current: Any, baseline_value: Any, has_baseline: bool) -> bool:
        if path in overrides:
            return False
        if has_baseline and not _same_value(current, baseline_value):
            return False
        return True

    widget_colors = result.get("colors")
    if isinstance(widget_colors, dict):
        baseline_colors = (
            baseline.get("colors") if isinstance(baseline, Mapping) else None
        )
        for key, token in COLOR_KEY_TOKENS.items():
            if key not in widget_colors or token not in colors:
                continue
            has_baseline = isinstance(baseline_colors, Mapping) and key in baseline_colors
            if may_change(
                f"colors.{key}",
                widget_colors[key],
                baseline_colors.get(key) if has_baseline else None,
                has_baseline,
            ):
                widget_colors[key] = colors[token]

    font_family = str(theme.get("font_family", "")).strip()
    if font_family:
        for key in _FONT_KEYS:
            if key in result:
                has_baseline = isinstance(baseline, Mapping) and key in baseline
                if may_change(
                    key,
                    result[key],
                    baseline.get(key) if has_baseline else None,
                    has_baseline,
                ):
                    result[key] = font_family
        for container_key in ("font", "header_font"):
            container = result.get(container_key)
            if isinstance(container, dict) and "family" in container:
                baseline_container = (
                    baseline.get(container_key)
                    if isinstance(baseline, Mapping)
                    else None
                )
                has_baseline = (
                    isinstance(baseline_container, Mapping)
                    and "family" in baseline_container
                )
                if may_change(
                    f"{container_key}.family",
                    container["family"],
                    baseline_container.get("family") if has_baseline else None,
                    has_baseline,
                ):
                    container["family"] = font_family

    radius = theme.get("border_radius")
    if isinstance(radius, (int, float)) and "border_radius" in result:
        has_baseline = isinstance(baseline, Mapping) and "border_radius" in baseline
        if may_change(
            "border_radius",
            result["border_radius"],
            baseline.get("border_radius") if has_baseline else None,
            has_baseline,
        ):
            result["border_radius"] = radius

    return result


def apply_theme_to_widgets(
    widgets: Mapping[str, Any],
    theme: Mapping[str, Any],
    *,
    baselines: Mapping[str, Any] | None = None,
    user_overrides: Mapping[str, Iterable[str]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Aplica o tema a todos os widgets.

    Retorna ``(widgets_tematizados, nova_linha_de_base)``. A nova linha de
    base guarda o resultado aplicado e deve ser persistida junto da escolha
    do tema: na próxima troca, qualquer chave que o usuário tiver alterado
    manualmente (valor diferente da linha de base) é preservada.
    """
    themed: dict[str, Any] = {}
    new_baselines: dict[str, Any] = {}
    for widget_id, config in widgets.items():
        if not isinstance(config, Mapping):
            themed[widget_id] = deepcopy(config)
            continue
        baseline = baselines.get(widget_id) if isinstance(baselines, Mapping) else None
        overrides = (
            user_overrides.get(widget_id)
            if isinstance(user_overrides, Mapping)
            else None
        )
        applied = apply_theme_to_widget_config(
            config,
            theme,
            baseline=baseline if isinstance(baseline, Mapping) else None,
            user_overrides=overrides,
        )
        themed[widget_id] = applied
        new_baselines[widget_id] = deepcopy(applied)
    return themed, new_baselines

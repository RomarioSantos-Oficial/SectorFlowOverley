"""Defaults compartilhados de Standings/Relative/Delta (lógica pura, sem Qt).

Fonte única dos fallbacks usados por editor, layout, renderer e widget
dos três editores do grupo 2. Antes cada camada tinha o seu literal e
eles divergiam: o elemento "Split" nascia marcado no editor do Delta
mas desligado no renderer (a chave nem existia em ``widgets.json``), a
fonte do Standings era "Bahnschrift Condensed" no código e "Segoe UI"
na fábrica, o Relative herdava tamanhos do Standings, etc. — abrir o
editor e tocar num controle fazia o valor saltar.

As tabelas abaixo espelham o catálogo de fábrica
(``src/config/widgets.json`` -> ``defaults``); o teste de auditoria
(``test_group2_editor_audit.py``) falha se tabela e catálogo divergirem,
para os dois nunca mais dessincronizarem em silêncio.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

# Piso de opacidade dos painéis do Delta (legibilidade sobre o jogo
# claro), aplicado por ``legible_panel_opacity`` em base/style.py. As
# faixas do editor começam aqui: oferecer 0-87% era enganoso, porque o
# desenho elevava tudo para 88% sem avisar.
DELTA_MIN_PANEL_OPACITY = 0.88


def config_bool(value: Any, default: bool = False) -> bool:
    """Interpreta booleanos de configuração sem cair na armadilha do texto.

    Configurações antigas/migradas podem guardar ``"false"`` como texto;
    ``bool("false")`` é ``True`` em Python e fazia opções desligadas pela
    usuária continuarem ligadas. Valores reconhecidos são convertidos;
    qualquer outra coisa cai no padrão informado.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"true", "1", "yes", "sim", "on"}:
            return True
        if normalized in {"false", "0", "no", "nao", "não", "off", ""}:
            return False
    return bool(default)


# ---------------------------------------------------------------- Delta

# Elemento -> nasce ligado? Vale para editor (checkbox), layout (altura
# reservada) e renderer (desenho). ``split`` e os blocos novos do
# cabeçalho nascem ligados, como o editor sempre mostrou; ``history``
# nasce desligado, como na fábrica.
DELTA_ELEMENT_DEFAULTS: dict[str, bool] = {
    "header": True,
    "air_temp": True,
    "track_temp": True,
    "day_time": True,
    "session_time": True,
    "session_type": True,
    "track_state": True,
    "split": True,
    "penalties": True,
    "delta_bar": True,
    "history": False,
    "fastest_lap": True,
    "sectors": True,
}


def delta_element_enabled(elements: Any, key: str) -> bool:
    """Elemento do Delta ligado? Sem a chave, vale a tabela única."""
    default = DELTA_ELEMENT_DEFAULTS.get(key, False)
    if not isinstance(elements, Mapping) or key not in elements:
        return default
    value = elements.get(key)
    if isinstance(value, Mapping):
        return config_bool(value.get("enabled", default), default)
    return config_bool(value, default)


# Fallbacks escalares do Delta (fábrica). ``background_enabled`` nasce
# desligado e ``background_opacity`` em 0.92; o editor mostrava
# True/0.86 e o renderer True no modo group.
DELTA_DEFAULTS: dict[str, Any] = {
    "background_enabled": False,
    "background_mode": "sections",
    "background_opacity": 0.92,
    "border_radius": 12,
    "opacity": 0.96,
    "auto_fit_content": True,
    "show_gain_loss": True,
    "show_manufacturer_logo": True,
    "compare_personal_best": True,
    "announce_initial_fastest": False,
    "fastest_lap_always_visible": False,
    "fastest_lap_show_seconds": 5,
    "fastest_lap_fade_seconds": 0.3,
    "sector_show_seconds": 5,
    "sector_background_opacity": 0.92,
    "sector_tolerance_seconds": 0.001,
    "font_family": "Segoe UI",
}

# Cores de fábrica do Delta: o botão de cor do editor mostra isto quando
# a chave falta, em vez de branco para tudo (o ``header_accent`` efetivo
# é o accent do tema, #FFD21F no alto contraste — não branco).
DELTA_COLOR_DEFAULTS: dict[str, str] = {
    "text": "#FFFFFF",
    "muted": "#E8E8E8",
    "background": "#000000",
    "panel": "#1A1A1A",
    "fastest_panel": "#6036AE",
    "grid": "#FFFFFF",
    "gain": "#00FF88",
    "loss": "#FF3B45",
    "neutral": "#E8E8E8",
    "fastest": "#6036AE",
    "warning": "#FFD21F",
    "sector_neutral": "#E8E8E8",
    "border": "#FFFFFF",
    "edit_border": "#FFD21F",
    "sector_better": "#00FF88",
    "sector_worse": "#FFD21F",
    "sector_session_best": "#FFD21F",
    "header_background": "#000000",
    "header_separator": "#FFFFFF",
    "header_cell_background": "#1A1A1A",
    "header_accent": "#FFD21F",
    "header_label": "#E8E8E8",
    "header_value": "#FFFFFF",
    "header_highlight_background": "#B51B69",
    "header_highlight_text": "#FFFFFF",
    "header_limit_danger": "#FF3B45",
}

# Estilos de seção de fábrica do Delta (editor e renderer leem daqui
# quando a config não traz a seção; antes o editor inventava 0.72 de
# opacidade para setores e o renderer nem lia a seção).
DELTA_SECTION_STYLE_DEFAULTS: dict[str, dict[str, Any]] = {
    "header": {
        "enabled": True, "background": "#080B10", "opacity": 1,
        "border_enabled": True, "border": "#2A3540",
        "border_width": 0.8, "radius": 6,
    },
    "header_cells": {
        "enabled": True, "background": "#10151D", "opacity": 1,
        "border_enabled": True, "border": "#2A3540",
        "border_width": 0.8, "radius": 4,
    },
    "header_highlight": {
        "enabled": True, "background": "#B51B69", "opacity": 1,
        "border_enabled": True, "border": "#FF54B8",
        "border_width": 0.8, "radius": 4,
    },
    "delta_bar": {
        "enabled": True, "background": "#12171D", "opacity": 0.95,
        "border_enabled": True, "border": "#2A3540",
        "border_width": 0.8, "radius": 8,
    },
    "history": {
        "enabled": True, "background": "#12171D", "opacity": 0.95,
        "border_enabled": True, "border": "#26303A",
        "border_width": 0.8, "radius": 7,
    },
    "fastest_lap": {
        "enabled": True, "background": "#0E1319", "opacity": 0.96,
        "border_enabled": True, "border": "#6036AE",
        "border_width": 1.2, "radius": 8,
    },
    "sectors": {
        "enabled": True, "background": "#8B4DFF", "opacity": 0.92,
        "border_enabled": True, "border": "#8B4DFF",
        "border_width": 0.8, "radius": 7,
    },
}


def delta_section_style(config: Any, section: str) -> dict[str, Any]:
    """Estilo efetivo de uma seção: fábrica mesclada com a config."""
    style = deepcopy(DELTA_SECTION_STYLE_DEFAULTS.get(section, {}))
    if isinstance(config, Mapping):
        styles = config.get("section_styles")
        if isinstance(styles, Mapping):
            current = styles.get(section)
            if isinstance(current, Mapping):
                style.update(current)
    return style


def delta_background_mode(config: Any) -> str:
    """Modo de fundo do Delta: ``sections`` (padrão) ou ``group``."""
    if isinstance(config, Mapping):
        mode = str(config.get("background_mode", "sections") or "").strip().lower()
        if mode in {"sections", "group"}:
            return mode
    return "sections"


# ------------------------------------------------------- Standings/Relative

_STANDINGS_COMMON: dict[str, Any] = {
    "font_name": "Segoe UI",
    "panel_margin": 6,
    "opacity": 0.98,
    "panel_opacity": 0.25,
    "row_opacity": 0.78,
    "player_opacity": 1,
    "internal_scale": 1,
    "tyre_icon_scale": 1.25,
    "lap_highlight_seconds": 5,
    "pit_status_laps": 2,
    "maximum_categories": 3,
    "player_category_rows": 8,
    "other_category_rows": 3,
    "position_change_in_class": True,
    "background_enabled": True,
    "detach_penalty_column": True,
    "driver_name_format": "full",
    "auto_fit_height": True,
    "logo_directory": "images/logos",
    "badge_directory": "images/badge",
    # Fonte de dados (config única, a do Standings — ver abaixo).
    "enable_local_api": True,
    "local_poll_interval_seconds": 15,
    "local_api_timeout_seconds": 0.8,
    "online_enrichment": True,
    "use_cloud_profiles": True,
    "online_refresh_seconds": 900,
}

STANDINGS_DEFAULTS: dict[str, Any] = {
    **_STANDINGS_COMMON,
    "font_size": 25,
    "row_height": 50,
    "global_header_height": 54,
    "category_header_height": 46,
    "global_header_font_size": 20,
    "category_header_font_size": 18,
    "column_legend_font_size": 12,
    "show_global_header": True,
    "show_column_legend": True,
    "delta_sample_laps": 5,
    "delta_background_opacity": 0.85,
    "position": {"x": 0.01, "y": 0.02},
    "size": {"width": 0.74, "height": 0.72},
}

RELATIVE_DEFAULTS: dict[str, Any] = {
    **_STANDINGS_COMMON,
    "font_size": 23,
    "row_height": 46,
    "global_header_height": 50,
    "category_header_height": 42,
    "global_header_font_size": 18,
    "category_header_font_size": 16,
    "column_legend_font_size": 11,
    "show_global_header": False,
    "show_column_legend": False,
    "position": {"x": 0.02, "y": 0.25},
    "size": {"width": 0.58, "height": 0.5},
}

# Cores de fábrica (iguais nos dois): o botão de cor do editor mostra
# isto quando a chave falta, em vez de um fallback próprio divergente.
STANDINGS_COLOR_DEFAULTS: dict[str, Any] = {
    "background": "#000000",
    "header_background": "#000000",
    "header_separator": "#FFFFFF",
    "header_line": "#FFD21F",
    "legend_background": "#000000",
    "row_background": "#1A1A1A",
    "player_background": "#B51B69",
    "player_accent": "#FFD21F",
    "pit_row_background": "#27211A",
    "yellow_row_background": "#2A250B",
    "text": "#FFFFFF",
    "muted": "#E8E8E8",
    "brand_text": "#FFFFFF",
    "position_gain": "#00FF88",
    "position_loss": "#FF3B45",
    "best_lap": "#FFD21F",
    "last_lap": "#FFFFFF",
    "invalid_lap": "#FF3B45",
    "personal_best": "#00FF88",
    "tyre": "#C7B87A",
    "energy_high": "#FFFFFF",
    "energy_mid": "#FFD21F",
    "energy_low": "#FF3B45",
    "damage_low": "#FFFFFF",
    "damage_mid": "#FFD21F",
    "damage_high": "#FF3B45",
    "badge_staff": "#A855F7",
    "badge_creator": "#1976D2",
    "badge_warning": "#E53935",
    "badge_palette": ["#1565C0", "#2E7D32", "#6A1B9A", "#EF6C00"],
    "edit_border": "#FFD21F",
    "category_header_background": "#1A1A1A",
    "alternate_row_background": "#1A1A1A",
    "row_separator": "#FFFFFF",
    "column_separator": "#FFFFFF",
    "delta_gain": "#00FF88",
    "delta_loss": "#FF3B45",
}


def standings_defaults(relative: bool) -> dict[str, Any]:
    return RELATIVE_DEFAULTS if relative else STANDINGS_DEFAULTS


def standings_default(key: str, relative: bool = False) -> Any:
    return standings_defaults(relative).get(key)


def config_value(config: Any, key: str, relative: bool = False) -> Any:
    """Valor da config ou o fallback de fábrica do widget certo."""
    if isinstance(config, Mapping) and key in config:
        return config[key]
    return deepcopy(standings_default(key, relative))


# ------------------------------------------------------------ Fonte de dados

# O pipeline REST/cache/online é UM só, compartilhado por Standings e
# Relative. Antes quem era criado/editado por último sobrescrevia a
# config do serviço com a sua, e os dois editores mostravam valores que
# não valiam. Agora a fonte é única: a config do Standings alimenta o
# serviço compartilhado, e o editor do Relative não mostra esses
# controles (aponta para o editor do Standings).
SOURCE_CONFIG_KEYS: tuple[str, ...] = (
    "enable_local_api",
    "local_api_host",
    "local_api_port",
    "local_api_timeout_seconds",
    "local_poll_interval_seconds",
    "online_enrichment",
    "use_cloud_profiles",
    "online_refresh_seconds",
    "online_timeout_seconds",
    "online_event_type",
    "raceos_base_url",
    "flag_cache_directory",
    "flag_provider_url",
    "flag_download_timeout_seconds",
    "flag_retry_seconds",
    "logo_directory",
    "badge_directory",
    "use_flag_images",
    "use_badge_images",
)


def shared_source_config(
    standings_config: Any,
    fallback_config: Any = None,
) -> dict[str, Any]:
    """Config que alimenta os serviços compartilhados Standings/Relative.

    É a do Standings (inteira, para não perder chaves que os serviços
    leem fora da lista). Sem config do Standings utilizável, cai para a
    do widget que pediu o serviço.
    """
    if isinstance(standings_config, Mapping) and standings_config:
        return deepcopy(dict(standings_config))
    if isinstance(fallback_config, Mapping):
        return deepcopy(dict(fallback_config))
    return {}


# O worker de enriquecimento local coleta no mínimo a cada 15 s
# (perfis/equipes/catálogo mudam raramente e o standings vivo vem do
# REST compartilhado da telemetria). O editor oferecia 0,5-15 s, faixa
# inteira abaixo do piso: nenhum valor escolhido tinha efeito.
LOCAL_POLL_MIN_SECONDS = 15.0
LOCAL_POLL_MAX_SECONDS = 60.0


def local_poll_interval_seconds(config: Any) -> float:
    """Intervalo efetivo da coleta local, dentro da faixa do editor."""
    value: Any = None
    if isinstance(config, Mapping):
        value = config.get("local_poll_interval_seconds")
    try:
        interval = float(value)
    except (TypeError, ValueError):
        interval = float(STANDINGS_DEFAULTS["local_poll_interval_seconds"])
    return max(LOCAL_POLL_MIN_SECONDS, min(LOCAL_POLL_MAX_SECONDS, interval))

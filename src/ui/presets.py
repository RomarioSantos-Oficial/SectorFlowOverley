"""Presets de layout unidos ao perfil (lógica pura, sem Qt).

Pedido da Joana (2026-12-22): preset e perfil juntos. Cada preset —
Geral (o padrão), Treino, Corrida, Streamer, Minimalista e os que a
pessoa criar — guarda o conjunto inteiro de overlays com posição,
tamanho e opções próprias. Trocar de preset troca o conjunto; mexer
nos overlays com um preset ativo grava de volta naquele preset (o
salvamento automático do ``widgets.json`` sincroniza o snapshot).

Preset também pode ligar sozinho por carro e/ou pista: a regra fica
no próprio preset (``auto``) e a escolha manual da pessoa vence na
sessão em que ela escolheu (quem decide isso é o OverlayManager).
"""
from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

from src.widget.base.config_defaults import config_bool

PRESETS: dict[str, dict] = {
    "geral": {
        "name": "Geral",
        "theme": "",
        # O geral é o padrão: nasce com os overlays como estão.
        "widgets": None,
    },
    "treino": {
        "name": "Treino",
        "theme": "alto_contraste",
        "widgets": ["delta", "lap_timer", "tires", "driver_panel", "weather"],
    },
    "corrida": {
        "name": "Corrida",
        "theme": "alto_contraste",
        "widgets": [
            "standings", "relative", "delta", "radar", "flags",
            "fuel_time", "driver_panel", "map",
        ],
    },
    "streamer": {
        "name": "Streamer",
        "theme": "broadcast",
        "widgets": [
            "standings", "relative", "delta", "driver_panel",
            "weather", "flags", "url",
        ],
    },
    "minimalista": {
        "name": "Minimalista",
        "theme": "minimalista",
        "widgets": ["delta", "relative", "flags"],
    },
}

BUILTIN_PRESET_IDS = tuple(PRESETS)
DEFAULT_PRESET_ID = "geral"

ALL_WIDGET_IDS = (
    "standings", "relative", "delta", "map", "driver_panel", "battery",
    "fuel_time", "lap_timer", "tires", "damage", "url", "weather",
    "flags", "radar",
)


def preset_items() -> list[tuple[str, str]]:
    return [(preset_id, str(p["name"])) for preset_id, p in PRESETS.items()]


def preset_widget_states(preset_id: str) -> dict[str, bool]:
    preset = PRESETS.get(str(preset_id))
    if preset is None or preset.get("widgets") is None:
        return {}
    enabled = set(preset["widgets"])
    return {widget_id: widget_id in enabled for widget_id in ALL_WIDGET_IDS}


def preset_theme(preset_id: str) -> str:
    preset = PRESETS.get(str(preset_id))
    return str(preset["theme"]) if preset else ""


# ---------------------------------------------------------------------
# Presets salvos na config (``layout_presets`` no widgets.json)
# ---------------------------------------------------------------------

def _clean_name(name: Any) -> str:
    return " ".join(str(name or "").split()).strip()


def _auto_rule(raw: Any) -> dict[str, Any]:
    rule = raw if isinstance(raw, dict) else {}
    return {
        "enabled": config_bool(rule.get("enabled", False), False),
        "car": _clean_name(rule.get("car", "")),
        "track": _clean_name(rule.get("track", "")),
    }


def ensure_layout_presets(config: dict[str, Any]) -> bool:
    """Semeia os presets prontos e valida os salvos. True se mudou."""
    changed = False
    presets = config.get("layout_presets")
    if not isinstance(presets, dict):
        presets = {}
        config["layout_presets"] = presets
        changed = True
    for preset_id, definition in PRESETS.items():
        entry = presets.get(preset_id)
        if not isinstance(entry, dict):
            presets[preset_id] = {
                "name": definition["name"],
                "theme": definition["theme"],
                "builtin": True,
                "widgets": None,
                "auto": _auto_rule(None),
            }
            changed = True
            continue
        # Nome/tema dos prontos são do programa; snapshot e regra
        # automática são da pessoa e ficam.
        if entry.get("name") != definition["name"]:
            entry["name"] = definition["name"]
            changed = True
        if entry.get("theme") != definition["theme"]:
            entry["theme"] = definition["theme"]
            changed = True
        if entry.get("builtin") is not True:
            entry["builtin"] = True
            changed = True
    for preset_id in list(presets):
        entry = presets[preset_id]
        if not isinstance(entry, dict):
            del presets[preset_id]
            changed = True
            continue
        if not _clean_name(entry.get("name")):
            entry["name"] = preset_id
            changed = True
        if not isinstance(entry.get("theme"), str):
            entry["theme"] = ""
            changed = True
        if entry.get("widgets") is not None and not isinstance(
            entry.get("widgets"), dict
        ):
            entry["widgets"] = None
            changed = True
        rule = _auto_rule(entry.get("auto"))
        if entry.get("auto") != rule:
            entry["auto"] = rule
            changed = True
        if preset_id not in PRESETS and entry.get("builtin"):
            entry["builtin"] = False
            changed = True
    active = str(config.get("layout_preset", "") or "")
    if active not in presets:
        config["layout_preset"] = DEFAULT_PRESET_ID
        changed = True
    normalized_auto = config_bool(
        config.get("auto_presets_enabled", True), True
    )
    if config.get("auto_presets_enabled") is not normalized_auto:
        config["auto_presets_enabled"] = normalized_auto
        changed = True
    return changed


def layout_presets(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    ensure_layout_presets(config)
    return config["layout_presets"]


def layout_preset_items(config: dict[str, Any]) -> list[tuple[str, str, bool]]:
    """(id, nome, pronto?) — prontos primeiro, próprios na ordem criada."""
    presets = layout_presets(config)
    ordered = [pid for pid in BUILTIN_PRESET_IDS if pid in presets]
    ordered += [pid for pid in presets if pid not in BUILTIN_PRESET_IDS]
    return [
        (pid, str(presets[pid].get("name", pid)), pid in BUILTIN_PRESET_IDS)
        for pid in ordered
    ]


def active_preset_id(config: dict[str, Any]) -> str:
    presets = layout_presets(config)
    active = str(config.get("layout_preset", "") or "")
    return active if active in presets else DEFAULT_PRESET_ID


def _new_preset_id(presets: dict[str, Any], name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_") or "preset"
    preset_id = base
    suffix = 2
    while preset_id in presets:
        preset_id = f"{base}_{suffix}"
        suffix += 1
    return preset_id


def create_layout_preset(
    config: dict[str, Any],
    name: str,
    *,
    duplicate_from: str = "",
) -> str:
    """Cria preset próprio a partir do conjunto atual (ou duplicando)."""
    cleaned = _clean_name(name)
    if not cleaned:
        raise ValueError("Informe um nome para o preset.")
    presets = layout_presets(config)
    source = presets.get(str(duplicate_from or ""))
    if duplicate_from and not isinstance(source, dict):
        raise KeyError("Preset não encontrado.")
    preset_id = _new_preset_id(presets, cleaned)
    if isinstance(source, dict):
        snapshot = source.get("widgets")
        presets[preset_id] = {
            "name": cleaned,
            "theme": str(source.get("theme", "") or ""),
            "builtin": False,
            # Duplicar preset ainda sem snapshot nasce do conjunto
            # atual com os widgets daquele preset ligados.
            "widgets": (
                deepcopy(snapshot)
                if isinstance(snapshot, dict)
                else _seed_snapshot(config, str(duplicate_from))
            ),
            "auto": _auto_rule(None),
        }
    else:
        presets[preset_id] = {
            "name": cleaned,
            "theme": str(config.get("theme", "") or ""),
            "builtin": False,
            "widgets": deepcopy(config.get("widgets", {})),
            "auto": _auto_rule(None),
        }
    return preset_id


def rename_layout_preset(
    config: dict[str, Any], preset_id: str, name: str
) -> None:
    presets = layout_presets(config)
    entry = presets.get(str(preset_id))
    if not isinstance(entry, dict):
        raise KeyError("Preset não encontrado.")
    if preset_id in BUILTIN_PRESET_IDS:
        raise ValueError("Os presets prontos não podem ser renomeados.")
    cleaned = _clean_name(name)
    if not cleaned:
        raise ValueError("Informe um nome para o preset.")
    entry["name"] = cleaned


def delete_layout_preset(config: dict[str, Any], preset_id: str) -> None:
    presets = layout_presets(config)
    if preset_id in BUILTIN_PRESET_IDS:
        raise ValueError("Os presets prontos não podem ser excluídos.")
    if preset_id not in presets:
        raise KeyError("Preset não encontrado.")
    presets.pop(preset_id, None)
    if config.get("layout_preset") == preset_id:
        config["layout_preset"] = DEFAULT_PRESET_ID


def set_preset_auto_rule(
    config: dict[str, Any],
    preset_id: str,
    *,
    enabled: bool,
    car: str = "",
    track: str = "",
) -> None:
    presets = layout_presets(config)
    entry = presets.get(str(preset_id))
    if not isinstance(entry, dict):
        raise KeyError("Preset não encontrado.")
    entry["auto"] = _auto_rule(
        {"enabled": bool(enabled), "car": car, "track": track}
    )


def _seed_snapshot(
    config: dict[str, Any], preset_id: str
) -> dict[str, Any]:
    """Primeiro uso de um preset pronto: conjunto atual, widgets dele."""
    snapshot = deepcopy(config.get("widgets", {}))
    if not isinstance(snapshot, dict):
        snapshot = {}
    for widget_id, enabled in preset_widget_states(preset_id).items():
        widget = snapshot.get(widget_id)
        if isinstance(widget, dict):
            widget["enabled"] = enabled
    return snapshot


def preset_snapshot(
    config: dict[str, Any], preset_id: str
) -> dict[str, Any]:
    """Snapshot do preset, semeando na primeira vez que ele é usado."""
    presets = layout_presets(config)
    entry = presets.get(str(preset_id))
    if not isinstance(entry, dict):
        raise KeyError("Preset não encontrado.")
    snapshot = entry.get("widgets")
    if not isinstance(snapshot, dict):
        snapshot = _seed_snapshot(config, str(preset_id))
        entry["widgets"] = deepcopy(snapshot)
    return deepcopy(snapshot)


def sync_active_preset(config: dict[str, Any]) -> None:
    """Grava o conjunto atual de volta no preset ativo.

    É o que faz posição/tamanho/opções editadas com o preset ativo
    pertencerem àquele preset — e só a ele.
    """
    presets = config.get("layout_presets")
    if not isinstance(presets, dict):
        return
    active = str(config.get("layout_preset", "") or "")
    entry = presets.get(active)
    if not isinstance(entry, dict):
        return
    widgets = config.get("widgets")
    if isinstance(widgets, dict):
        entry["widgets"] = deepcopy(widgets)
    if active not in BUILTIN_PRESET_IDS:
        theme = str(config.get("theme", "") or "")
        if theme:
            entry["theme"] = theme


def _matches(pattern: str, value: str) -> bool:
    pattern = _clean_name(pattern).casefold()
    if not pattern:
        return True
    return pattern in _clean_name(value).casefold()


def match_auto_preset(
    config: dict[str, Any], *, car: str = "", track: str = ""
) -> str | None:
    """Preset automático para este carro/pista, ou ``None``.

    Regra precisa vence regra genérica: carro+pista > só carro >
    só pista. Empate fica com o primeiro na ordem da lista.
    """
    if not config_bool(config.get("auto_presets_enabled", True), True):
        return None
    if not _clean_name(car) and not _clean_name(track):
        return None
    best_id: str | None = None
    best_score = 0
    for preset_id, _name, _builtin in layout_preset_items(config):
        rule = _auto_rule(layout_presets(config)[preset_id].get("auto"))
        if not rule["enabled"]:
            continue
        if not rule["car"] and not rule["track"]:
            continue
        if not _matches(rule["car"], car):
            continue
        if not _matches(rule["track"], track):
            continue
        score = (2 if rule["car"] else 0) + (1 if rule["track"] else 0)
        if score > best_score:
            best_id = preset_id
            best_score = score
    return best_id

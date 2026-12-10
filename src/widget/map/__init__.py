#  SectorFlow is an open-source overlay application for racing simulation.
#  Copyright (C) 2022-2026 SectorFlow developers
#  Based on TinyPedal - Copyright (C) 2022-2026 TinyPedal developers
#
#  This file is part of SectorFlow.
#
#  This program is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.

"""Pacote do mapa com imports preguiçosos (PEP 562).

Importar o pacote não carrega Qt nem os submódulos pesados; cada nome
público é resolvido no primeiro acesso, com a mesma API de antes.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .map_builder import TrackMapBuilder
    from .map_editor import MapEditor
    from .map_models import MapPoint, TrackMapData
    from .map_widget import TrackMapWidget

_LAZY = {
    "MapEditor": ".map_editor",
    "MapPoint": ".map_models",
    "TrackMapBuilder": ".map_builder",
    "TrackMapData": ".map_models",
    "TrackMapWidget": ".map_widget",
}

__all__ = [
    "MapEditor",
    "MapPoint",
    "TrackMapBuilder",
    "TrackMapData",
    "TrackMapWidget",
]


def __getattr__(name: str) -> Any:
    module_name = _LAZY.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(module_name, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)

"""QIcons oficiais do SectorFlow Overley.

Bandeja: fundo escuro arredondado. Janela/barra de tarefas: só o
símbolo branco transparente (correção da Joana em 2026-12-22).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

from src.ui.app_icon_image import (
    APP_ICON_SIZES,
    app_icon_png_bytes,
    taskbar_icon_png_bytes,
)


def _icon_from_png_bytes(data: bytes, fallback_path: str | Path | None) -> QIcon:
    """Mesma arte em todos os tamanhos usados pelo Windows.

    Os tamanhos pequenos são pré-renderizados para o Windows não
    ampliar um único bitmap e borrar o símbolo na bandeja.
    """
    pixmap = QPixmap()
    if not pixmap.loadFromData(data, "PNG"):
        if fallback_path is not None and Path(fallback_path).is_file():
            return QIcon(str(fallback_path))
        return QIcon()
    icon = QIcon()
    for size in APP_ICON_SIZES:
        icon.addPixmap(
            pixmap.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
    return icon


def application_icon(fallback_path: str | Path | None = None) -> QIcon:
    """Bandeja (e arte do atalho/exe/instalador): fundo escuro arredondado."""
    return _icon_from_png_bytes(app_icon_png_bytes(), fallback_path)


def taskbar_icon(fallback_path: str | Path | None = None) -> QIcon:
    """Janela/barra de tarefas: só o símbolo branco, sem fundo."""
    return _icon_from_png_bytes(taskbar_icon_png_bytes(), fallback_path)

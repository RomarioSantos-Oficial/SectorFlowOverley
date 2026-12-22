"""QIcons oficiais do SectorFlow Overley.

Bandeja: fundo escuro arredondado. Janela/barra de tarefas: só o
símbolo branco transparente (correção da Joana em 2026-12-22).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

try:
    from src.ui.app_icon_image import (
        APP_ICON_SIZES,
        app_icon_png_bytes,
        taskbar_icon_png_bytes,
    )
except Exception:  # modulo de arte ainda nao chegou nesta copia
    APP_ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
    app_icon_png_bytes = None
    taskbar_icon_png_bytes = None


def _icon_from_png_bytes(data: bytes, fallback_path: str | Path | None) -> QIcon:
    """Mesma arte em todos os tamanhos usados pelo Windows."""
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
    if app_icon_png_bytes is not None:
        return _icon_from_png_bytes(app_icon_png_bytes(), fallback_path)
    if fallback_path is not None and Path(fallback_path).is_file():
        return QIcon(str(fallback_path))
    return QIcon()


def taskbar_icon(fallback_path: str | Path | None = None) -> QIcon:
    if taskbar_icon_png_bytes is not None:
        return _icon_from_png_bytes(taskbar_icon_png_bytes(), fallback_path)
    return application_icon(fallback_path)

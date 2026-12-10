from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QScrollArea, QTabWidget, QVBoxLayout, QWidget

from src.widget.base.style import SPACING_MD


def add_editor_tab(tabs: QTabWidget, title: str) -> QVBoxLayout:
    """Create one scrollable settings page, matching the Telemetry editor."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    # Em janela pequena o conteúdo rola em vez de ser cortado.
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    page = QWidget()
    layout = QVBoxLayout(page)
    margin = int(SPACING_MD)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(margin)
    scroll.setWidget(page)
    tabs.addTab(scroll, title)
    return layout


def build_editor_tabs(
    root: QVBoxLayout,
    owner: object,
    sections: Iterable[tuple[str, Iterable[Callable[[], None]]]],
) -> QTabWidget:
    """Build consistently spaced, scrollable tabs for an overlay editor."""
    tabs = QTabWidget()
    root.addWidget(tabs, 1)
    for title, builders in sections:
        layout = add_editor_tab(tabs, title)
        # Legacy editors use either of these layout attribute names.
        setattr(owner, "content_layout", layout)
        setattr(owner, "layout_content", layout)
        for builder in builders:
            builder()
        layout.addStretch(1)
    return tabs

"""Chavinha interruptor animada verde/amarelo, padrão do programa.

Substitui o QCheckBox comum em menu e editores mantendo a mesma API
(isChecked/setChecked/toggled/texto), então estado salvo e aplicado
não mudam. Ativado desliza para a direita em verde; desativado para
a esquerda em amarelo, com animação suave e sem travar a interface.
"""
from __future__ import annotations

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QCheckBox

from src.ui.toggle_logic import (
    KNOB_DIAMETER,
    TOGGLE_ANIMATION_MS,
    TRACK_HEIGHT,
    TRACK_WIDTH,
    clamp_position,
    knob_x,
    target_position,
    track_color,
)

_TEXT_SPACING = 8


class AnimatedToggle(QCheckBox):
    """Interruptor deslizante verde (ativado) / amarelo (desativado)."""

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self._position = target_position(self.isChecked())
        self._animation = QPropertyAnimation(self, b"togglePosition", self)
        self._animation.setDuration(TOGGLE_ANIMATION_MS)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggled.connect(self._animate_to_state)

    # -- posição animável (0 = amarelo/desativado, 1 = verde/ativado)
    def _get_position(self) -> float:
        return self._position

    def _set_position(self, value: float) -> None:
        self._position = clamp_position(value)
        self.update()

    togglePosition = Property(float, _get_position, _set_position)

    def _animate_to_state(self, checked: bool) -> None:
        target = target_position(checked)
        if not self.isVisible():
            # Estado inicial/carregado: nasce na posição certa, sem
            # animar ao abrir menu ou editor.
            self._animation.stop()
            self._set_position(target)
            return
        self._animation.stop()
        self._animation.setStartValue(self._position)
        self._animation.setEndValue(target)
        self._animation.start()

    def sizeHint(self):  # noqa: N802 - API do Qt
        hint = super().sizeHint()
        width = TRACK_WIDTH
        if self.text():
            width += _TEXT_SPACING + QFontMetrics(self.font()).horizontalAdvance(
                self.text()
            )
        return hint.expandedTo(
            type(hint)(width, max(TRACK_HEIGHT, hint.height()))
        )

    def paintEvent(self, event) -> None:  # noqa: N802 - API do Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track_y = (self.height() - TRACK_HEIGHT) / 2
        # Trilha: amarelo desativado → verde ativado, interpolando no
        # deslize. Desabilitado esmaece sem trocar o significado.
        color = QColor(track_color(self._position))
        if not self.isEnabled():
            color.setAlpha(110)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(
            0, track_y, TRACK_WIDTH, TRACK_HEIGHT,
            TRACK_HEIGHT / 2, TRACK_HEIGHT / 2,
        )
        # Botão deslizante branco com sombra discreta.
        x = knob_x(self._position)
        knob_y = track_y + (TRACK_HEIGHT - KNOB_DIAMETER) / 2
        painter.setBrush(QColor(0, 0, 0, 60))
        painter.drawEllipse(x, knob_y + 1, KNOB_DIAMETER, KNOB_DIAMETER)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(x, knob_y, KNOB_DIAMETER, KNOB_DIAMETER)
        # Foco de teclado visível ao redor da trilha.
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawRoundedRect(
                -1, track_y - 1, TRACK_WIDTH + 2, TRACK_HEIGHT + 2,
                TRACK_HEIGHT / 2 + 1, TRACK_HEIGHT / 2 + 1,
            )
        # Texto do rótulo, quando houver, na cor do tema (palette).
        if self.text():
            painter.setPen(self.palette().windowText().color())
            painter.drawText(
                TRACK_WIDTH + _TEXT_SPACING,
                0,
                max(0, self.width() - TRACK_WIDTH - _TEXT_SPACING),
                self.height(),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self.text(),
            )
        painter.end()

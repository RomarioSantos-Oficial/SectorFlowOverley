"""Salvamento automatico da geometria durante o arraste (regra da Joana).

Qualquer mudanca no modo de edicao grava no ``widgets.json`` na hora,
sem apertar "Salvar layout" nem desligar o modo de edicao: mover ou
redimensionar com o mouse publica a geometria atual (com um respiro
curto entre gravacoes para nao escrever o arquivo a cada pixel) e
soltar o mouse publica imediatamente. Assim, fechar o programa,
reiniciar o computador ou atualizar nunca desfaz a posicao/tamanho
que ela acabou de deixar na tela.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QWidget

GeometryCallback = Callable[[str, float, float, float, float], None]


class GeometryAutosave(QObject):
    """Observa Move/Resize de um widget e publica a geometria normalizada."""

    def __init__(
        self,
        widget: QWidget,
        widget_id: str,
        callback: GeometryCallback,
        is_editing: Callable[[], bool],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent or widget)
        self._widget = widget
        self._widget_id = str(widget_id)
        self._callback = callback
        self._is_editing = is_editing
        self._pending = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self.flush)
        widget.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt
        if watched is self._widget and self._is_editing():
            kind = event.type()
            if kind in (QEvent.Type.Move, QEvent.Type.Resize):
                if QApplication.mouseButtons() & Qt.MouseButton.LeftButton:
                    self._pending = True
                    if not self._timer.isActive():
                        self._timer.start()
            elif kind == QEvent.Type.MouseButtonRelease:
                # Soltou: grava ja, sem esperar o respiro nem o
                # desligar do modo de edicao.
                self._pending = True
                self.flush()
        return super().eventFilter(watched, event)

    def flush(self) -> None:
        """Publica a geometria atual se houver mudanca pendente."""
        self._timer.stop()
        if not self._pending:
            return
        self._pending = False
        widget = self._widget
        screen = widget.screen()
        if screen is None:
            return
        rect = screen.geometry()
        if rect.width() <= 0 or rect.height() <= 0:
            return
        self._callback(
            self._widget_id,
            (widget.x() - rect.left()) / rect.width(),
            (widget.y() - rect.top()) / rect.height(),
            widget.width() / rect.width(),
            widget.height() / rect.height(),
        )

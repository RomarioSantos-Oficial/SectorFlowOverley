from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QCheckBox,
    QSizePolicy,
)
from src.i18n import tr


class MenuRow(QFrame):
    toggled = Signal(str, bool)
    edit_requested = Signal(str)

    def __init__(
        self,
        widget_id: str,
        title: str,
        enabled: bool,
        editable: bool,
        implemented: bool,
        parent=None,
    ) -> None:
        super().__init__(parent)

        self.widget_id = widget_id
        self.setObjectName("menuRow")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 12, 10)
        layout.setSpacing(12)
        # Altura uniforme: todos os cartões da grade iguais, com
        # toggle e Editar alinhados entre as duas colunas.
        self.setMinimumHeight(58)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("rowTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setMinimumWidth(0)
        self.title_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.setMinimumWidth(0)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        self.status_label = QLabel()
        self.status_label.setObjectName("rowStatus")
        # Largura fixa: "Ativo"/"Desativado" não empurra o toggle,
        # então os toggles formam uma coluna alinhada na grade.
        self.status_label.setMinimumWidth(88)
        self.status_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        self.toggle = QCheckBox()
        self.toggle.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )
        self.toggle.setChecked(enabled)
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.toggled.connect(
            lambda value: self.toggled.emit(self.widget_id, value)
        )

        # Sempre guarde o texto-base. O tradutor de runtime aplica o idioma
        # quando a linha aparece e consegue retornar ao português depois.
        self.edit_button = QPushButton("Editar")
        self.edit_button.setMinimumWidth(88)
        self.edit_button.setMinimumHeight(34)
        self.edit_button.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )
        self.edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_button.setEnabled(editable and implemented)
        self.edit_button.clicked.connect(
            lambda: self.edit_requested.emit(self.widget_id)
        )

        layout.addWidget(self.title_label, 1)
        layout.addWidget(self.status_label)
        layout.addWidget(self.toggle)
        layout.addWidget(self.edit_button)

        self._apply_implemented_state(implemented)
        self._apply_enabled_status(enabled)

    def set_enabled_state(self, enabled: bool) -> None:
        self.toggle.blockSignals(True)
        self.toggle.setChecked(enabled)
        self.toggle.blockSignals(False)
        self._apply_enabled_status(enabled)

    def _apply_enabled_status(self, enabled: bool) -> None:
        self.status_label.setText(tr("Ativo") if enabled else tr("Desativado"))
        self.status_label.setProperty("active", bool(enabled))
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _apply_implemented_state(self, implemented: bool) -> None:
        if not implemented:
            self.toggle.setEnabled(False)

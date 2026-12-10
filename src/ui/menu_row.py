from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)
from src.ui.animated_toggle import AnimatedToggle as QCheckBox
from src.i18n import tr


class MenuRow(QFrame):
    """Cartão compacto de overlay da grade do menu inicial.

    Duas linhas (nome + toggle / estado + Editar) para caber 4
    cartões por fileira em janela larga sem apertar nenhum elemento:
    o nome usa a largura inteira do cartão e estado/toggle/Editar
    ficam alinhados na linha de baixo, iguais em todos os cartões.
    """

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
        # Altura uniforme: todos os cartões da grade iguais.
        self.setMinimumHeight(84)
        self.setMinimumWidth(0)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("rowTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setMinimumWidth(0)
        self.title_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        top.addWidget(self.title_label, 1)

        self.toggle = QCheckBox()
        self.toggle.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )
        self.toggle.setChecked(enabled)
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.toggled.connect(
            lambda value: self.toggled.emit(self.widget_id, value)
        )
        top.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.status_label = QLabel()
        self.status_label.setObjectName("rowStatus")
        self.status_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        bottom.addWidget(self.status_label)
        bottom.addStretch(1)

        # Sempre guarde o texto-base. O tradutor de runtime aplica o idioma
        # quando a linha aparece e consegue retornar ao português depois.
        self.edit_button = QPushButton("Editar")
        self.edit_button.setObjectName("rowEditButton")
        self.edit_button.setMinimumWidth(72)
        self.edit_button.setMinimumHeight(30)
        self.edit_button.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )
        self.edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_button.setEnabled(editable and implemented)
        self.edit_button.clicked.connect(
            lambda: self.edit_requested.emit(self.widget_id)
        )
        bottom.addWidget(self.edit_button)
        layout.addLayout(bottom)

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

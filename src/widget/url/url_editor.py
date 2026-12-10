from __future__ import annotations

from copy import deepcopy
import socket
from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
    QTabWidget,
)

from src.ui.widget_registry import WIDGET_DEFINITIONS
from src.i18n import tr
from src.widget.base.editor_layout import add_editor_tab
from src.widget.base.style import apply_editor_style
from src.widget.url.url_server_widget import _safe_int

AVAILABLE = tuple(
    definition.widget_id for definition in WIDGET_DEFINITIONS
    if definition.implemented and definition.widget_id != "url"
)
WIDGET_LABELS = {
    definition.widget_id: definition.title
    for definition in WIDGET_DEFINITIONS
    if definition.implemented and definition.widget_id != "url"
}


class UrlEditor(QDialog):
    config_changed = Signal(dict)
    restore_requested = Signal()

    def __init__(self, config: dict[str, Any], parent=None) -> None:
        super().__init__(parent)
        self.config = deepcopy(config)
        self.url_rows: dict[str, tuple[QLineEdit, QPushButton]] = {}
        self.dashboard_line: QLineEdit | None = None
        self.dashboard_copy: QPushButton | None = None
        self.setWindowTitle("Compartilhamento de widgets na rede")
        self.resize(860, 720)
        root = QVBoxLayout(self)
        tabs = QTabWidget()
        root.addWidget(tabs, 1)

        connection_page = add_editor_tab(tabs, "Rede local")
        intro = QLabel(
            "Este servidor compartilha os overlays com celulares e computadores "
            "conectados à mesma rede Wi-Fi ou por cabo. Abra o link do painel no "
            "outro dispositivo para escolher um widget."
        )
        intro.setWordWrap(True)
        connection_page.addWidget(intro)
        connection = QGroupBox("Servidor de compartilhamento")
        form = QFormLayout(connection)
        host = QLineEdit(str(self.config.get("bind_host", "0.0.0.0")))
        host.editingFinished.connect(
            lambda: self._set("bind_host", host.text().strip() or "0.0.0.0")
        )
        form.addRow("Endereço de escuta:", host)
        port = QSpinBox()
        port.setRange(1024, 65535)
        port.setValue(_safe_int(self.config.get("port", 8765), 8765))
        port.valueChanged.connect(lambda value: self._set("port", value))
        form.addRow("Porta:", port)
        fps = QSpinBox()
        fps.setRange(1, 30)
        fps.setValue(_safe_int(self.config.get("fps", 10), 10))
        fps.valueChanged.connect(lambda value: self._set("fps", value))
        form.addRow("Atualizações por segundo:", fps)
        connection_page.addWidget(connection)

        links = QGroupBox("Link para outros dispositivos")
        links_form = QFormLayout(links)
        self.dashboard_line = QLineEdit()
        self.dashboard_line.setReadOnly(True)
        self.dashboard_copy = QPushButton("Copiar")
        self.dashboard_copy.clicked.connect(self._copy_dashboard_url)
        dashboard_row = QWidget()
        dashboard_layout = QHBoxLayout(dashboard_row)
        dashboard_layout.setContentsMargins(0, 0, 0, 0)
        dashboard_layout.addWidget(self.dashboard_line, 1)
        dashboard_layout.addWidget(self.dashboard_copy)
        links_form.addRow("Painel compartilhado:", dashboard_row)
        connection_page.addWidget(links)
        hint = QLabel(
            "Se o link não abrir, confira se os dispositivos estão na mesma rede, "
            "se o firewall do Windows permitiu o SectorFlow e se a rede não está "
            "com isolamento de clientes ativado."
        )
        hint.setWordWrap(True)
        connection_page.addWidget(hint)
        connection_page.addStretch(1)

        widgets_page = add_editor_tab(tabs, "Widgets compartilhados")
        widgets_hint = QLabel(
            "Ative os widgets que deseja compartilhar. Cada link pode ser aberto "
            "separadamente no celular, em outro PC ou como fonte de navegador no OBS."
        )
        widgets_hint.setWordWrap(True)
        widgets_page.addWidget(widgets_hint)
        group = QGroupBox("Publicação individual")
        widgets_form = QFormLayout(group)
        chosen = set(self.config.get("published_widgets", []))
        for key in AVAILABLE:
            box = QCheckBox("Compartilhar")
            box.setChecked(key in chosen)
            box.toggled.connect(lambda value, current=key: self._toggle(current, value))
            widgets_form.addRow(WIDGET_LABELS.get(key, key.replace("_", " ").title()) + ":", box)
            url_line = QLineEdit()
            url_line.setReadOnly(True)
            copy_button = QPushButton("Copiar")
            copy_button.clicked.connect(
                lambda _checked=False, current=key: self._copy_url(current)
            )
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 6)
            row_layout.addWidget(url_line, 1)
            row_layout.addWidget(copy_button)
            widgets_form.addRow("Link:", row)
            self.url_rows[key] = (url_line, copy_button)
        widgets_page.addWidget(group)
        widgets_page.addStretch(1)

        actions = QHBoxLayout()
        restore = QPushButton("Restaurar padrão")
        close = QPushButton("Fechar")
        restore.clicked.connect(self.restore_requested.emit)
        close.clicked.connect(self.accept)
        actions.addWidget(restore)
        actions.addStretch()
        actions.addWidget(close)
        root.addLayout(actions)
        self._tokens = apply_editor_style(self, self.config)
        self._refresh_links()

    def _set(self, key: str, value: Any) -> None:
        self.config[key] = value
        self.config_changed.emit(deepcopy(self.config))
        self._refresh_links()

    def _toggle(self, key: str, value: bool) -> None:
        selected = [item for item in self.config.get("published_widgets", []) if item != key]
        if value:
            selected.append(key)
        self._set("published_widgets", selected)

    def _network_hosts(self) -> list[str]:
        hosts: list[str] = []

        def add(address: str) -> None:
            if address and not address.startswith("127.") and address not in hosts:
                hosts.append(address)

        # O connect UDP não envia dados; ele apenas pede ao sistema o endereço
        # escolhido para a rota de saída ativa. Isso evita priorizar Hyper-V,
        # VPN ou adaptadores virtuais sobre o Wi-Fi/Ethernet em uso.
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(("8.8.8.8", 80))
                add(str(probe.getsockname()[0]))
        except OSError:
            pass
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                address = str(info[4][0])
                add(address)
        except OSError:
            pass
        try:
            addresses = socket.gethostbyname_ex(socket.gethostname())[2]
            for address in addresses:
                add(address)
        except OSError:
            pass
        if not hosts:
            hosts.append("127.0.0.1")
        return sorted(hosts)

    def _base_urls(self) -> list[str]:
        port = _safe_int(self.config.get("port", 8765), 8765)
        bases = [f"http://{host}:{port}" for host in self._network_hosts()]
        mdns_url = f"http://sectorflow.local:{port}"
        if mdns_url not in bases:
            bases.append(mdns_url)
        return bases

    def _refresh_links(self) -> None:
        bases = self._base_urls()
        primary = bases[0]
        if self.dashboard_line is not None:
            self.dashboard_line.setText(primary + "/")
            self.dashboard_line.setToolTip("Links alternativos: " + ", ".join(bases[1:]))
        selected = set(self.config.get("published_widgets", []))
        for key, (line, button) in self.url_rows.items():
            line.setText(f"{primary}/widget/{key}")
            active = key in selected
            line.setEnabled(active)
            button.setEnabled(active)
            line.setToolTip(
                tr("URL ativa para OBS") if active
                else tr("Ative Publicar para liberar esta URL")
            )

    def _copy_dashboard_url(self) -> None:
        if self.dashboard_line is None:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.dashboard_line.text())

    def _copy_url(self, key: str) -> None:
        line, _button = self.url_rows[key]
        if not line.isEnabled():
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(line.text())

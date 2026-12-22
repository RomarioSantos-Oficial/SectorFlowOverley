"""Aba Relatório pós-corrida (antes da aba Voltas).

Pedido da Joana (2026-12-22): relatório em aba própria, sempre
analisando as corridas que o piloto quiser, com a configuração na
aba própria. As voltas são gravadas pelo LapRecorder no mesmo banco
local das melhores voltas; aqui só lê e analisa.
"""
from __future__ import annotations

import time
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGridLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.i18n import tr
from src.laps.archive import LapArchiveStore
from src.laps.race_report import (
    SESSION_KIND_LABELS,
    analyze_race,
    normalize_report_settings,
)


class RaceReportPage(QWidget):
    def __init__(
        self,
        store: LapArchiveStore,
        owner_key: str,
        get_settings: Callable[[], dict[str, Any]],
        set_settings: Callable[[dict[str, Any]], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self._owner_key = owner_key
        self._get_settings = get_settings
        self._set_settings = set_settings
        self._build_ui()
        self.refresh()

    # -- construção ---------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        self.report_status = QLabel(
            tr(
                "Cada sessão é gravada automaticamente e analisada "
                "aqui: ritmo, consistência, setores, pit e posição."
            )
        )
        self.report_status.setWordWrap(True)
        root.addWidget(self.report_status)

        # Configuração do relatório, na aba própria.
        config_row = QHBoxLayout()
        config_row.setSpacing(8)
        self.record_all_button = self._toggle_button(
            "Gravar todas as sessões",
            "Ligado: treino, qualificação e corrida entram no "
            "relatório. Desligado: só corrida.",
        )
        self.include_pit_button = self._toggle_button(
            "Pit na média",
            "Incluir voltas de pit na média e no ritmo do relatório.",
        )
        self.include_invalid_button = self._toggle_button(
            "Inválidas na média",
            "Incluir voltas inválidas na média e no ritmo do relatório.",
        )
        for button in (
            self.record_all_button,
            self.include_pit_button,
            self.include_invalid_button,
        ):
            button.toggled.connect(self._settings_changed)
            config_row.addWidget(button)
        keep_label = QLabel(tr("Guardar corridas:"))
        config_row.addWidget(keep_label)
        self.keep_spin = QSpinBox()
        self.keep_spin.setRange(1, 500)
        self.keep_spin.setToolTip(
            tr("Quantas sessões ficam guardadas no histórico do relatório.")
        )
        self.keep_spin.valueChanged.connect(self._settings_changed)
        config_row.addWidget(self.keep_spin)
        config_row.addStretch(1)
        root.addLayout(config_row)

        pick_row = QHBoxLayout()
        pick_row.setSpacing(8)
        pick_label = QLabel(tr("Corrida:"))
        pick_row.addWidget(pick_label)
        self.session_combo = QComboBox()
        self.session_combo.setProperty("_sf_i18n_skip", True)
        self.session_combo.currentIndexChanged.connect(self._show_selected)
        pick_row.addWidget(self.session_combo, 1)
        self.refresh_button = QPushButton(tr("Atualizar"))
        self.refresh_button.clicked.connect(self.refresh)
        pick_row.addWidget(self.refresh_button)
        self.delete_button = QPushButton(tr("Excluir corrida"))
        self.delete_button.clicked.connect(self._delete_selected)
        pick_row.addWidget(self.delete_button)
        root.addLayout(pick_row)

        self.summary_label = QLabel("")
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        root.addWidget(self.summary_label)

        headers = (
            "Volta", "Tempo", "S1", "S2", "S3", "Posição",
            "Classe", "Pit", "Inválida",
        )
        self.laps_table = QTableWidget(0, len(headers))
        self.laps_table.setHorizontalHeaderLabels(
            [tr(value) for value in headers]
        )
        self.laps_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.laps_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.laps_table.verticalHeader().setVisible(False)
        self.laps_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.laps_table.horizontalHeader().setStretchLastSection(True)
        self.laps_table.setAlternatingRowColors(True)
        root.addWidget(self.laps_table, 1)
        self._sync_setting_controls()

    @staticmethod
    def _toggle_button(text: str, tooltip: str) -> QPushButton:
        button = QPushButton(tr(text))
        button.setObjectName("toolbarButton")
        button.setCheckable(True)
        button.setToolTip(tr(tooltip))
        return button

    # -- configuração ---------------------------------------------------
    def _sync_setting_controls(self) -> None:
        settings = normalize_report_settings(self._get_settings())
        for button, key in (
            (self.record_all_button, "record_all_sessions"),
            (self.include_pit_button, "include_pit_laps"),
            (self.include_invalid_button, "include_invalid_laps"),
        ):
            button.blockSignals(True)
            button.setChecked(bool(settings[key]))
            button.blockSignals(False)
        self.keep_spin.blockSignals(True)
        self.keep_spin.setValue(int(settings["keep_sessions"]))
        self.keep_spin.blockSignals(False)

    def _settings_changed(self, *_args: Any) -> None:
        self._set_settings({
            "record_all_sessions": self.record_all_button.isChecked(),
            "include_pit_laps": self.include_pit_button.isChecked(),
            "include_invalid_laps": self.include_invalid_button.isChecked(),
            "keep_sessions": self.keep_spin.value(),
        })
        self._show_selected()

    # -- dados ----------------------------------------------------------
    def refresh(self) -> None:
        selected = str(self.session_combo.currentData() or "")
        sessions = self.store.race_sessions(self._owner_key)
        self.session_combo.blockSignals(True)
        self.session_combo.clear()
        for session in sessions:
            when = time.strftime(
                "%d/%m %H:%M", time.localtime(session.started_at)
            ) if session.started_at else ""
            label = " · ".join(
                part for part in (
                    when,
                    tr(SESSION_KIND_LABELS.get(session.kind, "Sessão")),
                    session.track,
                    session.car_model,
                    f"{session.lap_count} {tr('voltas')}",
                ) if part
            )
            self.session_combo.addItem(label, session.session_key)
        index = self.session_combo.findData(selected)
        self.session_combo.setCurrentIndex(max(0, index))
        self.session_combo.blockSignals(False)
        self.delete_button.setEnabled(bool(sessions))
        if not sessions:
            self.report_status.setText(
                tr(
                    "Ainda não há corrida gravada. Entre numa sessão "
                    "no LMU e complete voltas: o relatório aparece "
                    "aqui automaticamente."
                )
            )
        self._show_selected()

    @staticmethod
    def _format_time(seconds: float | None) -> str:
        if not seconds or seconds <= 0:
            return "—"
        minutes, remainder = divmod(float(seconds), 60.0)
        if minutes >= 1:
            return f"{int(minutes)}:{remainder:06.3f}"
        return f"{remainder:.3f}"

    @staticmethod
    def _format_delta(seconds: float | None) -> str:
        if seconds is None:
            return "—"
        return f"{seconds:+.3f}s"

    def _show_selected(self, *_args: Any) -> None:
        session_key = str(self.session_combo.currentData() or "")
        laps = self.store.race_laps(session_key) if session_key else []
        settings = normalize_report_settings(self._get_settings())
        report = analyze_race(laps, settings)
        if not laps:
            self.summary_label.setText("")
            self.laps_table.setRowCount(0)
            return
        worst = report["worst_sector"]
        lines = [
            tr("Voltas: {total} · limpas na média: {clean} · "
               "pit: {pit} · inválidas: {invalid}").format(
                total=report["laps_total"],
                clean=report["laps_clean"],
                pit=report["pit_laps"],
                invalid=report["invalid_laps"],
            ),
            tr("Melhor volta: {best} (volta {number}) · média: "
               "{average} · mediana: {median} · consistência: "
               "{consistency}").format(
                best=self._format_time(report["best_lap"]),
                number=report["best_lap_number"] or "—",
                average=self._format_time(report["average_lap"]),
                median=self._format_time(report["median_lap"]),
                consistency=(
                    f"{report['consistency_s']:.3f}s"
                    if report["consistency_s"] is not None else "—"
                ),
            ),
            tr("Teórica (melhores setores): {theoretical} · "
               "setor que mais vaza: {worst}").format(
                theoretical=self._format_time(report["theoretical_lap"]),
                worst=f"S{worst}" if worst else "—",
            ),
            tr("Ritmo 1ª metade: {first} · 2ª metade: {second} · "
               "tendência: {trend}").format(
                first=self._format_time(report["pace_first_half"]),
                second=self._format_time(report["pace_second_half"]),
                trend=self._format_delta(report["pace_trend_s"]),
            ),
            tr("Posição: largada {start} · melhor {best} · "
               "chegada {end} (classe {class_end}) · "
               "penalidades: {penalties}").format(
                start=report["position_start"] or "—",
                best=report["position_best"] or "—",
                end=report["position_end"] or "—",
                class_end=report["position_class_end"] or "—",
                penalties=report["penalties_end"],
            ),
        ]
        self.summary_label.setText("\n".join(lines))
        self.laps_table.setRowCount(len(laps))
        for row, lap in enumerate(laps):
            values = (
                lap.lap_number,
                self._format_time(lap.lap_seconds),
                self._format_time(lap.sector1),
                self._format_time(lap.sector2),
                self._format_time(lap.sector3),
                lap.position or "—",
                lap.position_in_class or "—",
                tr("Sim") if lap.pit else "",
                tr("Sim") if lap.invalid else "",
            )
            for column, value in enumerate(values):
                self.laps_table.setItem(
                    row, column, QTableWidgetItem(str(value))
                )

    def _delete_selected(self) -> None:
        session_key = str(self.session_combo.currentData() or "")
        if not session_key:
            return
        answer = QMessageBox.question(
            self,
            tr("Excluir corrida do relatório"),
            tr(
                "Excluir esta corrida do relatório? As melhores "
                "voltas de referência não são alteradas."
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self.store.delete_race_session(session_key):
            self.refresh()

    def retranslate(self) -> None:
        self._sync_setting_controls()
        self.refresh()

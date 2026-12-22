from __future__ import annotations
from typing import Any
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from src.widget.standings.standings_widget import StandingsWidget


class RelativeWidget(StandingsWidget):
    # Mantém a ordem anterior do Relative. A mudança de posição do PIT e da
    # bandeira de chegada foi aprovada somente para o STR.
    FINISH_FLAG_IN_STATUS_COLUMN = False
    BORROW_INACTIVE_PIT_FOR_DRIVER = False
    BRAND_CELL_BLACK_BACKGROUND = True
    BRAND_LOGO_FILL_WIDTH = False
    LEGEND_IN_CATEGORY_HEADER = False
    # Sem escadinha no Relative: só a cor do bloco de posição muda.
    STAIR_ANIMATION = False
    BASE_COLUMNS = (
        ("position", 46.0),
        ("change", 60.0),
        ("flag", 62.5),
        ("badge", 66.0),
        ("driver", 180.0),  # mesmo padrão do editor, como no Standings
        ("brand", 72.0),
        ("number", 58.0),
        ("pit", 118.0),
        ("interval", 100.0),
        ("delta", 90.0),
        ("gap", 100.0),
        ("tyre", 76.0),
        ("energy", 105.0),
        ("damage", 80.0),
        ("track_limits", 88.0),
        ("penalty", 90.0),
    )

    def __init__(self, widget_id: str, config: dict[str, Any], parent=None, **shared) -> None:
        config["relative_mode"] = True
        config["show_laps"] = False
        config["show_best_lap"] = False
        config["show_last_lap"] = False
        super().__init__(widget_id, config, parent, **shared)
        self.setWindowTitle("Sector Flow Drive - Relative")

    def update_config(self, config: dict[str, Any]) -> None:
        config["relative_mode"] = True
        config["show_laps"] = False
        config["show_best_lap"] = False
        config["show_last_lap"] = False
        super().update_config(config)

    @staticmethod
    def _relative_name_tone(
        row,
        player,
        session_type: str,
        track_length_m: float,
    ) -> str:
        """Classifica a diferença de voltas somente durante uma corrida.

        Regra da Joana: quem vai dar uma volta já aparece na cor de
        "vai dar volta" (vermelho por padrão) mesmo atrás fisicamente,
        antes de ultrapassar, e quem vai receber a volta já aparece
        na cor de "vai receber volta" (azul por padrão) mesmo na
        frente fisicamente. As cores foram invertidas a pedido dela
        e são editáveis no editor do Relative. Mesma
        volta de verdade continua na cor normal.

        A relação oficial de voltas atrás do líder decide quando ela
        existe: um Hypercar com 11 voltas concluídas atrás de um GT3
        ainda na volta 11 já está dando a volta, embora o progresso
        total dele seja 0,9 volta e não 1,0 — esperar o progresso
        fechar 1,0 só pintava depois da ultrapassagem. Sem o dado
        oficial, vale o progresso completo (voltas concluídas +
        fração da volta): diferença de voltas concluídas com pelo
        menos meia volta de progresso já é volta sendo dada/recebida,
        enquanto cruzar a linha logo à frente (progresso quase igual,
        só a volta concluída virando) continua mesma volta.

        O dado oficial nunca pode inverter a cor contra as voltas
        concluídas e o progresso: no print da Joana os líderes P1/P2,
        uma volta de progresso à frente e atrás fisicamente com gap
        +50.2, pintaram vermelhos porque a relação oficial chegou
        contraditória com as voltas concluídas deles. Quando oficial
        e voltas concluídas discordam, valem voltas concluídas +
        progresso (com limiar menor, pois a classificação confirma:
        quem está à frente na classificação e atrás fisicamente no
        meio da pista está uma volta de progresso à frente).
        """
        if session_type != "Race" or row.is_player:
            return "normal"

        try:
            row_behind_leader = int(row.laps_behind_leader)
            player_behind_leader = int(player.laps_behind_leader)
        except (TypeError, ValueError, OverflowError):
            row_behind_leader = player_behind_leader = 0
        official_relation = 0
        if row_behind_leader >= 0 and player_behind_leader >= 0:
            official_relation = player_behind_leader - row_behind_leader

        try:
            track_length = float(track_length_m or 0.0)
            row_laps = max(0, int(row.laps))
            player_laps = max(0, int(player.laps))
            row_fraction = player_fraction = 0.0
            if track_length > 1.0:
                row_fraction = max(
                    0.0,
                    min(1.0, float(row.lap_distance_m or 0.0) / track_length),
                )
                player_fraction = max(
                    0.0,
                    min(1.0, float(player.lap_distance_m or 0.0) / track_length),
                )
                progress_delta = (
                    row_laps + row_fraction
                    - player_laps - player_fraction
                )
            else:
                progress_delta = float(row_laps - player_laps)
        except (TypeError, ValueError, OverflowError):
            return "normal"

        completed_delta = row_laps - player_laps

        # Progresso forte decide sozinho, sem depender do oficial.
        if completed_delta >= 1 and progress_delta >= 0.5:
            return "ahead"
        if completed_delta <= -1 and progress_delta <= -0.5:
            return "behind"

        # Oficial consistente com as voltas concluídas: inclui o
        # efeito cascata (líder já deu a volta no jogador, este carro
        # ainda não, voltas concluídas iguais) pintando antes da
        # ultrapassagem.
        if official_relation >= 1 and completed_delta >= 0:
            return "ahead"
        if official_relation <= -1 and completed_delta <= 0:
            return "behind"

        # Oficial contraditório com as voltas concluídas (print dos
        # líderes vermelhos): ele é descartado e valem voltas
        # concluídas + progresso, com limiar de um quarto de volta
        # para não pintar quem só cruzou a linha logo à frente.
        if completed_delta >= 1 and progress_delta >= 0.25:
            return "ahead"
        if completed_delta <= -1 and progress_delta <= -0.25:
            return "behind"

        # Classificação + posição física no meio da pista também
        # provam a volta de diferença mesmo com voltas/oficial
        # atrasados: à frente na classificação e atrás fisicamente
        # (longe da linha) só acontece uma volta de progresso à
        # frente; o inverso, uma volta atrás. Perto da linha
        # (diferença de fração perto de 1) é só cruzamento.
        try:
            row_position = int(getattr(row, "overall_position", 0) or 0)
            player_position = int(
                getattr(player, "overall_position", 0) or 0
            )
        except (TypeError, ValueError, OverflowError):
            row_position = player_position = 0
        if row_position > 0 and player_position > 0 and track_length > 1.0:
            fraction_gap = player_fraction - row_fraction
            if row_position < player_position and 0.25 <= fraction_gap <= 0.75:
                return "ahead"
            if row_position > player_position and -0.75 <= fraction_gap <= -0.25:
                return "behind"
        return "normal"

    def _driver_name_color(self, row, colors: dict[str, Any]) -> QColor:
        normal = QColor(colors.get("text", "#FFFFFF"))
        if row.is_player or self.view.session_type != "Race":
            return normal

        player = next(
            (
                candidate
                for category in self.view.categories
                for candidate in category.rows
                if candidate.is_player
            ),
            None,
        )
        if player is None:
            return normal

        tone = self._relative_name_tone(
            row,
            player,
            self.view.session_type,
            float(getattr(self.session, "track_length_m", 0.0) or 0.0),
        )
        if tone == "ahead":
            return QColor(str(colors.get("relative_lapping_name", "#F04452")))
        if tone == "behind":
            return QColor(str(colors.get("relative_lapped_name", "#268CFF")))
        return normal

    def _enabled_columns(self) -> dict[str, bool]:
        enabled = super()._enabled_columns()
        enabled.update({"laps": False, "best": False, "last": False, "interval": False, "gap": True})
        return enabled

    def _desired_content_height(self) -> int:
        desired = super()._desired_content_height()
        category_count = len(self.view.categories)
        # A lista Relative nao desenha cabecalho nem espacamento entre blocos.
        # Remove exatamente a altura que a classe-base reservou para esses
        # elementos, usando as mesmas metricas do desenho.
        category_height = self._category_header_height()
        category_gap = max(2.0, 7.0 * self._scale)
        unused_height = (category_height + category_gap) * category_count
        return max(self.minimumHeight(), round(desired - unused_height))

    def _draw_categories(self, painter: QPainter, rect: QRectF) -> float:
        """Relative não possui cabeçalho de categoria."""
        y = rect.top()
        row_height = self._row_height()  # altura uniforme da base
        legend_height = self._legend_height()
        for category_index, category in enumerate(self.view.categories):
            if self._bool("show_column_legend") and category_index == 0:
                if y + legend_height > rect.bottom():
                    break
                self._draw_legend(painter, QRectF(rect.left(), y, rect.width(), legend_height))
                y += legend_height
            rows_top = y
            placed = []
            clipped = False
            for row in category.rows:
                if y + row_height > rect.bottom():
                    clipped = True
                    break
                placed.append(
                    (row, y, self._row_animation_offset(row, row_height))
                )
                y += row_height
            rows_bottom = y
            for row, row_y, offset in placed:
                if offset == 0.0:
                    self._draw_row(
                        painter,
                        QRectF(rect.left(), row_y, rect.width(), row_height),
                        row,
                        category,
                    )
            for row, row_y, offset in placed:
                if offset != 0.0:
                    painter.save()
                    painter.setClipRect(
                        QRectF(
                            0.0,
                            rows_top,
                            float(self.width()),
                            max(0.0, rows_bottom - rows_top),
                        )
                    )
                    self._draw_row(
                        painter,
                        QRectF(
                            rect.left(),
                            row_y + offset,
                            rect.width(),
                            row_height,
                        ),
                        row,
                        category,
                    )
                    painter.restore()
            if clipped:
                self._draw_clipped_notice(
                    painter,
                    QRectF(rect.left(), max(rect.top(), rect.bottom()-row_height), rect.width(), row_height),
                )
                return y - rect.top()
        return y - rect.top()

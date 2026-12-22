from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QPoint,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QBrush,
    QMouseEvent,
    QPaintEvent,
    QPainter,
    QPen,
    QPolygonF,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.i18n import tr
from src.widget.base.style import resolve_tokens

from .flags_logic import FlagsLogic
from .flags_models import (
    FlagCar,
    FlagsSnapshot,
)
from src.widget.base.config_defaults import config_bool
from src.widget.base.text_fit import (
    clamp_geometry,
    common_fit_factor,
    measure_text_width,
    resize_width_from_delta,
)
from src.ui.performance import (
    StructuralGate,
    set_stylesheet_if_changed,
    structural_signature,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class RadarWidget(QWidget):
    """
    Radar idêntico ao desenho de referência, mas responsivo.

    Tamanho base 400x300, reduzido por padrao para cerca de
    metade do tamanho linear (uns 30% da area), como a Joana
    pediu: o radar estava gigante e vazio. O percentual e
    editavel no editor ("Tamanho do radar"); carro, linhas
    LS/RS, tracejado central e rotulos mantem o tamanho da
    escala do cartao para continuar legiveis.
    """

    BASE_WIDTH = 400
    BASE_HEIGHT = 300

    def __init__(
        self,
        parent: QWidget | None = None,
        is_blue_radar: bool = False,
    ) -> None:
        super().__init__(parent)
        self.is_blue_radar = is_blue_radar
        self.cars_data: list[FlagCar] = []
        self.player_is_yellow_hazard = False
        self.ui_scale = 1.0
        self.background_color = QColor("#000000")
        self.line_color = QColor("#FFFFFF")
        self.text_color = QColor("#FFFFFF")
        # Linhas LS/RS bem afastadas do centro: pista larga, com
        # margem fora das linhas para mostrar carro fora da pista.
        self.track_half_width_fraction = 0.41
        self.show_player_marker = False
        self.yellow_color = QColor("#FFEA00")
        self.blue_color = QColor("#1E88E5")
        # Fracao do tamanho base do radar (0.50 = cerca de 30%
        # da area original). Editavel no editor das Flags.
        self.size_fraction = 0.50
        self.setSizePolicy(
            QSizePolicy.Policy.Fixed,
            QSizePolicy.Policy.Fixed,
        )
        self.set_ui_scale(1.0)

    def set_ui_scale(
        self,
        scale: float,
    ) -> None:
        self.ui_scale = max(
            0.20,
            min(2.50, float(scale)),
        )
        self._apply_fixed_size()
        self.update()

    def _apply_fixed_size(self) -> None:
        # Minimo que ainda comporta LS/RS inteiros e legiveis
        # fora das linhas, mesmo com o overlay no menor tamanho
        # e o radar em 30% no editor.
        self.setFixedSize(
            max(
                56,
                round(
                    self.BASE_WIDTH
                    * self.ui_scale
                    * self.size_fraction
                ),
            ),
            max(
                42,
                round(
                    self.BASE_HEIGHT
                    * self.ui_scale
                    * self.size_fraction
                ),
            ),
        )

    def update_radar_data(
        self,
        cars: list[FlagCar],
        player_is_yellow_hazard: bool = False,
    ) -> None:
        self.cars_data = list(cars)
        self.player_is_yellow_hazard = bool(player_is_yellow_hazard)
        self.update()

    def set_appearance(self, config: dict[str, Any]) -> None:
        colors = config.get("colors", {})
        if not isinstance(colors, dict):
            colors = {}
        self.background_color = QColor(colors.get("radar_background", "#000000"))
        self.line_color = QColor(colors.get("radar_line", "#FFFFFF"))
        self.text_color = QColor(colors.get("radar_text", "#FFFFFF"))
        try:
            percent = float(config.get("track_half_width_percent", 41.0))
        except (TypeError, ValueError):
            percent = 41.0
        # Pista um pouco mais larga (pedido da Joana): o minimo
        # aplicado sobe para 40%, mesmo com config antiga em 38%.
        self.track_half_width_fraction = max(0.40, min(0.44, percent / 100.0))
        self.show_player_marker = config_bool(
            config.get("show_player_marker", False), False
        )
        self.yellow_color = QColor(colors.get("yellow_bg", "#FFEA00"))
        self.blue_color = QColor(colors.get("blue_bg", "#1E88E5"))
        try:
            size_percent = float(config.get("radar_size_percent", 50.0))
        except (TypeError, ValueError):
            size_percent = 55.0
        self.size_fraction = max(0.30, min(1.00, size_percent / 100.0))
        self._apply_fixed_size()
        self.update()

    def lane_positions(self, width: float) -> tuple[float, float]:
        center = width / 2.0
        half = width * self.track_half_width_fraction
        return center - half, center + half

    def car_size(self) -> tuple[float, float]:
        scale = self.ui_scale
        return max(4.0, 10.0 * scale), max(9.0, 20.0 * scale)

    def car_margin(self) -> float:
        """Metade do carro + anel + folga: nada corta na borda."""
        car_width, _ = self.car_size()
        ring = max(2.0, 2.6 * self.ui_scale)
        return car_width / 2.0 + ring + 1.0

    @staticmethod
    def lane_label_font(width: float) -> QFont:
        """Fonte de LS/RS proporcional ao radar real.

        Antes a fonte e a caixa dos rotulos seguiam a escala do
        cartao com pisos fixos (10px/20px): com o overlay pequeno
        ou o radar reduzido no editor, os pisos empurravam LS/RS
        para dentro das linhas e eles quebravam conforme o
        tamanho. Agora tudo deriva da largura real do radar.
        """
        font = QFont()
        font.setPixelSize(max(6, min(42, round(width * 0.085))))
        font.setBold(True)
        return font

    def lane_label_rects(
        self, width: float, height: float
    ) -> tuple[QRectF, QRectF]:
        """LS/RS embaixo da pista, fora das linhas, maiores.

        Ficam abaixo do fim das linhas (a pista termina antes
        deles), com o centro sempre fora da linha do seu lado e
        a caixa inteira dentro do radar, em qualquer tamanho do
        overlay e qualquer percentual do radar no editor.
        """
        left_lane, right_lane = self.lane_positions(width)
        font = self.lane_label_font(width)
        metrics = QFontMetricsF(font)
        text_w = max(
            metrics.horizontalAdvance("LS"),
            metrics.horizontalAdvance("RS"),
        )
        label_w = min(width, text_w + 2.0)
        label_h = min(height, font.pixelSize() * 1.35)
        gap = max(1.0, width * 0.01)
        y = max(0.0, height - label_h - 1.0)
        left_rect = QRectF(
            max(0.0, min(width - label_w, left_lane - gap - label_w)),
            y, label_w, label_h,
        )
        right_rect = QRectF(
            max(0.0, min(width - label_w, right_lane + gap)),
            y, label_w, label_h,
        )
        return left_rect, right_rect

    def track_bottom(self, height: float) -> float:
        """Onde as linhas da pista terminam, acima de LS/RS."""
        # Radar e 4:3, entao a altura estima a mesma fonte que
        # lane_label_rects calcula pela largura.
        font_px = max(6, min(42, round(height * 4.0 / 3.0 * 0.085)))
        label_h = font_px * 1.35
        return max(8.0, height - label_h - 2.0)

    def car_x(self, car: FlagCar, width: float) -> float:
        """Posicao lateral absoluta na pista, estavel nas curvas.

        O centro do radar e o centro da pista e LS/RS sao as bordas
        reais (mTrackEdge). Nao subtrai a posicao lateral da
        jogadora: era isso que fazia um carro parado fora da pista
        trocar de lado quando ela fazia a curva ou mudava de faixa.
        Dentro da pista fica entre as linhas; fora, alem da linha
        do lado correspondente.
        """
        edge = abs(float(car.track_edge_m))
        if edge > 0.5:
            ratio = float(car.path_lateral_m) / edge
        elif abs(float(car.path_lateral_m)) > 0.001:
            ratio = float(car.path_lateral_m) / 7.0
        else:
            # Fonte sem posicao na pista (preview antigo): usa a
            # posicao fisica apenas como fallback.
            ratio = float(car.raw_pos_x) / 7.0
        # Fora da pista usa o espaco todo ate a borda do radar,
        # sem cortar o carro: o limite e a borda menos a margem
        # do carro com anel, nao um teto fixo de razao.
        usable_half = max(1.0, width / 2.0 - self.car_margin())
        max_ratio = usable_half / max(
            1.0, width * self.track_half_width_fraction
        )
        ratio = max(-max_ratio, min(max_ratio, ratio))
        return width / 2.0 + ratio * width * self.track_half_width_fraction

    @staticmethod
    def car_track_distance(car: FlagCar) -> float:
        """Distancia ao longo da pista: + a frente, - atras.

        Nao usa a projecao fisica em relacao ao carro da jogadora,
        que gira junto com ela nas curvas e fazia o causador variar
        de lado/posicao no radar.
        """
        if abs(float(car.distance)) > 0.001:
            return float(car.distance)
        return -float(car.raw_pos_y)

    def sizeHint(self) -> QSize:
        return QSize(
            max(
                56,
                round(
                    self.BASE_WIDTH
                    * self.ui_scale
                    * self.size_fraction
                ),
            ),
            max(
                42,
                round(
                    self.BASE_HEIGHT
                    * self.ui_scale
                    * self.size_fraction
                ),
            ),
        )

    def paintEvent(
        self,
        event: QPaintEvent,
    ) -> None:
        del event

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        width = float(self.width())
        height = float(self.height())
        center_x = width / 2.0
        center_y = height / 2.0
        scale = self.ui_scale
        max_radar_distance = max(
            140.0,
            max(
                (abs(self.car_track_distance(car)) for car in self.cars_data),
                default=0.0,
            ) * 1.08,
        )

        # Fundo simples preto (editavel) e pista larga: LS/RS sao as
        # bordas reais da pista, bem afastadas do meio, com margem
        # dos dois lados para o carro fora da pista aparecer fora
        # da linha, como no exemplo simples da Joana.
        painter.fillRect(self.rect(), self.background_color)
        left_lane, right_lane = self.lane_positions(width)
        painter.setPen(QPen(self.line_color, max(1.0, 2.5 * scale)))
        track_bottom = self.track_bottom(height)
        painter.drawLine(QPointF(left_lane, 0.0), QPointF(left_lane, track_bottom))
        painter.drawLine(QPointF(right_lane, 0.0), QPointF(right_lane, track_bottom))
        center_pen = QPen(self.line_color, max(1.0, 1.8 * scale))
        center_pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(center_pen)
        painter.drawLine(QPointF(center_x, 0.0), QPointF(center_x, track_bottom))

        painter.setFont(self.lane_label_font(width))
        painter.setPen(QPen(self.text_color))
        # LS/RS embaixo da pista, fora das linhas e maiores,
        # como a Joana pediu.
        left_label, right_label = self.lane_label_rects(width, height)
        painter.drawText(
            left_label,
            Qt.AlignmentFlag.AlignCenter,
            "LS",
        )
        painter.drawText(
            right_label,
            Qt.AlignmentFlag.AlignCenter,
            "RS",
        )

        car_width, car_height = self.car_size()
        car_radius = max(1.0, 3.0 * scale)

        if self.show_player_marker:
            # Opcional no editor; por padrao nao aparece. Quando
            # ligado, e um marcador claro no centro da pista, nao o
            # carro preto antigo.
            painter.setBrush(
                QBrush(
                    self.yellow_color
                    if self.player_is_yellow_hazard
                    else QColor(245, 245, 245)
                )
            )
            painter.setPen(QPen(QColor(0, 0, 0, 220), max(0.8, 1.2 * scale)))
            painter.drawRoundedRect(
                QRectF(
                    center_x - car_width / 2,
                    center_y - car_height / 2,
                    car_width,
                    car_height,
                ),
                car_radius,
                car_radius,
            )

        for car in self.cars_data:
            # Horizontal: posicao absoluta na pista (LS/RS = bordas).
            # Vertical: distancia ao longo da pista. Nenhum dos dois
            # gira com o carro da jogadora nas curvas, entao o lado
            # do causador nao troca nem fica variando.
            pos_x = self.car_x(car, width)
            pos_y = center_y - self.car_track_distance(car) * (
                height / 2.0 / max_radar_distance
            )
            margin = self.car_margin()
            pos_x = max(margin, min(width - margin, pos_x))
            pos_y = max(
                car_height / 2 + max(2.0, 2.6 * scale),
                min(
                    track_bottom - car_height / 2 - max(2.0, 2.6 * scale),
                    pos_y,
                ),
            )

            car_color = (
                self.blue_color
                if (self.is_blue_radar or car.is_blue_context)
                else self.yellow_color
            )

            if car.radar_order == 1:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(
                    QPen(QColor(255, 255, 255, 240), max(1.2, 1.8 * scale))
                )
                ring = max(2.0, 2.6 * scale)
                painter.drawRoundedRect(
                    QRectF(
                        pos_x - car_width / 2 - ring,
                        pos_y - car_height / 2 - ring,
                        car_width + 2 * ring,
                        car_height + 2 * ring,
                    ),
                    car_radius + ring,
                    car_radius + ring,
                )
            painter.setBrush(QBrush(car_color))
            painter.setPen(QPen(QColor(0, 0, 0, 220), max(0.8, 1.2 * scale)))
            # Icone sempre em pe, alinhado a pista: a orientacao em
            # relacao a jogadora mudava a cada curva e fazia o carro
            # rodado parecer trocar de lado.
            painter.drawRoundedRect(
                QRectF(
                    pos_x - car_width / 2,
                    pos_y - car_height / 2,
                    car_width,
                    car_height,
                ),
                car_radius,
                car_radius,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(255, 255, 255, 230)))
            painter.drawPolygon(
                QPolygonF(
                    (
                        QPointF(pos_x - car_width * 0.28, pos_y - car_height * 0.22),
                        QPointF(pos_x, pos_y - car_height * 0.48),
                        QPointF(pos_x + car_width * 0.28, pos_y - car_height * 0.22),
                    )
                )
            )


class FlagsWidget(QWidget):
    """
    Mesma janela do arquivo de referência, agora totalmente responsiva.

    A largura controla proporcionalmente:
    - letras;
    - cápsulas;
    - margens;
    - bordas;
    - radar;
    - carros;
    - altura total da janela.
    """

    geometry_changed = Signal(
        str,
        float,
        float,
        float,
        float,
    )
    selected = Signal(str)

    BASE_WIDTH = 420.0
    BASE_FONT_SIZE = 16.0
    MINIMUM_WIDTH = 110

    def __init__(
        self,
        widget_id: str,
        config: dict[str, Any],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.widget_id = widget_id
        self.config = config
        self.logic = FlagsLogic(config)
        self.snapshot = FlagsSnapshot()

        self.edit_mode = False
        self.yellow_ativa = False
        self.blue_ativa = False
        self.green_ativa = False
        self.widget_visivel = False
        # O OverlayManager inicia fora de uma sessão; o widget só pode voltar
        # a abrir quando receber explicitamente set_session_active(True).
        self._session_active = False
        self.tempo_ultima_ativacao = 0.0
        self.ultimo_timestamp = 0

        self._dragging = False
        self._resizing = False
        self._drag_offset = QPoint()
        self._resize_start_global = QPoint()
        self._resize_start_width = 0
        self._resize_start_height = 0

        self._responsive_scale = 1.0
        self._metrics_pending = False
        self._metrics_gate = StructuralGate()
        self._fitting = False

        self.setWindowTitle(
            "Sector Flow Drive - Flags V3"
        )
        self.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground,
            True,
        )
        self.setMinimumWidth(self.MINIMUM_WIDTH)
        self.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Fixed,
        )

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(
            0,
            0,
            0,
            0,
        )
        self.main_layout.setSpacing(0)

        self._build_reference_ui()
        self.apply_config()

        self.visibility_timer = QTimer(self)
        self.visibility_timer.timeout.connect(
            self.verificar_visibilidade_widget
        )
        self.visibility_timer.start(100)

    def _build_reference_ui(self) -> None:
        self.yellow_card = QFrame()
        self.yellow_card.setObjectName(
            "YellowCard"
        )
        self.yellow_card.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.yellow_outer = QVBoxLayout(
            self.yellow_card
        )

        # Faixa superior na cor da bandeira, como no exemplo da
        # Joana: posicao na categoria e categoria (ex.: P21 - GT3).
        self.yellow_band_frame, self.yellow_band = (
            self._create_flag_band("YellowBand")
        )
        self.yellow_driver_frame, self.yellow_driver = (
            self._create_info_pill(
                "Piloto",
                "yellow_light",
            )
        )

        self.yellow_distance_frame = QFrame()
        self.yellow_distance_frame.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.yellow_distance_layout = QVBoxLayout(
            self.yellow_distance_frame
        )
        self.yellow_distance_title = self._label(
            "Distância/Tempo",
            title=True,
        )
        self.yellow_distance = self._label(
            "---",
            value=True,
        )
        self.yellow_distance_layout.addWidget(
            self.yellow_distance_title
        )
        self.yellow_distance_layout.addWidget(
            self.yellow_distance
        )

        self.yellow_radar_frame = QFrame()
        self.yellow_radar_layout = QVBoxLayout(
            self.yellow_radar_frame
        )
        self.yellow_radar = RadarWidget(
            is_blue_radar=False
        )
        self.yellow_radar_layout.addWidget(
            self.yellow_radar,
            alignment=Qt.AlignmentFlag.AlignCenter,
        )

        self.yellow_outer.addWidget(
            self.yellow_band_frame
        )
        self.yellow_outer.addWidget(
            self.yellow_driver_frame
        )
        self.yellow_outer.addWidget(
            self.yellow_distance_frame,
        )
        self.yellow_outer.addWidget(
            self.yellow_radar_frame
        )

        self.main_layout.addWidget(
            self.yellow_card
        )
        self.yellow_card.hide()

        self.blue_card = QFrame()
        self.blue_card.setObjectName(
            "BlueCard"
        )
        self.blue_card.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.blue_outer = QVBoxLayout(
            self.blue_card
        )

        self.blue_band_frame, self.blue_band = (
            self._create_flag_band("BlueBand")
        )
        self.blue_driver_frame, self.blue_driver = (
            self._create_info_pill(
                "Piloto",
                "blue_light",
            )
        )

        self.blue_distance_frame = QFrame()
        self.blue_distance_frame.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.blue_distance_layout = QVBoxLayout(
            self.blue_distance_frame
        )
        self.blue_distance_title = self._label(
            "Distância",
            title=True,
        )
        self.blue_distance = self._label(
            "---",
            value=True,
        )
        self.blue_distance_layout.addWidget(
            self.blue_distance_title
        )
        self.blue_distance_layout.addWidget(
            self.blue_distance
        )

        self.blue_radar_frame = QFrame()
        self.blue_radar_layout = QVBoxLayout(
            self.blue_radar_frame
        )
        self.blue_radar = RadarWidget(
            is_blue_radar=True
        )
        self.blue_radar_layout.addWidget(
            self.blue_radar,
            alignment=Qt.AlignmentFlag.AlignCenter,
        )

        self.blue_outer.addWidget(
            self.blue_band_frame
        )
        self.blue_outer.addWidget(
            self.blue_driver_frame
        )
        self.blue_outer.addWidget(
            self.blue_distance_frame,
        )
        self.blue_outer.addWidget(
            self.blue_radar_frame
        )

        self.main_layout.addWidget(
            self.blue_card
        )
        self.blue_card.hide()

        self.green_flag = QLabel(
            "◆ GREEN FLAG ◆"
        )
        self.green_flag.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.green_flag.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.main_layout.addWidget(
            self.green_flag
        )
        self.green_flag.hide()

    def _create_flag_band(
        self,
        object_name: str,
    ) -> tuple[QFrame, QLabel]:
        frame = QFrame()
        frame.setObjectName(object_name)
        frame.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(0)
        label = self._label("---", value=True)
        label.setProperty("flagBand", True)
        layout.addWidget(label)
        frame._flags_layout = layout  # type: ignore[attr-defined]
        return frame, label

    @staticmethod
    def _flag_band_text(alert: Any) -> str:
        category = str(getattr(alert, "category", "") or "").strip()
        position = int(getattr(alert, "position", 0) or 0)
        if position > 0 and category:
            return f"P{position} - {category}"
        if position > 0:
            return f"P{position}"
        return category or "---"

    @staticmethod
    def _contrast_text_color(background: str) -> str:
        color = QColor(background)
        if not color.isValid():
            return "#000000"
        luminance = (
            0.2126 * color.redF()
            + 0.7152 * color.greenF()
            + 0.0722 * color.blueF()
        )
        return "#000000" if luminance > 0.55 else "#FFFFFF"

    def _create_info_pill(
        self,
        title_text: str,
        color_key: str,
    ) -> tuple[QFrame, QLabel]:
        frame = QFrame()
        frame.setProperty(
            "pillColorKey",
            color_key,
        )
        frame.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(
            10,
            6,
            10,
            6,
        )
        layout.setSpacing(1)

        title = self._label(
            title_text,
            title=True,
        )
        value = self._label(
            "---",
            value=True,
        )
        layout.addWidget(title)
        layout.addWidget(value)

        frame._flags_layout = layout  # type: ignore[attr-defined]
        return frame, value

    @staticmethod
    def _label(
        text: str,
        title: bool = False,
        value: bool = False,
    ) -> QLabel:
        label = QLabel(text)
        label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        label.setWordWrap(False)
        # Textos longos não podem impor uma largura mínima ao painel. O Qt
        # recorta o conteúdo quando o usuário escolhe um Flags compacto.
        label.setMinimumWidth(0)
        label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Fixed,
        )

        if title:
            label.setProperty(
                "flagTitle",
                True,
            )

        if value:
            label.setProperty(
                "flagValue",
                True,
            )

        return label

    def apply_config(self) -> None:
        self.logic.update_config(
            self.config
        )
        self.setWindowOpacity(
            max(
                0.10,
                min(
                    1.0,
                    float(
                        self.config.get(
                            "opacity",
                            1.0,
                        )
                    ),
                ),
            )
        )
        self._schedule_responsive_update()

    def update_config(
        self,
        config: dict[str, Any],
    ) -> None:
        self.config = config
        self.apply_config()
        if getattr(self, "edit_mode", False):
            # Trocar o modo de previa no editor reaplica ao vivo.
            self.snapshot = self.logic.preview(
                str(self.config.get("preview_mode", "yellow"))
            )
            self._render_snapshot()

    def apply_normalized_geometry(
        self,
        screen_geometry,
    ) -> None:
        position = self.config.get(
            "position",
            {},
        )
        size = self.config.get(
            "size",
            {},
        )
        scale = max(
            0.35,
            float(
                self.config.get(
                    "scale",
                    1.0,
                )
            ),
        )

        width = max(
            self.minimumWidth(),
            int(
                screen_geometry.width()
                * float(
                    size.get(
                        "width",
                        0.28,
                    )
                )
                * scale
            ),
        )
        x = int(
            screen_geometry.left()
            + screen_geometry.width()
            * float(
                position.get(
                    "x",
                    0.36,
                )
            )
        )
        y = int(
            screen_geometry.top()
            + screen_geometry.height()
            * float(
                position.get(
                    "y",
                    0.08,
                )
            )
        )

        self.setGeometry(*clamp_geometry(
            x, y, width, max(1, int(screen_geometry.height() * float(size.get("height", 0.18)) * scale)),
            screen_geometry.left(), screen_geometry.top(),
            screen_geometry.width(), screen_geometry.height(),
            minimum_width=self.minimumWidth(), minimum_height=1,
        ))
        self._schedule_responsive_update()
        QTimer.singleShot(0, self._fit_content)

    def resizeEvent(
        self,
        event: QResizeEvent,
    ) -> None:
        super().resizeEvent(event)
        self._schedule_responsive_update()

    def _schedule_responsive_update(
        self,
    ) -> None:
        if self._metrics_pending:
            return

        self._metrics_pending = True
        QTimer.singleShot(
            0,
            self._apply_responsive_metrics,
        )

    def _apply_responsive_metrics(
        self,
    ) -> None:
        self._metrics_pending = False
        # Metricas/estilo so reaplicam quando estrutura muda (tamanho,
        # config ou estado azul/amarela/verde), nao a cada update de
        # telemetria com a pista limpa ou o mesmo alerta ativo.
        if not self._metrics_gate.should_apply(
            structural_signature(
                float(self.width()),
                self.config,
                extra=(
                    self.height(),
                    self.blue_ativa,
                    self.yellow_ativa,
                    self.green_ativa,
                    self.edit_mode,
                ),
            )
        ):
            return

        configured_minimum_scale = float(
            self.config.get("responsive_min_scale", 0.21)
        )
        # 0.48 era o padrão antigo e impedia larguras menores que ~220 px.
        # Trate esse valor legado como o novo mínimo para configurações já
        # existentes, sem exigir que o usuário apague o perfil salvo.
        if abs(configured_minimum_scale - 0.48) < 0.0001:
            configured_minimum_scale = 0.20
        minimum_scale = max(0.20, configured_minimum_scale)
        maximum_scale = max(
            minimum_scale,
            float(
                self.config.get(
                    "responsive_max_scale",
                    2.20,
                )
            ),
        )
        internal_scale = max(
            0.25,
            float(
                self.config.get(
                    "internal_scale",
                    1.0,
                )
            ),
        )

        self._responsive_scale = max(
            minimum_scale,
            min(
                maximum_scale,
                (
                    self.width()
                    / self.BASE_WIDTH
                )
                * internal_scale,
            ),
        )
        s = self._responsive_scale

        outer_margin = max(
            1,
            round(5 * s),
        )
        outer_spacing = max(
            1,
            round(5 * s),
        )
        pill_h_margin = max(
            1,
            round(10 * s),
        )
        pill_v_margin = max(
            1,
            round(6 * s),
        )
        distance_h_margin = max(
            1,
            round(20 * s),
        )
        radar_v_margin = max(
            1,
            round(10 * s),
        )

        for outer in (
            self.yellow_outer,
            self.blue_outer,
        ):
            outer.setContentsMargins(
                outer_margin,
                outer_margin,
                outer_margin,
                outer_margin,
            )
            outer.setSpacing(
                outer_spacing
            )

        for frame in (
            self.yellow_band_frame,
            self.yellow_driver_frame,
            self.blue_band_frame,
            self.blue_driver_frame,
        ):
            layout = frame._flags_layout  # type: ignore[attr-defined]
            layout.setContentsMargins(
                pill_h_margin,
                pill_v_margin,
                pill_h_margin,
                pill_v_margin,
            )
            layout.setSpacing(
                max(
                    0,
                    round(1 * s),
                )
            )

        for layout in (
            self.yellow_distance_layout,
            self.blue_distance_layout,
        ):
            layout.setContentsMargins(
                distance_h_margin,
                pill_v_margin,
                distance_h_margin,
                pill_v_margin,
            )
            layout.setSpacing(
                max(
                    0,
                    round(1 * s),
                )
            )

        for layout in (
            self.yellow_radar_layout,
            self.blue_radar_layout,
        ):
            layout.setContentsMargins(
                0,
                radar_v_margin,
                0,
                radar_v_margin,
            )

        show_band = config_bool(
            self.config.get("show_flag_top_band", True), True
        )
        self.yellow_band_frame.setVisible(show_band)
        self.blue_band_frame.setVisible(show_band)
        # Sem nome do piloto nem rotulos: ficam faixa, distancia/
        # tempo/setor e radar, como a Joana pediu.
        self.yellow_driver_frame.hide()
        self.blue_driver_frame.hide()
        self.yellow_distance_title.hide()
        self.blue_distance_title.hide()

        self.yellow_radar.set_ui_scale(s)
        self.blue_radar.set_ui_scale(s)
        self.yellow_radar.set_appearance(self.config)
        self.blue_radar.set_appearance(self.config)
        self._apply_reference_style(s)
        self._elide_pill_labels()

        QTimer.singleShot(
            0,
            self._fit_content,
        )

    def _apply_reference_style(
        self,
        scale: float,
    ) -> None:
        colors = self.config.get(
            "colors",
            {},
        )
        yellow_bg = colors.get(
            "yellow_bg",
            "#FFEA00",
        )
        yellow_light = colors.get(
            "yellow_light",
            "#FFF59D",
        )
        blue_bg = colors.get(
            "blue_bg",
            "#1E88E5",
        )
        blue_light = colors.get(
            "blue_light",
            "#81D4FA",
        )
        green_bg = colors.get(
            "green_bg",
            "#00AA00",
        )
        green_fg = colors.get(
            "green_fg",
            "#FFFFFF",
        )
        radar_bg = colors.get("radar_background", "#000000")
        # Estilo simples de fundo preto (padrao, desligavel no
        # editor): cartao preto, texto branco e a cor da bandeira
        # so na borda/destaque, como o exemplo da Joana. Desligado,
        # volta o cartao colorido anterior com as cores salvas.
        simple = config_bool(
            self.config.get("simple_black_style", True), True
        )
        yellow_card_bg = radar_bg if simple else yellow_bg
        blue_card_bg = radar_bg if simple else blue_bg
        yellow_border = yellow_bg if simple else "rgba(0, 0, 0, 0.85)"
        blue_border = blue_bg if simple else "rgba(0, 0, 0, 0.85)"
        yellow_pill_bg = "#111111" if simple else yellow_light
        blue_pill_bg = "#111111" if simple else blue_light
        label_color = "#FFFFFF" if simple else "#000000"
        green_card_bg = radar_bg if simple else green_bg
        green_text = green_bg if simple else green_fg
        green_border = green_bg if simple else "rgba(0, 0, 0, 0.85)"

        base_font = max(
            1.0,
            float(
                self.config.get(
                    "font_size",
                    self.BASE_FONT_SIZE,
                )
            ),
        )
        title_size = max(
            1,
            round(
                base_font
                * 0.60
                * scale
            ),
        )
        value_size = max(
            1,
            round(
                base_font
                * 0.90
                * scale
            ),
        )
        band_size = max(
            1,
            round(base_font * 1.15 * scale),
        )
        green_size = max(
            1,
            round(
                base_font
                * 1.25
                * scale
            ),
        )
        tokens = resolve_tokens(self.config)
        radius_card = max(
            2,
            round(tokens.border_radius * scale),
        )
        radius_pill = max(
            2,
            round(max(4.0, tokens.border_radius - 4) * scale),
        )
        radius_radar = radius_card
        card_border = max(1, round(2 * scale))
        green_padding_v = max(
            1,
            round(8 * scale),
        )
        green_padding_h = max(
            2,
            round(12 * scale),
        )
        family = str(
            self.config.get(
                "font_name",
                tokens.font_family,
            )
        )
        # Fit por pill medido no texto/fonte reais, com fator
        # comum: os rotulos com politica Ignored so recortavam sem
        # encolher, e fonte diferente/larga cortava categoria,
        # piloto, posicao e distancia.
        def measured(size: int, text: str, spacing: float = 0.0) -> float:
            font = QFont(family)
            font.setBold(True)
            font.setPixelSize(max(1, size))
            if spacing:
                font.setLetterSpacing(
                    QFont.SpacingType.AbsoluteSpacing, spacing)
            return measure_text_width(font, text)

        outer = max(1.0, round(5 * scale))
        pill_pad = 2 * max(1.0, round(10 * scale))
        available = max(1.0, self.width() - 2 * outer)

        def pill_need(value_text: str, title_text: str) -> float:
            return max(
                measured(value_size, value_text),
                measured(title_size, title_text, 1.0),
            ) + pill_pad

        driver_model = "W" * 14
        top_need = max(
            measured(band_size, "P88 - HYPERCAR") + pill_pad,
            pill_need(driver_model, "Piloto"),
        )
        distance_need = max(
            measured(value_size, "888m | 88.8s"),
            measured(title_size, "Distância/Tempo", 1.0),
        ) + 2 * max(1.0, round(20 * scale))
        green_need = measured(
            green_size, "◆ GREEN FLAG ◆"
        ) + 2 * green_padding_h
        factor = min(
            common_fit_factor([top_need], available),
            common_fit_factor([distance_need], available),
            common_fit_factor([green_need], max(1.0, self.width())),
        )
        if factor < 1.0:
            title_size = max(1, round(title_size * factor))
            value_size = max(1, round(value_size * factor))
            band_size = max(1, round(band_size * factor))
            green_size = max(1, round(green_size * factor))
        self._pill_font_family = family
        self._pill_value_size = value_size

        self.setStyleSheet(
            f"""
            FlagsWidget {{
                background: transparent;
                border: none;
            }}

            QFrame#YellowCard {{
                background-color: {yellow_card_bg};
                border: {card_border}px solid {yellow_border};
                border-radius: {radius_card}px;
            }}

            QFrame#BlueCard {{
                background-color: {blue_card_bg};
                border: {card_border}px solid {blue_border};
                border-radius: {radius_card}px;
            }}

            QFrame#YellowBand {{
                background-color: {yellow_bg};
                border-radius: {radius_pill}px;
            }}

            QFrame#BlueBand {{
                background-color: {blue_bg};
                border-radius: {radius_pill}px;
            }}

            QFrame[pillColorKey="yellow_light"] {{
                background-color: {yellow_pill_bg};
                border-radius: {radius_pill}px;
            }}

            QFrame[pillColorKey="blue_light"] {{
                background-color: {blue_pill_bg};
                border-radius: {radius_pill}px;
            }}

            QLabel {{
                color: {label_color};
                font-family: "{family}";
                background: transparent;
            }}

            QLabel[flagTitle="true"] {{
                font-size: {title_size}px;
                font-weight: 800;
                letter-spacing: 1px;
            }}

            QLabel[flagValue="true"] {{
                font-size: {value_size}px;
                font-weight: 900;
            }}

            QLabel[flagBand="true"] {{
                font-size: {band_size}px;
                font-weight: 900;
            }}
            """
        )

        self.yellow_band.setStyleSheet(
            f"color: {self._contrast_text_color(yellow_bg)};"
        )
        self.blue_band.setStyleSheet(
            f"color: {self._contrast_text_color(blue_bg)};"
        )
        self.yellow_distance.setStyleSheet(f"color: {yellow_bg};")
        self.blue_distance.setStyleSheet(f"color: {blue_bg};")
        self.yellow_distance_frame.setStyleSheet(
            f"""
            background-color: {yellow_pill_bg};
            border-radius: {radius_pill}px;
            """
        )
        self.yellow_radar_frame.setStyleSheet(
            f"""
            background-color: {radar_bg};
            border-radius: {radius_radar}px;
            """
        )
        self.blue_distance_frame.setStyleSheet(
            f"""
            background-color: {blue_pill_bg};
            border-radius: {radius_pill}px;
            """
        )
        self.blue_radar_frame.setStyleSheet(
            f"""
            background-color: {radar_bg};
            border-radius: {radius_radar}px;
            """
        )
        self.green_flag.setStyleSheet(
            f"""
            QLabel {{
                color: {green_text};
                background-color: {green_card_bg};
                border: {card_border}px solid {green_border};
                border-radius: {radius_card}px;
                padding: {green_padding_v}px {green_padding_h}px;
                font-family: "{family}";
                font-size: {green_size}px;
                font-weight: 900;
            }}
            """
        )

    def _set_pill_text(self, label: QLabel, text: str) -> None:
        label.setProperty("fullText", str(text))
        label.setText(str(text))
        self._elide_pill_labels()

    def _elide_pill_labels(self) -> None:
        """Nome longo elide com reticencias explicitas, sem recorte.

        O fit por pill ja encolhe a fonte comum; o nome do piloto
        pode ser arbitrariamente longo, entao ele (e, como garantia,
        categoria/posicao) elide de forma visivel na largura real
        da pill em vez de ser cortado no meio da letra.
        """
        family = getattr(self, "_pill_font_family", "")
        size = getattr(self, "_pill_value_size", 0)
        if not family or not size:
            return
        font = QFont(family)
        font.setBold(True)
        font.setPixelSize(max(1, size))
        metrics = QFontMetricsF(font)
        pairs = (
            (self.yellow_band_frame, self.yellow_band),
            (self.yellow_driver_frame, self.yellow_driver),
            (self.blue_band_frame, self.blue_band),
            (self.blue_driver_frame, self.blue_driver),
        )
        for frame, label in pairs:
            full = label.property("fullText")
            if not isinstance(full, str) or not full:
                full = label.text()
                label.setProperty("fullText", full)
            available = frame.width() - 2 * max(
                1, round(10 * self._responsive_scale))
            if available <= 0:
                continue
            elided = metrics.elidedText(
                full, Qt.TextElideMode.ElideRight, available)
            if label.text() != elided:
                label.setText(elided)

    def update_from_session(
        self,
        session: Any,
    ) -> None:
        # Durante a edição, a telemetria não deve ocultar nem substituir
        # o quadro usado para posicionar e redimensionar o widget.
        if self.edit_mode:
            if not self.isVisible():
                self.show()
            self.widget_visivel = True
            self.update()
            return

        simulated = self._read_simulation_file()

        self.snapshot = (
            simulated
            if simulated is not None
            else self.logic.update(session)
        )
        self._render_snapshot()

    def _render_snapshot(self) -> None:
        yellow = self.snapshot.yellow
        blue = self.snapshot.blue

        # Os painéis de amarela e azul podem ficar visíveis ao mesmo tempo.
        if yellow.active:

            self._set_pill_text(
                self.yellow_band, self._flag_band_text(yellow)
            )
            self._set_pill_text(self.yellow_driver,
                yellow.driver
            )

            sector_suffix = self._sector_suffix(yellow)
            if yellow.player_is_hazard:
                self.yellow_distance.setText(
                    f"0m | 0.0s{sector_suffix}"
                )
            elif not yellow.cars:
                self.yellow_distance.setText(
                    self._sectors_text(yellow) or "--m | --s"
                )
            elif yellow.distance < 0:
                arrival = self._arrival_text(yellow.tempo_gap)
                self.yellow_distance.setText(
                    f"{tr('Atrás:')} "
                    f"{abs(int(yellow.distance))}m"
                    f"{arrival}{sector_suffix}"
                )
            else:
                arrival = self._arrival_text(yellow.tempo_gap)
                self.yellow_distance.setText(
                    f"{tr('Frente:')} "
                    f"{int(yellow.distance)}m"
                    f"{arrival}{sector_suffix}"
                )

            # Azul e amarela simultâneas dividem o radar sem misturar:
            # causadores da amarela em vermelho, da azul em azul, e um
            # carro que é causador das duas aparece uma vez só (o
            # perigo da amarela tem prioridade na cor).
            # Identidade completa, nao so slot: slot zero/duplicado
            # nao pode apagar um causador da azul na mescla.
            def _identity(car: FlagCar) -> tuple[Any, ...]:
                return (
                    car.slot_id,
                    car.driver,
                    car.category,
                    car.position,
                )

            yellow_ids = {_identity(car) for car in yellow.cars}
            self.yellow_radar.update_radar_data(
                yellow.cars
                + (
                    [
                        car
                        for car in blue.cars
                        if _identity(car) not in yellow_ids
                    ]
                    if blue.active
                    else []
                ),
                player_is_yellow_hazard=yellow.player_is_hazard,
            )
            self.yellow_card.show()
            self.yellow_ativa = True

            colors = self.config.get(
                "colors",
                {},
            )
            yellow_bg = colors.get(
                "yellow_bg",
                "#FFEA00",
            )
            blue_bg = colors.get(
                "blue_bg",
                "#1E88E5",
            )
            simple = config_bool(
                self.config.get("simple_black_style", True), True
            )
            card_bg = (
                colors.get("radar_background", "#000000")
                if simple else yellow_bg
            )
            card_border_color = (
                yellow_bg if simple else "rgba(0, 0, 0, 0.85)"
            )
            radius = max(
                5,
                round(
                    resolve_tokens(self.config).border_radius
                    * self._responsive_scale
                ),
            )

            if blue.active:
                border = max(
                    3,
                    round(
                        8
                        * self._responsive_scale
                    ),
                )
                set_stylesheet_if_changed(self.yellow_card,
                    f"""
                    QFrame#YellowCard {{
                        background-color: {card_bg};
                        border: 2px solid {card_border_color};
                        border-radius: {radius}px;
                        border-bottom: {border}px
                        solid {blue_bg};
                    }}
                    """
                )
                self.blue_ativa = True
            else:
                set_stylesheet_if_changed(self.yellow_card,
                    f"""
                    QFrame#YellowCard {{
                        background-color: {card_bg};
                        border: 2px solid {card_border_color};
                        border-radius: {radius}px;
                    }}
                    """
                )
                self.blue_ativa = False
        else:
            self.yellow_card.hide()
            self.yellow_ativa = False

        # Caso 2: somente azul.
        if blue.active and not yellow.active:

            self._set_pill_text(
                self.blue_band, self._flag_band_text(blue)
            )
            self._set_pill_text(self.blue_driver,
                blue.driver
            )
            if blue.cars:
                self.blue_distance.setText(
                    f"{tr('Atrás:')} {abs(int(blue.distance))}m"
                    f"{self._arrival_text(blue.tempo_gap)}"
                    f"{self._sector_suffix(blue)}"
                )
            else:
                self.blue_distance.setText("--m | --s")
            self.blue_radar.update_radar_data(
                blue.cars
            )
            self.blue_card.show()
            self.blue_ativa = True

        # Caso 3: pista limpa.
        else:
            self.blue_card.hide()
            self.blue_ativa = blue.active

        if self.snapshot.green_active:
            self.green_flag.show()
            self.green_ativa = True
        else:
            self.green_flag.hide()
            self.green_ativa = False

        self.verificar_visibilidade_widget()
        self._schedule_responsive_update()

    def _sector_suffix(self, alert: Any) -> str:
        """' · S2' quando a fonte informa o setor do carro identificado."""
        if not config_bool(
            self.config.get("show_sector_info", True), True
        ):
            return ""
        sector = int(getattr(alert, "sector", 0) or 0)
        return f" · S{sector}" if sector > 0 else ""

    def _sectors_text(self, alert: Any) -> str:
        """Setores sob amarela quando nenhum carro foi identificado."""
        if not config_bool(
            self.config.get("show_sector_info", True), True
        ):
            return ""
        sectors = tuple(getattr(alert, "yellow_sectors", ()) or ())
        if not sectors:
            return ""
        # "S2" é universal e não exige tradução nova neste grupo.
        return ", ".join(f"S{sector}" for sector in sectors)

    @staticmethod
    def _arrival_text(seconds: float) -> str:
        return f" | {seconds:.1f}s" if seconds > 0.0 else " | --s"

    def verificar_visibilidade_widget(
        self,
    ) -> None:
        agora = time.time()
        if not config_bool(self.config.get("enabled", False), False):
            if self.isVisible():
                self.hide()
            self.widget_visivel = False
            return
        alguma_ativa = (
            self.yellow_ativa
            or self.blue_ativa
            or self.green_ativa
        )

        if self.edit_mode:
            if not self.isVisible():
                self.show()
            self.widget_visivel = True
            return

        # O processo isolado é a autoridade para dizer se o jogador está
        # realmente dirigindo. Fora desse estado, um snapshot antigo jamais
        # pode reabrir a janela pelo temporizador interno.
        if not self._session_active:
            if self.isVisible():
                self.hide()
            self.widget_visivel = False
            return

        if alguma_ativa:
            # O host do processo isolado pode ocultar a janela durante uma
            # transição de sessão sem alterar widget_visivel. Verificar o
            # estado real evita que a próxima bandeira fique invisível.
            if not self.isVisible():
                self.show()
            self.widget_visivel = True

            self.tempo_ultima_ativacao = agora
            return

        if not config_bool(self.config.get(
                "auto_hide_when_clear",
                True,
            ), True):
            if not self.isVisible():
                self.show()
            self.widget_visivel = True
            return

        duracao = max(
            0.0,
            float(
                self.config.get(
                    "duracao_minima_visivel",
                    1.0,
                )
            ),
        )

        if (
            not self.widget_visivel
            or agora - self.tempo_ultima_ativacao >= duracao
        ):
            self.hide()
            self.widget_visivel = False

    def set_edit_mode(
        self,
        enabled: bool,
    ) -> None:
        self.edit_mode = bool(enabled)

        # Os QFrames/QLabels ocupam toda a janela. Em edição eles não devem
        # interceptar o mouse: o arrasto pertence ao widget principal.
        for child in self.findChildren(QWidget):
            child.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                self.edit_mode,
            )

        if not config_bool(self.config.get("enabled", False), False):
            self.hide()
            self.widget_visivel = False
            self.update()
            return

        if self.edit_mode:
            # Exibe a bandeira de exemplo escolhida no editor
            # (preview_mode) para posicionamento/redimensionamento.
            # Antes era sempre "yellow" e o controle do editor era morto.
            self.snapshot = self.logic.preview(
                str(self.config.get("preview_mode", "yellow"))
            )
            self._render_snapshot()
            self.show()
            self.widget_visivel = True
            self.setCursor(
                Qt.CursorShape.SizeAllCursor
            )
        else:
            self.setCursor(
                Qt.CursorShape.ArrowCursor
            )
            # Remove imediatamente a prévia usada apenas na edição. Uma
            # bandeira real voltará a aparecer na próxima telemetria.
            self.snapshot = FlagsSnapshot()
            self.yellow_ativa = False
            self.blue_ativa = False
            self.green_ativa = False
            self.yellow_card.hide()
            self.blue_card.hide()
            self.green_flag.hide()

            if config_bool(self.config.get(
                    "auto_hide_when_clear",
                    True,
                ), True):
                self.hide()
                self.widget_visivel = False
            else:
                self.show()
                self.widget_visivel = True

        self.update()

    def set_session_active(self, active: bool) -> None:
        active = bool(active)
        if active == self._session_active:
            return

        self._session_active = active
        if not active:
            if self.edit_mode:
                return
            # Limpa também os indicadores internos. Assim o timer de 100 ms
            # não disputa show()/hide() com o host isolado de 16 ms.
            self.reset_session_state()
            self.hide()
            self.widget_visivel = False

    def closeEvent(self, event) -> None:
        self.visibility_timer.stop()
        event.accept()

    def reset_session_state(self) -> None:
        self.logic.reset()
        self.snapshot = FlagsSnapshot()
        self.yellow_ativa = False
        self.blue_ativa = False
        self.green_ativa = False
        self.yellow_card.hide()
        self.blue_card.hide()
        self.green_flag.hide()
        self.verificar_visibilidade_widget()
        self._schedule_responsive_update()

    def paintEvent(
        self,
        event: QPaintEvent,
    ) -> None:
        super().paintEvent(event)

        if not self.edit_mode:
            return

        painter = QPainter(self)
        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )
        colors = self.config.get("colors", {})
        if not isinstance(colors, dict):
            colors = {}
        tokens = resolve_tokens(self.config)
        pen = QPen(
            QColor(colors.get("edit_border", tokens.accent)),
            max(
                1.0,
                2.0
                * self._responsive_scale,
            ),
        )
        pen.setStyle(
            Qt.PenStyle.DashLine
        )
        painter.setPen(pen)
        painter.setBrush(
            Qt.BrushStyle.NoBrush
        )
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(
                1,
                1,
                -1,
                -1,
            ),
            max(
                5.0,
                12.0
                * self._responsive_scale,
            ),
            max(
                5.0,
                12.0
                * self._responsive_scale,
            ),
        )
        painter.setPen(
            Qt.PenStyle.NoPen
        )
        painter.setBrush(
            QColor(colors.get("edit_border", tokens.accent))
        )
        painter.drawRect(
            self._resize_handle_rect()
        )

    def mousePressEvent(
        self,
        event: QMouseEvent,
    ) -> None:
        if (
            not self.edit_mode
            or event.button()
            != Qt.MouseButton.LeftButton
        ):
            event.ignore()
            return

        self.selected.emit(
            self.widget_id
        )

        if self._resize_handle_rect().contains(
            event.position()
        ):
            self._resizing = True
            self._resize_start_global = (
                event.globalPosition().toPoint()
            )
            self._resize_start_width = self.width()
            self._resize_start_height = (
                self.height()
            )
            self.setCursor(
                Qt.CursorShape.SizeFDiagCursor
            )
        else:
            self._dragging = True
            self._drag_offset = (
                event.globalPosition().toPoint()
                - self.frameGeometry().topLeft()
            )
            self.setCursor(
                Qt.CursorShape.ClosedHandCursor
            )

        event.accept()

    def mouseMoveEvent(
        self,
        event: QMouseEvent,
    ) -> None:
        if not self.edit_mode:
            event.ignore()
            return

        if self._resizing:
            delta = (
                event.globalPosition().toPoint()
                - self._resize_start_global
            )
            # A altura do Flags é calculada pelo conteúdo; o eixo que
            # mais muda a escala manda na largura (sem saltos).
            chosen = self._resize_width_from_delta(
                self._resize_start_width,
                self._resize_start_height,
                delta,
            )

            self.resize(
                max(
                    self.minimumWidth(),
                    round(chosen),
                ),
                self.height(),
            )
            self._schedule_responsive_update()
            event.accept()
            return

        if self._dragging:
            self.move(
                event.globalPosition().toPoint()
                - self._drag_offset
            )
            event.accept()
            return

        self.setCursor(
            Qt.CursorShape.SizeFDiagCursor
            if self._resize_handle_rect().contains(
                event.position()
            )
            else Qt.CursorShape.SizeAllCursor
        )

    @staticmethod
    def _resize_width_from_delta(
        start_width: int,
        start_height: int,
        delta: QPoint,
    ) -> int:
        """Largura pelo eixo que mais muda a escala.

        Altura segue o conteudo; arrastar na vertical escala o
        widget inteiro. O eixo dominante e relativo ao tamanho
        inicial, sem o salto de multiplicar delta.y() pela razao
        largura/altura num arraste horizontal.
        """
        return round(resize_width_from_delta(
            start_width, start_height, delta.x(), delta.y()))

    def mouseReleaseEvent(
        self,
        event: QMouseEvent,
    ) -> None:
        if (
            event.button()
            != Qt.MouseButton.LeftButton
        ):
            event.ignore()
            return

        changed = (
            self._dragging
            or self._resizing
        )
        self._dragging = False
        self._resizing = False
        self.setCursor(
            Qt.CursorShape.SizeAllCursor
            if self.edit_mode
            else Qt.CursorShape.ArrowCursor
        )

        if changed:
            self._fit_content()
            self._emit_normalized_geometry()
            event.accept()
        else:
            event.ignore()

    def _fit_content(self) -> None:
        if self._fitting:
            return

        self._fitting = True
        self.main_layout.activate()

        # Altura pelo conteudo, sem forcar o quadrado: com o
        # radar reduzido, o cartao fica cerca de 40% mais baixo
        # que o quadrado anterior, como a Joana pediu.
        desired = max(
            1,
            self.main_layout.sizeHint().height(),
        )

        if abs(
            self.height() - desired
        ) > 1:
            self.resize(
                self.width(),
                desired,
            )

        self._fitting = False

    def _resize_handle_rect(
        self,
    ) -> QRectF:
        size = max(
            18,
            round(
                12
                * self._responsive_scale
            ),
        )
        return QRectF(
            self.width() - size - 3,
            self.height() - size - 3,
            size,
            size,
        )

    def _emit_normalized_geometry(
        self,
    ) -> None:
        screen = self.screen()

        if screen is None:
            return

        rect = screen.geometry()

        self.geometry_changed.emit(
            self.widget_id,
            (
                self.x()
                - rect.left()
            )
            / rect.width(),
            (
                self.y()
                - rect.top()
            )
            / rect.height(),
            self.width()
            / rect.width(),
            self.height()
            / rect.height(),
        )

    def _read_simulation_file(
        self,
    ) -> FlagsSnapshot | None:
        path = PROJECT_ROOT / str(
            self.config.get(
                "simulation_file",
                "simulacao_flags.json",
            )
        )

        if not path.exists():
            return None

        try:
            data = json.loads(
                path.read_text(
                    encoding="utf-8"
                )
            )
        except (
            OSError,
            json.JSONDecodeError,
        ):
            return None

        timestamp = int(
            data.get(
                "timestamp",
                0,
            )
            or 0
        )

        if timestamp == self.ultimo_timestamp:
            return None

        self.ultimo_timestamp = timestamp

        if (
            data.get(
                "modo",
                "real",
            )
            != "simulacao"
        ):
            return None

        state = data.get(
            "estado",
            {},
        )
        mode = str(
            state.get(
                "flag",
                "yellow",
            )
        ).lower()
        return self.logic.preview(mode)

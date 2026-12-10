"""Ícones vetoriais uniformes do SectorFlow, desenhados em código.

Substituem os PNGs misturados de ``images/incos01`` e ``images/tempo`` por um
conjunto único, com o mesmo traço e legível no tema Alto contraste. Quem
quiser pode continuar usando imagens próprias: os gerenciadores mantêm os
arquivos antigos como alternativa.
"""
from __future__ import annotations

# Estado do clima (chaves históricas do WeatherIconManager) -> ícone vetorial.
WEATHER_STATE_ICONS = {
    "Pista": "track",
    "Sol": "sun",
    "noite": "moon",
    "nublado": "cloud",
    "noite_nublada": "cloud_moon",
    "Chuva": "rain",
    "Gotas": "drops",
    "Pista molhada": "wet",
}

ICON_NAMES = (
    "sun", "cloud", "rain", "moon", "cloud_moon", "drops", "wet", "track",
    "stopwatch", "driver", "clock", "flag",
)


def icon_name_for_weather_state(state: str) -> str:
    return WEATHER_STATE_ICONS.get(str(state), "cloud")


def manufacturer_initials(name: str) -> str:
    """Iniciais profissionais para quando não há logo da marca."""
    words = [w for w in str(name or "").replace("_", " ").replace("-", " ").split() if w]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return "".join(w[0] for w in words[:2]).upper()


def icon_pixmap(name: str, size: int, color: str = "#FFFFFF", accent: str = "#FFD21F", halo: bool = True):
    """Desenha o ícone pedido num QPixmap transparente (import tardio do Qt).

    Com ``halo`` (padrão), o mesmo desenho é traçado antes com caneta mais
    grossa na cor oposta ao traço: ícone branco/amarelo não some sobre
    asfalto claro/arquibancada quando o painel está desligado, e sobre o
    painel escuro o halo só reforça a silhueta. As cores semânticas
    (sol amarelo, nuvem branca) não mudam.
    """
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QPolygonF

    target = max(8, int(size))
    pixmap = QPixmap(target, target)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color))
        pen.setWidthF(max(1.4, target * 0.07))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        s = float(target)
        accent_pen = QPen(pen)
        accent_pen.setColor(QColor(accent))
        # Canetas da passagem atual (halo ou desenho): as closures abaixo
        # leem daqui para a passagem de halo engrossar tambem o destaque.
        pens = {"base": pen, "accent": accent_pen}

        def cloud(cx: float, cy: float, w: float) -> None:
            painter.drawArc(QRectF(cx - w * 0.42, cy - w * 0.18, w * 0.45, w * 0.45), 90 * 16, 180 * 16)
            painter.drawArc(QRectF(cx - w * 0.18, cy - w * 0.38, w * 0.55, w * 0.55), 0, 180 * 16)
            painter.drawArc(QRectF(cx + w * 0.12, cy - w * 0.18, w * 0.42, w * 0.42), -90 * 16, 180 * 16)
            painter.drawLine(QPointF(cx - w * 0.42, cy + w * 0.22), QPointF(cx + w * 0.42, cy + w * 0.22))

        def sun(cx: float, cy: float, r: float) -> None:
            painter.setPen(pens["accent"])
            painter.drawEllipse(QPointF(cx, cy), r, r)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)):
                painter.drawLine(
                    QPointF(cx + dx * r * 1.35, cy + dy * r * 1.35),
                    QPointF(cx + dx * r * 1.85, cy + dy * r * 1.85),
                )
            painter.setPen(pens["base"])

        def moon(cx: float, cy: float, r: float) -> None:
            painter.setPen(pens["accent"])
            painter.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), 60 * 16, 240 * 16)
            painter.drawArc(QRectF(cx - r * 0.35, cy - r * 0.95, 2 * r, 1.9 * r), 95 * 16, 175 * 16)
            painter.setPen(pens["base"])

        def drops(cx: float, cy: float, w: float) -> None:
            painter.setPen(pens["accent"])
            for offset in (-0.28, 0.0, 0.28):
                x = cx + offset * w
                painter.drawLine(QPointF(x + w * 0.06, cy), QPointF(x - w * 0.06, cy + w * 0.30))
            painter.setPen(pens["base"])

        def draw(base_pen, accent_pen) -> None:
            pens["base"], pens["accent"] = base_pen, accent_pen
            painter.setPen(base_pen)
            kind = str(name)
            if kind == "sun":
                sun(s * 0.5, s * 0.5, s * 0.20)
            elif kind == "moon":
                moon(s * 0.5, s * 0.5, s * 0.30)
            elif kind == "cloud":
                cloud(s * 0.5, s * 0.52, s * 0.78)
            elif kind == "cloud_moon":
                moon(s * 0.34, s * 0.34, s * 0.20)
                cloud(s * 0.56, s * 0.62, s * 0.72)
            elif kind == "rain":
                cloud(s * 0.5, s * 0.40, s * 0.74)
                drops(s * 0.5, s * 0.68, s * 0.7)
            elif kind == "drops":
                drops(s * 0.5, s * 0.30, s * 0.85)
                drops(s * 0.5, s * 0.58, s * 0.85)
            elif kind == "wet":
                cloud(s * 0.5, s * 0.36, s * 0.7)
                painter.setPen(accent_pen)
                for y in (0.72, 0.86):
                    painter.drawLine(QPointF(s * 0.18, s * y), QPointF(s * 0.82, s * y))
                painter.setPen(base_pen)
            elif kind == "track":
                painter.drawRoundedRect(QRectF(s * 0.14, s * 0.22, s * 0.72, s * 0.56), s * 0.26, s * 0.26)
                painter.setPen(accent_pen)
                painter.drawLine(QPointF(s * 0.5, s * 0.22), QPointF(s * 0.5, s * 0.40))
                painter.setPen(base_pen)
            elif kind in ("stopwatch", "clock"):
                painter.drawEllipse(QPointF(s * 0.5, s * 0.56), s * 0.32, s * 0.32)
                painter.setPen(accent_pen)
                painter.drawLine(QPointF(s * 0.5, s * 0.56), QPointF(s * 0.5, s * 0.34))
                painter.drawLine(QPointF(s * 0.5, s * 0.56), QPointF(s * 0.66, s * 0.62))
                if kind == "stopwatch":
                    painter.drawLine(QPointF(s * 0.38, s * 0.14), QPointF(s * 0.62, s * 0.14))
                    painter.drawLine(QPointF(s * 0.5, s * 0.14), QPointF(s * 0.5, s * 0.24))
                painter.setPen(base_pen)
            elif kind == "driver":
                painter.drawEllipse(QPointF(s * 0.5, s * 0.34), s * 0.17, s * 0.17)
                painter.drawArc(QRectF(s * 0.18, s * 0.52, s * 0.64, s * 0.55), 15 * 16, 150 * 16)
            elif kind == "flag":
                painter.drawLine(QPointF(s * 0.28, s * 0.12), QPointF(s * 0.28, s * 0.90))
                painter.setPen(accent_pen)
                painter.drawPolygon(QPolygonF([
                    QPointF(s * 0.28, s * 0.14), QPointF(s * 0.82, s * 0.26),
                    QPointF(s * 0.28, s * 0.44),
                ]))
                painter.setPen(base_pen)
            else:
                cloud(s * 0.5, s * 0.52, s * 0.78)

        if halo:
            from src.widget.base.style import outline_color_for

            halo_width = pen.widthF() + max(2.0, target * 0.05)
            halo_pen = QPen(QColor(outline_color_for(color)))
            halo_pen.setWidthF(halo_width)
            halo_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            halo_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            draw(halo_pen, halo_pen)
        draw(pen, accent_pen)
    finally:
        painter.end()
    return pixmap


def initials_pixmap(name: str, size: int, color: str = "#FFFFFF", accent: str = "#FFD21F"):
    """Selo tipográfico com as iniciais da marca (fallback sem logo)."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap

    target = max(8, int(size))
    pixmap = QPixmap(target, target)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(accent))
        pen.setWidthF(max(1.2, target * 0.05))
        painter.setPen(pen)
        painter.drawRoundedRect(
            QRectF(target * 0.06, target * 0.16, target * 0.88, target * 0.68),
            target * 0.12, target * 0.12,
        )
        font = QFont("Segoe UI")
        font.setBold(True)
        font.setPixelSize(max(8, int(target * 0.34)))
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(
            QRectF(0, 0, target, target),
            Qt.AlignmentFlag.AlignCenter,
            manufacturer_initials(name),
        )
    finally:
        painter.end()
    return pixmap

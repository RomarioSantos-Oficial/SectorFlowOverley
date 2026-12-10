
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QRectF

from .delta_animation import delta_bar_enabled, delta_element_enabled


@dataclass(slots=True)
class DeltaLayout:
    outer: QRectF
    header: QRectF | None
    delta_bar: QRectF | None
    history: QRectF | None
    fastest: QRectF | None
    sectors: QRectF | None
    preferred_height: int


class DeltaLayoutEngine:
    BASE_WIDTH = 1200.0

    def build(
        self,
        bounds: QRectF,
        config: dict[str, Any],
        fastest_count: int,
    ) -> DeltaLayout:
        elements = config.get("elements", {})
        width_scale = max(
            0.35,
            min(2.5, bounds.width() / self.BASE_WIDTH),
        )

        margin = max(6.0, 18.0 * width_scale)
        gap = max(4.0, 10.0 * width_scale)

        header_h = (
            64.0 * width_scale
            if self._enabled(elements, "header")
            else 0.0
        )
        delta_h = (
            170.0 * width_scale
            if delta_bar_enabled(config)
            else 0.0
        )
        history_h = (
            92.0 * width_scale
            if self._enabled(elements, "history")
            else 0.0
        )
        fastest_count = max(0, int(fastest_count))
        fastest_h = (
            (
                92.0 * fastest_count
                + 8.0 * max(0, fastest_count - 1)
            ) * width_scale
            if (
                self._enabled(elements, "fastest_lap")
                and fastest_count > 0
            )
            else 0.0
        )
        sectors_h = (
            76.0 * width_scale
            if self._enabled(elements, "sectors")
            else 0.0
        )

        # Melhor setor e melhor volta dividem a MESMA linha de anuncio
        # (prioridade do setor no desenho): a altura reservada e a maior
        # das duas, nunca a soma.
        announcement_h = max(fastest_h, sectors_h)
        visible_heights = [
            value
            for value in (
                header_h,
                delta_h,
                history_h,
                announcement_h,
            )
            if value > 0.0
        ]

        content_height = (
            sum(visible_heights)
            + gap * max(0, len(visible_heights) - 1)
        )
        preferred = int(margin * 2 + content_height)

        content_width = max(40.0, bounds.width() - margin * 2)
        outer = QRectF(
            bounds.left() + margin,
            bounds.top() + margin,
            content_width,
            content_height,
        )

        y = outer.top()

        header = None
        if header_h > 0:
            header = QRectF(
                outer.left(),
                y,
                outer.width(),
                header_h,
            )
            y += header_h + gap

        delta_bar = None
        if delta_h > 0:
            delta_bar = QRectF(
                outer.left(),
                y,
                outer.width(),
                delta_h,
            )
            y += delta_h + gap

        history = None
        if history_h > 0:
            history = QRectF(
                outer.left(),
                y,
                outer.width(),
                history_h,
            )
            y += history_h + gap

        fastest = None
        if fastest_h > 0:
            fastest = QRectF(
                outer.left(),
                y,
                outer.width(),
                announcement_h,
            )

        sectors = None
        if sectors_h > 0:
            sectors = QRectF(
                outer.left(),
                y,
                outer.width(),
                announcement_h,
            )

        return DeltaLayout(
            outer=outer,
            header=header,
            delta_bar=delta_bar,
            history=history,
            fastest=fastest,
            sectors=sectors,
            # Sem piso alto: só a volta mais rápida (ou só o
            # cabeçalho) não pode deixar um buraco vazio embaixo.
            preferred_height=max(48, preferred),
        )

    def preferred_height(
        self,
        width: int,
        config: dict[str, Any],
        fastest_count: int,
    ) -> int:
        synthetic = QRectF(0, 0, max(320, width), 2000)
        return self.build(
            synthetic,
            config,
            fastest_count,
        ).preferred_height

    @staticmethod
    def _enabled(
        elements: dict[str, Any],
        key: str,
    ) -> bool:
        # Tabela única de defaults: sem a chave, o layout reserva a
        # mesma altura que o editor mostra marcado e o renderer desenha
        # (antes o layout tratava ausência como desligado).
        return delta_element_enabled(elements, key)

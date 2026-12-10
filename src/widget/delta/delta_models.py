from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


SECTOR_NEUTRAL = "neutral"
SECTOR_BETTER = "better"
SECTOR_WORSE = "worse"
SECTOR_SESSION_BEST = "session_best"


@dataclass(slots=True)
class DeltaSectorData:
    label: str
    delta_s: float | None = None
    time_s: float | None = None
    status: str = SECTOR_NEUTRAL


@dataclass(slots=True)
class FastestLapData:
    driver_name: str = ""
    nationality: str = ""
    country_code: str = ""
    vehicle_name: str = ""
    vehicle_class: str = ""
    manufacturer: str = ""
    logo_path: Path | None = None
    lap_time_s: float = 0.0
    # `position` permanece por compatibilidade e representa a posicao na classe.
    position: int = 0
    class_position: int = 0
    overall_position: int = 0

    @property
    def valid(self) -> bool:
        return self.lap_time_s > 0 and bool(self.driver_name)


@dataclass(slots=True)
class DeltaViewData:
    delta_s: float = 0.0
    session_time_text: str = "--:--:--"
    session_name: str = "Waiting"
    track_state: str = "Unknown"
    split_label: str = ""
    # Temperaturas/hora do dia da MESMA sessao que o widget ja recebe
    # (ambient_temp_c/track_temp_c/time_of_day); None/0 = sem dado.
    air_temp_c: float | None = None
    track_temp_c: float | None = None
    time_of_day_s: float | None = None

    # Valores de limites de pista, independentes da contagem de punições.
    penalties: int = 0
    penalties_current: float = 0.0
    penalties_limit: float = 0.0
    track_limits_text: str = "--"

    sectors: list[DeltaSectorData] = field(
        default_factory=lambda: [
            DeltaSectorData("S1"),
            DeltaSectorData("S2"),
            DeltaSectorData("S3"),
        ]
    )
    fastest_lap: FastestLapData | None = None
    fastest_laps: list[FastestLapData] = field(default_factory=list)
    fastest_alpha: float = 0.0
    sector_visible: bool = False
    session_key: str = ""


# Roxo classico de volta mais rapida: e a cor que o programa ja usava na
# borda da secao fastest_lap (#6036AE) — contraste ~8:1 com texto branco.
FASTEST_LAP_PURPLE = "#6036AE"

# Accents dos temas: colors.fastest ja foi recoloreado para um destes pela
# troca de tema (antes de a cor virar semantica), entao esse valor nao e
# personalizacao do usuario e nao deve pintar a faixa de amarelo/ciano.
_THEME_ACCENTS = {"#FFD21F", "#8B4DFF", "#00C2FF", "#FFFFFF"}


def fastest_strip_color(colors: object, section_style: object = None) -> str:
    """Cor da faixa do anuncio de volta mais rapida.

    Personalizacao explicita vence: ``colors.fastest`` fora dos accents
    de tema, ou o fundo da secao alterado do padrao antigo (#0E1319).
    Valor igual ao accent de um tema e resto da recoloreacao antiga e
    cai no roxo semantico (borda configurada da secao ou o padrao).
    """
    palette = colors if isinstance(colors, dict) else {}
    custom = str(palette.get("fastest", "") or "").strip()
    if custom and custom.upper() not in _THEME_ACCENTS:
        return custom
    style = section_style if isinstance(section_style, dict) else {}
    background = str(style.get("background", "") or "").strip()
    if background and background.upper() not in ("#0E1319", "#000000"):
        return background
    border = str(style.get("border", "") or "").strip()
    if border and border.upper() not in _THEME_ACCENTS:
        return border
    return FASTEST_LAP_PURPLE


def format_temperature_c(value: float | None) -> str:
    """Temperatura do cabecalho: ``20°``; sem dado (None/0) vira ``--°``."""
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "--°"
    if number == 0.0:
        return "--°"
    return f"{number:.0f}°"


def format_day_time(seconds: float | None) -> str:
    """Hora do dia da sessao: ``12:04``; sem dado vira ``--:--``."""
    try:
        number = float(seconds)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "--:--"
    if number <= 0:
        return "--:--"
    total = int(number) % 86400
    return f"{total // 3600:02d}:{(total % 3600) // 60:02d}"

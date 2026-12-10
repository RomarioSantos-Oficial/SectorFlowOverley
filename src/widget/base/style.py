"""Base visual compartilhada dos widgets do SectorFlow.

Uniformiza moldura, tipografia, espaçamento e hierarquia entre os widgets
(painel arredondado, cabeçalho padrão, medidor, badge/faixa de classe e a
linguagem dos editores) a partir dos tokens de ``src/ui/theme.py``.

Regra de cores semânticas: este módulo NÃO remapeia cores com significado
próprio do piloto — temperatura de pneu/freio/pista, delta verde/vermelho
de ganho/perda, setores, bandeiras, desgaste, combustível/energia, cores
de classe configuradas e afins continuam exatamente como cada widget já
desenha. A faixa ``success -> warning -> danger`` de :func:`draw_meter` só
deve ser usada onde essa já era a semântica do elemento. O que a base
resolve são os tokens genéricos (fundo, painel, borda, texto, destaque),
preferindo as cores já presentes na config do widget (personalização e
tema aplicado vencem) e caindo no tema padrão (Alto contraste) quando a
config não traz a chave.

A parte pura (tokens, escalas, faixas, geometria) não importa Qt e pode
ser testada sem interface gráfica. O desenho importa PySide6 de forma
defensiva: sem QtGui disponível (ex.: Linux sem libEGL), o módulo continua
importável e só as funções de desenho ficam indisponíveis.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from src.ui.theme import REQUIRED_COLOR_TOKENS, get_theme

try:  # Desenho Qt é opcional para os helpers puros/testes.
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPen

    QT_AVAILABLE = True
except Exception:  # ImportError/OSError sem libEGL etc.
    QRectF = Qt = QColor = QFont = QPainter = QPen = None  # type: ignore[assignment]
    QT_AVAILABLE = False


# ---------------------------------------------------------------------------
# Constantes alinhadas aos tokens do tema (espaçamento 4/8/12/16/24, raio 12)
# ---------------------------------------------------------------------------

SPACING_XS = 4.0
SPACING_SM = 8.0
SPACING_MD = 12.0
SPACING_LG = 16.0
SPACING_XL = 24.0
SPACING_SCALE = {
    "xs": SPACING_XS,
    "sm": SPACING_SM,
    "md": SPACING_MD,
    "lg": SPACING_LG,
    "xl": SPACING_XL,
}

PANEL_RADIUS = 12.0
PANEL_PADDING = SPACING_MD
PANEL_BORDER_WIDTH = 1.0
HEADER_ACCENT_WIDTH = 2.0
CLASS_STRIPE_WIDTH = 4.0
BADGE_RADIUS = 6.0
METER_MIN_HEIGHT = 6.0
CONTROL_MIN_HEIGHT = 32  # altura mínima confortável nos editores
# Opacidade mínima de um painel LIGADO: abaixo disso o fundo claro do jogo
# (asfalto claro, arquibancada) lava o texto. Painel desligado explicitamente
# pelo usuário continua desligado — aí quem garante a leitura é o contorno
# do texto (draw_text_legible), não um fundo forçado.
MIN_PANEL_OPACITY = 0.88
EDITOR_MIN_WIDTH = 420
EDITOR_MIN_HEIGHT = 360

DEFAULT_FONT_FAMILY = "Segoe UI"

# Hierarquia tipográfica: tamanhos em px na escala 1.0. Widgets com fonte
# configurável (ex.: Standings) mantêm a família/tamanho da config e usam
# só os ajustes (tabular, letter-spacing, caixa alta) desta base.
TYPE_SCALE: dict[str, dict[str, Any]] = {
    "header_title": {
        "pixel_size": 13.0,
        "weight": 800,
        "letter_spacing": 1.5,
        "uppercase": True,
        "tabular": False,
        "color_token": "text",
    },
    "value": {
        "pixel_size": 28.0,
        "weight": 800,
        "letter_spacing": 0.0,
        "uppercase": False,
        "tabular": True,
        "color_token": "text",
    },
    "label": {
        "pixel_size": 12.0,
        "weight": 700,
        "letter_spacing": 0.8,
        "uppercase": True,
        "tabular": False,
        "color_token": "muted",
    },
    "secondary": {
        "pixel_size": 11.0,
        "weight": 400,
        "letter_spacing": 0.0,
        "uppercase": False,
        "tabular": False,
        "color_token": "muted",
    },
    "numeric": {
        "pixel_size": 14.0,
        "weight": 700,
        "letter_spacing": 0.0,
        "uppercase": False,
        "tabular": True,
        "color_token": "text",
    },
}

# Chaves genéricas já existentes nas configs que representam cada token,
# em ordem de preferência. Servem para reconhecer o tema já aplicado ao
# widget (a config do widget não guarda o id do tema): ao trocar de tema,
# essas chaves são recoloridas para o token correspondente
# (theme.COLOR_KEY_TOKENS). A chave exata do token sempre vem primeiro.
_TOKEN_COLOR_ALIASES: dict[str, tuple[str, ...]] = {
    "background": ("background", "header_background", "legend_background"),
    "panel": ("panel", "row_background", "alternate_row_background",
              "category_header_background", "header_cell_background",
              "bar_background"),
    "border": ("border", "panel_border", "row_separator",
               "column_separator", "header_separator", "grid"),
    "text": ("text", "title", "header_value"),
    "muted": ("muted", "header_label", "neutral"),
    "accent": ("accent", "player_accent", "header_line", "header_accent",
               "edit_border", "current_accent"),
    "success": ("success", "gain", "better", "good", "position_gain",
                "personal_best"),
    "warning": ("warning", "energy_mid", "damage_mid", "wear_warning"),
    "danger": ("danger", "loss", "position_loss", "invalid_lap",
               "energy_low", "damage_high"),
    "class_hypercar": ("class_hypercar", "HYPERCAR"),
    "class_lmp2": ("class_lmp2", "LMP2"),
    "class_p2e": ("class_p2e", "P2E"),
    "class_ic": ("class_ic", "IC", "INV"),
    "class_gt3": ("class_gt3", "LMGT3", "GTE"),
}

# Nome de classe (qualquer grafia conhecida) -> token de classe do tema.
# Classes fora daqui (LMP3, LMGT4, desconhecidas) não têm token e
# usam o fallback neutro — a cor semântica delas, quando existe na config
# (``class_colors``), continua sendo responsabilidade do widget.
_CLASS_TOKEN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("class_ic", ("innovative", "garage 56", "garage56", "camaro")),
    ("class_p2e", ("lmp2_elms", "lmp2 elms", "elms lmp2", "p2e")),
    ("class_hypercar", ("hypercar", "hyper", "lmh", "lmdh")),
    ("class_lmp2", ("lmp2",)),
    ("class_gt3", ("lmgt3", "gt3", "gte")),
)

_CLASS_CONFIG_KEYS = {
    "class_hypercar": ("HYPERCAR",),
    "class_lmp2": ("LMP2",),
    "class_p2e": ("P2E",),
    "class_ic": ("IC", "INV"),
    "class_gt3": ("LMGT3", "GTE"),
}

_HEX_COLOR = re.compile(r"^#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$")


# ---------------------------------------------------------------------------
# Helpers puros
# ---------------------------------------------------------------------------

def is_valid_color(value: Any) -> bool:
    """True para cor hex ``#RGB``/``#RRGGBB``/``#AARRGGBB``."""
    return isinstance(value, str) and bool(_HEX_COLOR.match(value.strip()))


def _valid_color_or_none(value: Any) -> str | None:
    if is_valid_color(value):
        return str(value).strip()
    return None


def _as_float(value: Any, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


@dataclass(frozen=True)
class WidgetTokens:
    """Tokens visuais resolvidos para um widget (cores em hex)."""

    background: str
    panel: str
    border: str
    text: str
    muted: str
    accent: str
    success: str
    warning: str
    danger: str
    class_hypercar: str
    class_lmp2: str
    class_gt3: str
    class_p2e: str = "#1B9AAA"
    class_ic: str = "#5A5B5D"
    font_family: str = DEFAULT_FONT_FAMILY
    border_radius: float = PANEL_RADIUS
    spacing: Mapping[str, float] = field(default_factory=lambda: dict(SPACING_SCALE))

    def color(self, token: str) -> str:
        """Cor do token pedido; token desconhecido cai no texto."""
        value = getattr(self, token, None)
        return value if is_valid_color(value) else self.text

    def as_dict(self) -> dict[str, str]:
        return {token: self.color(token) for token in REQUIRED_COLOR_TOKENS}


def _config_font_family(config: Mapping[str, Any]) -> str | None:
    for key in ("font_name", "font_family"):
        value = config.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    for container_key in ("font", "header_font"):
        container = config.get(container_key)
        if isinstance(container, Mapping):
            value = container.get("family")
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def resolve_tokens(
    config: Mapping[str, Any] | None = None,
    theme_id: Any = None,
) -> WidgetTokens:
    """Resolve os tokens genéricos a partir da config do widget.

    Ordem de preferência por token: cor já presente na config (chave exata
    ou alias genérico conhecido, o que preserva personalização e o tema
    já aplicado) e, por último, o tema de referência — ``theme_id``, o
    ``theme`` da config ou o tema padrão (Alto contraste). Cores de
    classe configuradas em ``class_colors`` são semânticas e vencem o
    token do tema. Nenhuma chave da config é alterada.
    """
    cfg: Mapping[str, Any] = config if isinstance(config, Mapping) else {}
    theme = get_theme(theme_id if theme_id is not None else cfg.get("theme"))
    theme_colors: Mapping[str, Any] = theme.get("colors", {})
    colors = cfg.get("colors")
    colors = colors if isinstance(colors, Mapping) else {}
    class_colors = cfg.get("class_colors")
    class_colors = class_colors if isinstance(class_colors, Mapping) else {}

    resolved: dict[str, str] = {}
    for token in REQUIRED_COLOR_TOKENS:
        value: str | None = None
        # Cor de classe configurada pelo usuário é semântica: preserva.
        for key in _CLASS_CONFIG_KEYS.get(token, ()):
            value = _valid_color_or_none(class_colors.get(key))
            if value:
                break
        if value is None:
            for key in _TOKEN_COLOR_ALIASES.get(token, (token,)):
                value = _valid_color_or_none(colors.get(key))
                if value:
                    break
        if value is None:
            value = _valid_color_or_none(theme_colors.get(token))
        resolved[token] = value or "#FFFFFF"

    spacing = dict(SPACING_SCALE)
    theme_spacing = theme.get("spacing")
    if isinstance(theme_spacing, Mapping):
        for step, fallback in SPACING_SCALE.items():
            spacing[step] = max(0.0, _as_float(theme_spacing.get(step), fallback))

    radius = cfg.get("border_radius")
    if not isinstance(radius, (int, float)) or isinstance(radius, bool):
        radius = theme.get("border_radius", PANEL_RADIUS)
    border_radius = max(0.0, _as_float(radius, PANEL_RADIUS))

    font_family = (
        _config_font_family(cfg)
        or str(theme.get("font_family", "")).strip()
        or DEFAULT_FONT_FAMILY
    )

    for token, fallback in (("class_p2e", "#1B9AAA"), ("class_ic", "#5A5B5D")):
        value = None
        for key in _CLASS_CONFIG_KEYS.get(token, ()):
            value = _valid_color_or_none(class_colors.get(key))
            if value:
                break
        if value is None:
            for key in _TOKEN_COLOR_ALIASES.get(token, (token,)):
                value = _valid_color_or_none(colors.get(key))
                if value:
                    break
        if value is None:
            value = _valid_color_or_none(theme_colors.get(token))
        resolved[token] = value or fallback

    return WidgetTokens(
        **resolved,
        font_family=font_family,
        border_radius=border_radius,
        spacing=spacing,
    )


def class_token(class_name: Any) -> str | None:
    """Token de classe do tema para um nome de classe, ou ``None``.

    ``None`` = classe sem token (LMP3, LMGT4, desconhecida): quem
    desenha usa o fallback neutro ou a cor semântica da config.
    """
    lower = str(class_name or "").strip().casefold()
    if not lower:
        return None
    if lower in {"ic", "inv", "p2e"}:
        return {"ic": "class_ic", "inv": "class_ic", "p2e": "class_p2e"}[lower]
    for token, keywords in _CLASS_TOKEN_RULES:
        if any(keyword in lower for keyword in keywords):
            return token
    return None


def class_color(
    class_name: Any,
    tokens: WidgetTokens,
    config: Mapping[str, Any] | None = None,
) -> str:
    """Cor da classe preservando a cor semântica configurada.

    ``config["class_colors"]`` (quando presente) vence; depois o token do
    tema; classe sem token cai no neutro (``muted``).
    """
    cfg: Mapping[str, Any] = config if isinstance(config, Mapping) else {}
    class_colors = cfg.get("class_colors")
    if isinstance(class_colors, Mapping):
        wanted = str(class_name or "").strip().upper()
        for key, value in class_colors.items():
            if str(key).strip().upper() == wanted:
                color = _valid_color_or_none(value)
                if color:
                    return color
    token = class_token(class_name)
    return tokens.color(token) if token else tokens.muted


def clamp_fraction(value: Any) -> float:
    """Normaliza um valor para a faixa 0..1 (inválido vira 0)."""
    return max(0.0, min(1.0, _as_float(value, 0.0)))


def alert_band(
    fraction: Any,
    *,
    warning_at: float = 0.70,
    danger_at: float = 0.90,
    invert: bool = False,
) -> str:
    """Faixa de alerta (``success``/``warning``/``danger``) de um medidor.

    Só para elementos cuja semântica já é essa faixa. Com ``invert=True``
    valores baixos são o perigo (ex.: nível restante), mantendo os mesmos
    limiares espelhados.
    """
    value = clamp_fraction(fraction)
    if invert:
        value = 1.0 - value
    if value >= danger_at:
        return "danger"
    if value >= warning_at:
        return "warning"
    return "success"


def meter_color(
    fraction: Any,
    tokens: WidgetTokens,
    *,
    warning_at: float = 0.70,
    danger_at: float = 0.90,
    invert: bool = False,
) -> str:
    """Cor de preenchimento do medidor conforme a faixa de alerta."""
    return tokens.color(
        alert_band(
            fraction,
            warning_at=warning_at,
            danger_at=danger_at,
            invert=invert,
        )
    )


@dataclass(frozen=True)
class FontSpec:
    """Especificação pura de um papel tipográfico (sem Qt)."""

    role: str
    pixel_size: float
    weight: int
    letter_spacing: float
    uppercase: bool
    tabular: bool
    color_token: str


def font_spec(
    role: str,
    *,
    scale: float = 1.0,
    pixel_size: float | None = None,
) -> FontSpec:
    """Papel tipográfico escalado; papel desconhecido cai em ``label``."""
    base = TYPE_SCALE.get(role, TYPE_SCALE["label"])
    factor = max(0.1, _as_float(scale, 1.0))
    size = (
        _as_float(pixel_size, base["pixel_size"])
        if pixel_size is not None
        else base["pixel_size"] * factor
    )
    return FontSpec(
        role=role if role in TYPE_SCALE else "label",
        pixel_size=max(3.0, size),
        weight=int(base["weight"]),
        letter_spacing=float(base["letter_spacing"]) * factor,
        uppercase=bool(base["uppercase"]),
        tabular=bool(base["tabular"]),
        color_token=str(base["color_token"]),
    )


def tabular_text_width(text: Any, pixel_size: float) -> float:
    """Largura estimada de um número tabular (para reservar coluna).

    Dígitos tabulares têm largura fixa (~0,60em na Segoe UI); separadores
    são mais estreitos. É uma estimativa de layout, não uma medição.
    """
    size = max(1.0, _as_float(pixel_size, 14.0))
    width = 0.0
    for char in str(text or ""):
        if char.isdigit():
            width += 0.60
        elif char in ".:,+-/":
            width += 0.32
        elif char == " ":
            width += 0.28
        else:
            width += 0.55
    return width * size


def fit_pixmap_rect(
    container: tuple[float, float, float, float],
    source_width: float,
    source_height: float,
    *,
    padding: float = 0.0,
) -> tuple[float, float, float, float]:
    """Retângulo ``(x, y, w, h)`` que encaixa a imagem sem distorcer.

    Mantém a proporção da fonte, centraliza no contêiner e nunca amplia
    além do espaço disponível (com ``padding`` em todos os lados).
    """
    x, y, width, height = (float(v) for v in container)
    pad = max(0.0, _as_float(padding, 0.0))
    avail_w = max(1.0, width - 2 * pad)
    avail_h = max(1.0, height - 2 * pad)
    src_w = max(1.0, _as_float(source_width, 1.0))
    src_h = max(1.0, _as_float(source_height, 1.0))
    factor = min(avail_w / src_w, avail_h / src_h)
    fitted_w = src_w * factor
    fitted_h = src_h * factor
    return (
        x + (width - fitted_w) / 2.0,
        y + (height - fitted_h) / 2.0,
        fitted_w,
        fitted_h,
    )


def _relative_luminance(color: str) -> float:
    text = color.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(char * 2 for char in text)
    elif len(text) == 8:  # #AARRGGBB
        text = text[2:]
    try:
        channels = [int(text[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    except (ValueError, IndexError):
        return 0.0
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def readable_text_color(background: str, tokens: WidgetTokens) -> str:
    """Entre ``text`` e ``background`` do tema, o mais legível sobre a cor."""
    if not is_valid_color(background):
        return tokens.text
    luminance = _relative_luminance(background)

    def contrast(candidate: str) -> float:
        other = _relative_luminance(candidate)
        lighter, darker = max(luminance, other), min(luminance, other)
        return (lighter + 0.05) / (darker + 0.05)

    return tokens.text if contrast(tokens.text) >= contrast(tokens.background) else tokens.background


def parse_color_rgba(value: Any) -> tuple[int, int, int, int] | None:
    """(r, g, b, a) de #RGB/#RRGGBB/#AARRGGBB/rgba(...), ou None."""
    text = str(value or "").strip()
    match = re.fullmatch(
        r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})"
        r"(?:\s*,\s*([0-9]*\.?[0-9]+))?\s*\)",
        text,
        re.IGNORECASE,
    )
    if match:
        r, g, b = (min(255, int(match.group(i))) for i in (1, 2, 3))
        alpha = match.group(4)
        a = 255 if alpha is None else round(255 * min(1.0, float(alpha)))
        return r, g, b, a
    hex_text = text.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]+", hex_text or ""):
        return None
    if len(hex_text) == 3:
        hex_text = "".join(char * 2 for char in hex_text)
        alpha = 255
    elif len(hex_text) == 6:
        alpha = 255
    elif len(hex_text) == 8:  # #AARRGGBB (padrao Qt)
        alpha = int(hex_text[:2], 16)
        hex_text = hex_text[2:]
    else:
        return None
    return (
        int(hex_text[0:2], 16),
        int(hex_text[2:4], 16),
        int(hex_text[4:6], 16),
        alpha,
    )


def color_button_stylesheet(value: Any, border: str = "#888888") -> str:
    """Botao de cor SEMPRE preenchido com a cor atual, em todo editor.

    Padrao do Standings para todos: fundo = cor escolhida, codigo em
    preto ou branco pelo contraste (nunca pela cor do tema, que pode
    apagar a leitura), borda neutra. Cor com transparencia mostra
    metade na cor e metade cinza, para a transparencia ser visivel.
    Cor invalida vira botao tracejado sem preenchimento falso.
    """
    rgba = parse_color_rgba(value)
    base = (
        f"border: 1px solid {border}; border-radius: {int(BADGE_RADIUS)}px;"
        " padding: 6px 12px; font-weight: 700;"
    )
    if rgba is None:
        return (
            "background: transparent; border: 1px dashed "
            f"{border}; border-radius: {int(BADGE_RADIUS)}px;"
            " padding: 6px 12px; font-weight: 700;"
        )
    r, g, b, a = rgba
    # Contraste sobre a cor composta num fundo medio quando ha alpha.
    comp = tuple(round((c * a + 128 * (255 - a)) / 255) for c in (r, g, b))
    luminance = _relative_luminance("#%02X%02X%02X" % comp)
    text_color = "#000000" if luminance > 0.179 else "#FFFFFF"
    if a >= 255:
        background = f"#{r:02X}{g:02X}{b:02X}"
    else:
        background = (
            "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            f"stop:0 rgba({r},{g},{b},{a}), "
            f"stop:0.55 rgba({r},{g},{b},{a}), "
            "stop:0.56 #808080, stop:1 #808080)"
        )
    return f"background: {background}; color: {text_color}; {base}"


def style_color_button(button: Any, value: Any, border: str = "#888888") -> None:
    """Aplica o preenchimento padrao a um botao de cor (duck-typed)."""
    button.setStyleSheet(color_button_stylesheet(value, border))
    if hasattr(button, "setMinimumHeight"):
        button.setMinimumHeight(CONTROL_MIN_HEIGHT)


def contrast_ratio(foreground: Any, background: Any) -> float:
    """Razão de contraste WCAG entre duas cores hex (1.0 = iguais).

    Cor inválida devolve 1.0 (pior caso), para quem decide legibilidade
    tratar o desconhecido como ilegível em vez de presumir contraste.
    """
    if not is_valid_color(foreground) or not is_valid_color(background):
        return 1.0
    lum_a = _relative_luminance(str(foreground))
    lum_b = _relative_luminance(str(background))
    lighter, darker = max(lum_a, lum_b), min(lum_a, lum_b)
    return (lighter + 0.05) / (darker + 0.05)


def category_cell_text_color(
    background: Any, preferred: Any = None
) -> str:
    """Texto da celula do nome da categoria: sempre branco.

    Pedido da Joana: letras brancas sobre a cor da categoria em todas
    as categorias (o LMGT3 verde caia para preto pelo maior contraste
    e destoava do LMP2). ``background``/``preferred`` ficam na
    assinatura por compatibilidade; quem decide a sombra discreta
    para cores claras e :func:`category_cell_needs_shadow`.
    """
    return "#FFFFFF"


def category_cell_needs_shadow(background: Any) -> bool:
    """Branco sobre esta cor precisa de sombra discreta p/ legibilidade?

    Verdadeiro quando o contraste do branco fica abaixo de 4.5:1
    (P2E, GTE, LMGT3 e LMGT4 nas cores padronizadas). O texto continua
    branco; so ganha sombra/contorno leve no desenho.
    """
    if not is_valid_color(background):
        return False
    return contrast_ratio("#FFFFFF", background) < 4.5


def category_cell_fill_bounds(
    cell_left: float,
    cell_width: float,
    gap: float,
    header_top: float,
    header_height: float,
) -> tuple[float, float, float, float]:
    """Retangulo (x, y, largura, altura) do fundo da celula da categoria.

    A cor da categoria ocupa 100% do fundo da celula: altura total do
    cabecalho (sem a faixa inferior sem cor) e largura ate o inicio
    da celula seguinte, absorvendo o espacamento entre blocos (sem
    margem/faixa sem cor ao redor).
    """
    return (
        float(cell_left),
        float(header_top),
        max(1.0, float(cell_width) + max(0.0, float(gap))),
        max(1.0, float(header_height)),
    )


def legible_panel_opacity(
    requested: Any,
    *,
    enabled: bool = True,
    minimum: float = MIN_PANEL_OPACITY,
) -> float:
    """Opacidade efetiva de um painel de fundo.

    Painel desligado explicitamente (``enabled=False``) continua em 0 —
    a escolha do usuário é respeitada. Painel ligado nunca fica abaixo de
    ``minimum``: um fundo quase transparente sobre asfalto claro torna o
    texto ilegível, que foi o bug visto no Weather. Valor inválido cai
    no mínimo seguro (não em 1.0, para não mudar mais que o necessário).
    """
    if not enabled:
        return 0.0
    floor = clamp_fraction(minimum)
    return max(floor, min(1.0, _as_float(requested, floor)))


def rgba_css(color: Any, opacity: Any = 1.0) -> str:
    """Cor hex como ``rgba(r, g, b, a)`` para stylesheet Qt.

    Widgets montados com QLabel/QFrame (Weather, Tyres, Battery) desenham
    o painel via stylesheet, onde não há ``QColor.setAlphaF``: sem alfa no
    CSS o painel ou é sólido ou transparente — e transparente foi o bug
    do Weather sobre asfalto claro. O alfa do hex ``#AARRGGBB`` multiplica
    ``opacity``; cor inválida cai em preto (fundo seguro p/ texto claro).
    Quem chama decide a opacidade — para painel ligado, passe o resultado
    de :func:`legible_panel_opacity`.
    """
    red = green = blue = 0
    alpha = 1.0
    if is_valid_color(color):
        text = str(color).strip().lstrip("#")
        if len(text) == 3:
            text = "".join(char * 2 for char in text)
        if len(text) == 8:  # #AARRGGBB
            alpha = int(text[:2], 16) / 255.0
            text = text[2:]
        red, green, blue = (int(text[i:i + 2], 16) for i in (0, 2, 4))
    effective = clamp_fraction(alpha * clamp_fraction(_as_float(opacity, 1.0)))
    return f"rgba({red}, {green}, {blue}, {effective:.3f})"


def outline_color_for(text_color: Any) -> str:
    """Cor do contorno/sombra que separa o texto de qualquer fundo.

    Texto claro ou saturado (branco, amarelo, verde de ganho, vermelho de
    perda) ganha contorno preto; só texto bem escuro ganha contorno
    branco, senão o contorno engrossaria o glifo sem separar do fundo.
    """
    if not is_valid_color(text_color):
        return "#000000"
    return "#FFFFFF" if _relative_luminance(str(text_color)) < 0.08 else "#000000"


def text_outline_offsets(
    pixel_size: Any,
) -> tuple[tuple[float, float], ...]:
    """Deslocamentos do contorno do texto (8 direções), em px.

    Escala com a fonte, mas com piso de 1px (texto pequeno continua
    separado do fundo) e teto de 2.5px (valor gigante não vira borrão).
    """
    size = max(1.0, _as_float(pixel_size, 14.0))
    step = min(2.5, max(1.0, size * 0.06))
    return tuple(
        (dx * step, dy * step)
        for dx, dy in (
            (-1, 0), (1, 0), (0, -1), (0, 1),
            (-1, -1), (-1, 1), (1, -1), (1, 1),
        )
    )


def editor_stylesheet(tokens: WidgetTokens) -> str:
    """Stylesheet dos editores na mesma linguagem do menu principal.

    Gerada só dos tokens: fundo/painel/borda/destaque do tema resolvido,
    raio do painel, controles com altura mínima confortável e abas com o
    destaque no item selecionado. Escopada em ``#sectorflowEditor`` para
    não vazar para o restante do programa.
    """
    radius = int(round(tokens.border_radius))
    small_radius = max(4, radius - 4)
    root = "QDialog#sectorflowEditor"
    return f"""
    {root} {{ background: {tokens.background}; color: {tokens.text};
        font-family: "{tokens.font_family}"; font-size: 14px; }}
    {root} QWidget {{ background: transparent; color: {tokens.text}; }}
    {root} QLabel {{ color: {tokens.text}; }}
    {root} QLabel#sectionTitle {{ color: {tokens.accent}; font-size: 12px;
        font-weight: 800; letter-spacing: 2px; padding-top: {int(SPACING_SM)}px; }}
    {root} QLabel#mutedNote {{ color: {tokens.muted}; }}
    {root} QLabel#statusOn {{ font-weight: 700; padding: 8px;
        border-radius: 6px; background: #14532d; color: #ffffff; }}
    {root} QLabel#statusOff {{ font-weight: 700; padding: 8px;
        border-radius: 6px; background: #7f1d1d; color: #ffffff; }}
    {root} QGroupBox {{ background: {tokens.panel};
        border: 1px solid {tokens.border}; border-radius: {radius}px;
        margin-top: {int(SPACING_LG)}px; padding: {int(SPACING_MD)}px;
        font-weight: 700; }}
    {root} QGroupBox::title {{ subcontrol-origin: margin;
        left: {int(SPACING_MD)}px; padding: 0 {int(SPACING_XS)}px;
        color: {tokens.accent}; }}
    {root} QPushButton {{ background: {tokens.panel};
        border: 1px solid {tokens.border}; border-radius: {small_radius}px;
        padding: 7px {int(SPACING_MD)}px; min-height: {CONTROL_MIN_HEIGHT - 14}px;
        color: {tokens.text}; }}
    {root} QPushButton:hover {{ border: 2px solid {tokens.accent}; }}
    {root} QPushButton:disabled {{ color: {tokens.muted}; }}
    {root} QComboBox, {root} QSpinBox, {root} QDoubleSpinBox,
    {root} QLineEdit {{ background: {tokens.background};
        border: 1px solid {tokens.border}; border-radius: {small_radius}px;
        padding: 6px {int(SPACING_SM)}px; min-height: {CONTROL_MIN_HEIGHT - 12}px;
        color: {tokens.text}; selection-background-color: {tokens.accent};
        selection-color: {tokens.background}; }}
    {root} QComboBox QAbstractItemView {{ background: {tokens.panel};
        color: {tokens.text}; selection-background-color: {tokens.accent};
        selection-color: {tokens.background}; }}
    {root} QCheckBox {{ spacing: {int(SPACING_SM)}px; min-height: {CONTROL_MIN_HEIGHT}px; }}
    {root} QCheckBox::indicator {{ width: 42px; height: 22px; }}
    {root} QCheckBox::indicator:unchecked {{ image: none;
        background: {tokens.panel}; border: 1px solid {tokens.border};
        border-radius: 11px; }}
    {root} QCheckBox::indicator:checked {{ image: none;
        background: {tokens.success}; border: 1px solid {tokens.success};
        border-radius: 11px; }}
    {root} QTabWidget::pane {{ border: 1px solid {tokens.border};
        border-radius: {radius}px; background: {tokens.background}; }}
    {root} QTabBar::tab {{ background: {tokens.panel}; color: {tokens.muted};
        border: 1px solid {tokens.border}; border-bottom: none;
        border-radius: {small_radius}px {small_radius}px 0 0;
        padding: {int(SPACING_SM)}px {int(SPACING_LG)}px; font-weight: 700; }}
    {root} QTabBar::tab:selected {{ background: {tokens.accent};
        color: {tokens.background}; }}
    {root} QScrollArea {{ border: none; background: transparent; }}
    {root} QScrollBar:vertical {{ background: {tokens.panel}; width: 12px;
        margin: 0; }}
    {root} QScrollBar::handle:vertical {{ background: {tokens.muted};
        border-radius: 6px; min-height: 32px; }}
    {root} QScrollBar::add-line:vertical, {root} QScrollBar::sub-line:vertical {{
        height: 0; }}
    """


# ---------------------------------------------------------------------------
# Desenho Qt (defensivo: só funciona com QtGui disponível)
# ---------------------------------------------------------------------------

def _require_qt() -> None:
    if not QT_AVAILABLE:
        raise RuntimeError("PySide6.QtGui indisponível neste ambiente.")


def qt_color(value: Any, opacity: float = 1.0):
    """QColor a partir de hex, com opacidade multiplicada (0..1)."""
    _require_qt()
    color = QColor(str(value))
    if not color.isValid():
        color = QColor("#000000")
    factor = clamp_fraction(opacity) if opacity != 1.0 else 1.0
    if factor != 1.0:
        color.setAlphaF(color.alphaF() * factor)
    return color


def opaque_enough(color, minimum: float = MIN_PANEL_OPACITY):
    """Cópia da QColor com alfa pelo menos ``minimum`` (painel legível).

    Aceita QColor ou hex. Não altera a cor original nem o matiz — só
    impede que um fundo ligado fique transparente demais sobre o jogo.
    """
    _require_qt()
    result = QColor(color) if not isinstance(color, QColor) else QColor(color)
    if not result.isValid():
        result = QColor("#000000")
    result.setAlphaF(max(clamp_fraction(minimum), result.alphaF()))
    return result


def draw_text_legible(painter, rect, alignment, text: Any,
                      *, outline: bool = True) -> None:
    """``drawText`` com contorno/sombra na cor oposta ao texto.

    Usa a fonte e a caneta atuais do painter: desenha o texto deslocado
    nas 8 direções com :func:`outline_color_for` e depois o texto na cor
    original por cima. É o que mantém o texto legível quando ele cai fora
    do painel ou o usuário desligou o fundo — sobre asfalto claro, texto
    branco sem contorno some; com contorno preto, continua lendo. O alfa
    da caneta é preservado (fade continua fade). Texto vazio não desenha.
    ``outline=False`` para texto sobre fundo opaco garantido (ex.: bloco
    destacado do cabeçalho), onde o contorno só borraria o glifo.
    """
    _require_qt()
    value = str(text or "")
    if not value:
        return
    pen = painter.pen()
    color = pen.color()
    outline_color = QColor(outline_color_for(color.name()))
    outline_color.setAlpha(color.alpha())
    try:
        pixel_size = painter.font().pixelSize()
    except Exception:
        pixel_size = 14
    painter.save()
    try:
        if outline:
            painter.setPen(outline_color)
            for dx, dy in text_outline_offsets(pixel_size):
                painter.drawText(rect.translated(dx, dy), alignment, value)
        painter.setPen(pen)
        painter.drawText(rect, alignment, value)
    finally:
        painter.restore()


def apply_tabular_numbers(font):
    """Liga os algarismos tabulares (``tnum``) se a fonte/Qt suportar."""
    if font is None:
        return font
    try:
        font.setFeature("tnum", 1)
        return font
    except Exception:
        pass
    try:
        from PySide6.QtGui import QFont as _QFont

        font.setFeature(_QFont.Tag("tnum"), 1)
    except Exception:
        pass  # Fonte sem tnum: mantém os algarismos normais.
    return font


def make_font(
    role: str,
    tokens: WidgetTokens | None = None,
    *,
    scale: float = 1.0,
    pixel_size: float | None = None,
    family: str | None = None,
):
    """QFont de um papel da hierarquia tipográfica."""
    _require_qt()
    spec = font_spec(role, scale=scale, pixel_size=pixel_size)
    font = QFont(family or (tokens.font_family if tokens else DEFAULT_FONT_FAMILY))
    font.setPixelSize(max(3, round(spec.pixel_size)))
    try:
        font.setWeight(QFont.Weight(spec.weight))
    except Exception:
        font.setBold(spec.weight >= 700)
    if spec.letter_spacing:
        try:
            font.setLetterSpacing(
                QFont.SpacingType.AbsoluteSpacing, spec.letter_spacing
            )
        except Exception:
            pass
    if spec.uppercase:
        try:
            font.setCapitalization(QFont.Capitalization.AllUppercase)
        except Exception:
            pass
    if spec.tabular:
        apply_tabular_numbers(font)
    return font


def header_font(tokens: WidgetTokens | None = None, **kwargs):
    """Título de cabeçalho: caixa alta, espaçado, negrito."""
    return make_font("header_title", tokens, **kwargs)


def value_font(tokens: WidgetTokens | None = None, **kwargs):
    """Valor grande com algarismos tabulares."""
    return make_font("value", tokens, **kwargs)


def label_font(tokens: WidgetTokens | None = None, **kwargs):
    """Rótulo curto em caixa alta (legenda de coluna/campo)."""
    return make_font("label", tokens, **kwargs)


def secondary_font(tokens: WidgetTokens | None = None, **kwargs):
    """Texto secundário (cor ``muted`` ao desenhar)."""
    return make_font("secondary", tokens, **kwargs)


def numeric_font(tokens: WidgetTokens | None = None, **kwargs):
    """Número de linha/célula com algarismos tabulares."""
    return make_font("numeric", tokens, **kwargs)


def draw_panel(
    painter,
    rect,
    tokens: WidgetTokens,
    *,
    fill: str | None = None,
    opacity: float = 1.0,
    border: bool = True,
    border_opacity: float | None = None,
    radius: float | None = None,
    scale: float = 1.0,
) -> None:
    """Painel arredondado com borda do token (moldura padrão do widget)."""
    _require_qt()
    corner = max(
        0.0,
        min(
            (tokens.border_radius if radius is None else radius) * scale,
            rect.width() / 2.0,
            rect.height() / 2.0,
        ),
    )
    painter.save()
    try:
        painter.setBrush(qt_color(fill or tokens.background, opacity))
        if border:
            pen = QPen(
                qt_color(
                    tokens.border,
                    opacity if border_opacity is None else border_opacity,
                )
            )
            pen.setWidthF(max(1.0, PANEL_BORDER_WIDTH * scale))
            painter.setPen(pen)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, corner, corner)
    finally:
        painter.restore()


def draw_header(
    painter,
    rect,
    title: str,
    tokens: WidgetTokens,
    *,
    subtitle: str | None = None,
    scale: float = 1.0,
    opacity: float = 1.0,
):
    """Cabeçalho padrão: faixa ``panel``, título em caixa alta e linha de
    destaque na base. Retorna o retângulo interno (com padding)."""
    _require_qt()
    painter.save()
    try:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qt_color(tokens.panel, opacity))
        painter.drawRect(rect)
        padding = PANEL_PADDING * scale
        inner = rect.adjusted(padding, 0, -padding, 0)
        painter.setFont(header_font(tokens, scale=scale))
        painter.setPen(qt_color(tokens.text, opacity))
        painter.drawText(
            inner,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            str(title or "").upper(),
        )
        if subtitle:
            painter.setFont(secondary_font(tokens, scale=scale))
            painter.setPen(qt_color(tokens.muted, opacity))
            painter.drawText(
                inner,
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                str(subtitle),
            )
        pen = QPen(qt_color(tokens.accent, opacity))
        pen.setWidthF(max(1.0, HEADER_ACCENT_WIDTH * scale))
        painter.setPen(pen)
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        return inner
    finally:
        painter.restore()


def draw_meter(
    painter,
    rect,
    fraction: Any,
    tokens: WidgetTokens,
    *,
    warning_at: float = 0.70,
    danger_at: float = 0.90,
    invert: bool = False,
    fill_color: str | None = None,
    opacity: float = 1.0,
) -> None:
    """Barra/medidor uniforme: trilho ``panel`` e preenchimento por faixa.

    Use ``fill_color`` para preservar uma cor semântica já existente do
    widget em vez da faixa success->warning->danger.
    """
    _require_qt()
    value = clamp_fraction(fraction)
    corner = min(rect.height() / 2.0, BADGE_RADIUS)
    painter.save()
    try:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qt_color(tokens.panel, opacity))
        painter.drawRoundedRect(rect, corner, corner)
        if value > 0:
            filled = QRectF(
                rect.left(), rect.top(), rect.width() * value, rect.height()
            )
            color = fill_color or meter_color(
                value,
                tokens,
                warning_at=warning_at,
                danger_at=danger_at,
                invert=invert,
            )
            painter.setBrush(qt_color(color, opacity))
            painter.setClipRect(rect)
            painter.drawRoundedRect(filled, corner, corner)
    finally:
        painter.restore()


def draw_class_stripe(
    painter,
    rect,
    color: str,
    *,
    width: float = CLASS_STRIPE_WIDTH,
    side: str = "left",
    scale: float = 1.0,
) -> None:
    """Faixa lateral padronizada (classe à esquerda, piloto à direita)."""
    _require_qt()
    stripe_width = max(2.0, width * scale)
    if side == "right":
        stripe = QRectF(
            rect.right() - stripe_width, rect.top(), stripe_width, rect.height()
        )
    else:
        stripe = QRectF(rect.left(), rect.top(), stripe_width, rect.height())
    painter.save()
    try:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qt_color(color))
        painter.drawRect(stripe)
    finally:
        painter.restore()


def draw_class_badge(
    painter,
    rect,
    class_name: Any,
    tokens: WidgetTokens,
    *,
    config: Mapping[str, Any] | None = None,
    label: str | None = None,
    scale: float = 1.0,
) -> None:
    """Badge de classe arredondado; cor configurada/semântica preservada,
    classe sem token usa o neutro. Texto no contraste mais legível."""
    _require_qt()
    background = class_color(class_name, tokens, config)
    corner = min(BADGE_RADIUS * scale, rect.height() / 2.0)
    painter.save()
    try:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qt_color(background))
        painter.drawRoundedRect(rect, corner, corner)
        text = str(label if label is not None else class_name or "").strip()
        if text:
            painter.setFont(label_font(tokens, scale=scale))
            painter.setPen(qt_color(readable_text_color(background, tokens)))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text.upper())
    finally:
        painter.restore()


def pixmap_contain_rect(rect, source_width: float, source_height: float,
                        *, padding: float = 0.0):
    """Versão QRectF de :func:`fit_pixmap_rect` (logo sem distorção)."""
    _require_qt()
    x, y, width, height = fit_pixmap_rect(
        (rect.left(), rect.top(), rect.width(), rect.height()),
        source_width,
        source_height,
        padding=padding,
    )
    return QRectF(x, y, width, height)


# ---------------------------------------------------------------------------
# Editores (QtWidgets importado tardiamente)
# ---------------------------------------------------------------------------

def section_label(text: str):
    """Rótulo de seção do editor (estilo ``sectionTitle`` da stylesheet)."""
    from PySide6.QtWidgets import QLabel

    label = QLabel(str(text))
    label.setObjectName("sectionTitle")
    return label


def apply_editor_style(dialog, config: Mapping[str, Any] | None = None,
                       tokens: WidgetTokens | None = None) -> WidgetTokens:
    """Aplica a linguagem do menu ao editor e devolve os tokens usados.

    Também garante rolagem utilizável em janela pequena: tamanho mínimo
    modesto (o conteúdo rola nas abas) sem forçar a janela a crescer.
    """
    resolved = tokens or resolve_tokens(config)
    dialog.setObjectName("sectorflowEditor")
    dialog.setStyleSheet(editor_stylesheet(resolved))
    dialog.setMinimumSize(EDITOR_MIN_WIDTH, EDITOR_MIN_HEIGHT)
    polish_editor_controls(dialog)
    return resolved


def polish_editor_controls(root) -> None:
    """Espaçamento/altura uniformes nos controles já construídos.

    Não muda chaves nem semântica: só margens dos formulários, altura
    mínima dos controles e rolagem horizontal quando necessária.
    """
    try:
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import (
            QAbstractSpinBox,
            QCheckBox,
            QComboBox,
            QFormLayout,
            QLineEdit,
            QPushButton,
            QScrollArea,
        )
    except Exception:
        return
    for form in root.findChildren(QFormLayout):
        form.setContentsMargins(
            int(SPACING_MD), int(SPACING_MD), int(SPACING_MD), int(SPACING_MD)
        )
        form.setHorizontalSpacing(int(SPACING_MD))
        form.setVerticalSpacing(int(SPACING_SM))
        try:
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            form.setFieldGrowthPolicy(
                QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
            )
        except Exception:
            pass
    # Rede de seguranca: qualquer botao cujo texto e um codigo de cor
    # ganha o preenchimento padrao, mesmo num editor futuro que
    # esqueca de chamar style_color_button. O tema do editor nao
    # apaga o preenchimento porque ele e inline no botao.
    for button in root.findChildren(QPushButton):
        if parse_color_rgba(button.text().strip()) is not None:
            style_color_button(button, button.text().strip())
    for widget_type in (QComboBox, QAbstractSpinBox, QLineEdit, QPushButton,
                        QCheckBox):
        for control in root.findChildren(widget_type):
            if control.minimumHeight() < CONTROL_MIN_HEIGHT:
                control.setMinimumHeight(CONTROL_MIN_HEIGHT)
    for scroll in root.findChildren(QScrollArea):
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            _Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        scroll.setVerticalScrollBarPolicy(_Qt.ScrollBarPolicy.ScrollBarAsNeeded)


__all__ = [
    "BADGE_RADIUS",
    "CLASS_STRIPE_WIDTH",
    "CONTROL_MIN_HEIGHT",
    "EDITOR_MIN_HEIGHT",
    "EDITOR_MIN_WIDTH",
    "FontSpec",
    "HEADER_ACCENT_WIDTH",
    "METER_MIN_HEIGHT",
    "MIN_PANEL_OPACITY",
    "PANEL_BORDER_WIDTH",
    "PANEL_PADDING",
    "PANEL_RADIUS",
    "QT_AVAILABLE",
    "SPACING_LG",
    "SPACING_MD",
    "SPACING_SCALE",
    "SPACING_SM",
    "SPACING_XL",
    "SPACING_XS",
    "TYPE_SCALE",
    "WidgetTokens",
    "alert_band",
    "apply_editor_style",
    "category_cell_fill_bounds",
    "category_cell_needs_shadow",
    "category_cell_text_color",
    "apply_tabular_numbers",
    "clamp_fraction",
    "contrast_ratio",
    "class_color",
    "class_token",
    "draw_class_badge",
    "draw_class_stripe",
    "draw_header",
    "draw_meter",
    "draw_panel",
    "draw_text_legible",
    "editor_stylesheet",
    "fit_pixmap_rect",
    "font_spec",
    "header_font",
    "legible_panel_opacity",
    "is_valid_color",
    "label_font",
    "make_font",
    "meter_color",
    "numeric_font",
    "opaque_enough",
    "outline_color_for",
    "pixmap_contain_rect",
    "polish_editor_controls",
    "qt_color",
    "readable_text_color",
    "resolve_tokens",
    "rgba_css",
    "secondary_font",
    "section_label",
    "tabular_text_width",
    "text_outline_offsets",
    "value_font",
]

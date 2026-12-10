"""Categorias/classes de carros: chave, sigla, nome e cor padrao.

Fonte unica usada por standings, relative, mapa e delta, para a mesma
classe nao aparecer com nomes diferentes em cada widget.

Criterios (com a fonte de dados atual, sem fonte nova):
- Chevrolet Camaro ZL1 da NASCAR (Garage 56): o catalogo de veiculos e
  a sessao o identificam como "Innovative" / Hendrick Motorsport #24.
  Categoria exibida: **Innovative**, sigla **IC**.
- LMP2 do ELMS: a classe chega como ``LMP2_ELMS`` (sessao e catalogo
  ``ELMS 2025/2026, LMP2_ELMS, Oreca 07``). Sigla **P2E**, categoria
  separada do LMP2 do WEC, que mantem **LMP2**. Sem o marcador ELMS no
  nome da classe/veiculo, o fallback e LMP2 (comportamento anterior).
"""

from __future__ import annotations

import re
from typing import Any

# (chave/sigla, nome exibido, palavras-chave, cor padrao)
# A ordem importa: regras especificas (IC, P2E) antes das genericas.
CLASS_DEFINITIONS: tuple[tuple[str, str, tuple[str, ...], str], ...] = (
    (
        "IC",
        "Innovative",
        (
            "innovative",
            "garage 56",
            "garage56",
            "camaro",
            "hendrick motorsport 2023 #24",
        ),
        "#5A5B5D",
    ),
    (
        "P2E",
        "P2E",
        ("lmp2_elms", "lmp2 elms", "elms lmp2", "p2e"),
        "#1B9AAA",
    ),
    ("HYPERCAR", "HYPERCAR", ("hyper", "lmh", "lmdh"), "#D81736"),
    ("LMP2", "LMP2", ("lmp2",), "#1265A8"),
    ("LMP3", "LMP3", ("lmp3",), "#8548F6"),
    ("GTE", "GTE", ("gte",), "#F58220"),
    ("LMGT3", "LMGT3", ("lmgt3", "gt3"), "#058B12"),
    ("LMGT4", "LMGT4", ("lmgt4", "gt4"), "#D98200"),
)

# Chaves antigas de cor personalizada que continuam valendo.
_LEGACY_COLOR_KEYS = {"IC": ("INV",), "P2E": ("LMP2",)}


def canonical_class(
    value: str,
    config: dict[str, Any] | None = None,
) -> tuple[str, str, str]:
    """(sigla, nome exibido, cor) para qualquer grafia conhecida."""
    lower = str(value or "UNKNOWN").casefold()
    if lower.strip() == "inv":
        lower = "innovative"
    custom = {}
    if isinstance(config, dict):
        raw = config.get("class_colors", {})
        if isinstance(raw, dict):
            custom = raw
    for key, display_name, keywords, default_color in CLASS_DEFINITIONS:
        if any(keyword in lower for keyword in keywords) or lower == key.casefold():
            color = custom.get(key)
            if not color:
                for legacy in _LEGACY_COLOR_KEYS.get(key, ()):
                    if custom.get(legacy):
                        color = custom[legacy]
                        break
            return key, display_name, str(color or default_color)
    cleaned = (
        re.sub(r"[^A-Za-z0-9]", "", str(value or "UNKNOWN")).upper()[:12]
        or "UNKNOWN"
    )
    return cleaned, cleaned, str(custom.get(cleaned, "#1D5C91"))


def class_key_for(value: str) -> str:
    """Sigla canonica da classe (IC, P2E, LMP2, ...)."""
    return canonical_class(value, {})[0]


def class_display_name(value: str) -> str:
    """Nome exibido da classe (Innovative, P2E, LMP2, ...)."""
    return canonical_class(value, {})[1]

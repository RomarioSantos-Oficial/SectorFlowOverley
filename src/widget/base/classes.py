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
from functools import lru_cache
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
            "zl1",
            "nascar",
            "hendrick motorsport",
            "hendrickmotorsport",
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


@lru_cache(maxsize=512)
def _canonical_base(value: str) -> tuple[str, str, str]:
    """Classificacao sem cor personalizada, cacheada por texto.

    O mesmo texto de classe/equipe/carro se repete para todos os
    carros a cada quadro em standings/mapa/relative/delta; a cor
    personalizada (config) e aplicada depois, fora do cache.
    """
    lower = str(value or "UNKNOWN").casefold()
    # Sigla como token no texto concatenado (classe + equipe + carro):
    # "IC Hendrick Motorsport" e "INV Chevrolet" sao Innovative, nao
    # categoria desconhecida. Sem isso, Camaros com campos diferentes
    # preenchidos caiam em cores diferentes no mapa.
    tokens = set(re.findall(r"[a-z0-9_]+", lower))
    if "inv" in tokens:
        tokens.add("ic")
    for key, display_name, keywords, default_color in CLASS_DEFINITIONS:
        if any(keyword in lower for keyword in keywords) or key.casefold() in tokens:
            return key, display_name, default_color
    cleaned = (
        re.sub(r"[^A-Za-z0-9]", "", str(value or "UNKNOWN")).upper()[:12]
        or "UNKNOWN"
    )
    return cleaned, cleaned, "#1D5C91"


def canonical_class(
    value: str,
    config: dict[str, Any] | None = None,
) -> tuple[str, str, str]:
    """(sigla, nome exibido, cor) para qualquer grafia conhecida."""
    key, display_name, default_color = _canonical_base(str(value or "UNKNOWN"))
    custom = {}
    if isinstance(config, dict):
        raw = config.get("class_colors", {})
        if isinstance(raw, dict):
            custom = raw
    if custom:
        color = custom.get(key)
        if not color:
            for legacy in _LEGACY_COLOR_KEYS.get(key, ()):
                if custom.get(legacy):
                    color = custom[legacy]
                    break
        if color:
            return key, display_name, str(color)
    return key, display_name, default_color


def class_key_for(value: str) -> str:
    """Sigla canonica da classe (IC, P2E, LMP2, ...)."""
    return canonical_class(value, {})[0]


def class_display_name(value: str) -> str:
    """Nome exibido da classe (Innovative, P2E, LMP2, ...)."""
    return canonical_class(value, {})[1]


def driver_class_text(driver: Any, *extra: str) -> str:
    """Texto unico de classificacao de um carro (mapa = standings).

    Classe + equipe + veiculo + arquivo, mais extras opcionais (modelo
    e descricao do catalogo, que o standings consulta). E assim que o
    Camaro (Innovative/IC) e o LMP2 do ELMS (P2E) se distinguem mesmo
    quando o nome da classe vem generico da sessao; mapa e standings
    montam o texto do mesmo jeito para o mesmo carro dar a mesma
    categoria (e a mesma cor) nos dois.
    """
    parts = [
        str(getattr(driver, "vehicle_class", "") or "UNKNOWN"),
        str(getattr(driver, "team_name", "") or ""),
        str(getattr(driver, "vehicle_name", "") or ""),
        str(getattr(driver, "vehicle_filename", "") or ""),
        *(str(item or "") for item in extra),
    ]
    return " ".join(part for part in parts if part).strip()

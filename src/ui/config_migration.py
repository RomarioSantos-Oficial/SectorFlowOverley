"""Migração defensiva da config salva do usuário para os defaults atuais.

Módulo puro (sem Qt). A config instalada vive fora do pacote
(``%LOCALAPPDATA%\\SectorFlow\\widgets.json`` no Windows) e sobrevive a
atualizações do programa. Antes desta migração, o carregamento só
acrescentava widgets inteiros que faltassem (``setdefault``): os
``defaults`` salvos de uma versão antiga nunca eram atualizados, opções
novas de widgets existentes nunca chegavam à config da usuária e a troca
de tema comparava as cores dela com padrões velhos — a sensação era de
que nenhuma mudança nova funcionava.

``migrate_saved_config`` corrige isso a cada abertura, de forma
idempotente:

- ``defaults`` é território da fábrica (nenhuma tela edita defaults; eles
  só servem para "restaurar padrão"), então cada entrada conhecida é
  sincronizada com o catálogo empacotado atual. Entradas desconhecidas
  são mantidas.
- Chaves novas do catálogo são mescladas (só as que faltam, recursivamente
  em dicionários) em ``widgets`` e nos widgets de cada perfil, para opções
  novas aparecerem sem apagar geometria, opções nem personalizações —
  inclusive as cromáticas: migrar não recolore nada, quem recolore é a
  escolha explícita de tema.
- Na primeira abertura com esta versão (marcador
  ``defaults_migration_version`` ausente/menor), a ``theme_baseline``
  antiga é descartada: ela foi derivada dos defaults velhos e não deve
  bloquear nem orientar aplicações futuras. O marcador é gravado para a
  etapa versionada rodar uma única vez; a sincronização de defaults e a
  mescla de chaves que faltam são seguras de repetir e retornam
  ``False`` quando já está tudo atual (idempotência).

Defensivo por construção: estruturas com tipo errado são substituídas por
dicionários vazios e depois repovoadas a partir da fábrica, em vez de
quebrar a abertura. ``data``/``factory`` que não sejam dicionários não
são tocados (retorna ``False``).
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

# Subir quando uma etapa nova de migração versionada for adicionada.
CURRENT_DEFAULTS_MIGRATION_VERSION = 2
MIGRATION_MARKER = "defaults_migration_version"


def _ensure_dict(container: dict[str, Any], key: str) -> tuple[dict[str, Any], bool]:
    """Garante ``container[key]`` como dict; retorna (dict, alterou)."""
    value = container.get(key)
    if isinstance(value, dict):
        return value, False
    container[key] = {}
    return container[key], True


def _merge_missing(target: dict[str, Any], source: dict[str, Any]) -> bool:
    """Acrescenta em ``target`` só as chaves de ``source`` que faltam.

    Dicionários aninhados são mesclados recursivamente (ex.: uma cor nova
    em ``colors`` entra sem tocar nas cores já salvas, e um subcampo novo
    de ``position``/``size`` entra sem mover o widget). Valores existentes
    nunca são sobrescritos, sejam eles personalização ou geometria.
    """
    changed = False
    for key, value in source.items():
        if key not in target:
            target[key] = deepcopy(value)
            changed = True
        elif isinstance(target[key], dict) and isinstance(value, dict):
            changed = _merge_missing(target[key], value) or changed
    return changed


def _sync_widget_section(
    section: dict[str, Any], factory_widgets: dict[str, Any]
) -> bool:
    """Mescla chaves/widgets que faltam numa seção de widgets do usuário."""
    changed = False
    for widget_id, factory_config in factory_widgets.items():
        if not isinstance(factory_config, dict):
            continue
        current = section.get(widget_id)
        if not isinstance(current, dict):
            # Ausente ou corrompido: nasce do padrão de fábrica atual.
            section[widget_id] = deepcopy(factory_config)
            changed = True
        else:
            changed = _merge_missing(current, factory_config) or changed
    return changed


def migrate_saved_config(data: Any, factory: Any) -> bool:
    """Atualiza a config salva ``data`` a partir do catálogo ``factory``.

    Altera ``data`` no lugar e retorna ``True`` se algo mudou (o chamador
    persiste nesse caso). Preserva perfil ativo, nomes/modos de perfil,
    geometria, opções e personalizações; ver docstring do módulo.
    """
    if not isinstance(data, dict) or not isinstance(factory, dict):
        return False
    factory_widgets = factory.get("widgets")
    factory_defaults = factory.get("defaults")
    if not isinstance(factory_widgets, dict) and not isinstance(
        factory_defaults, dict
    ):
        return False
    if not isinstance(factory_widgets, dict):
        factory_widgets = {}
    if not isinstance(factory_defaults, dict):
        factory_defaults = factory_widgets

    changed = False

    # Defaults salvos antigos -> defaults atuais da fábrica.
    defaults, section_changed = _ensure_dict(data, "defaults")
    changed = section_changed or changed
    for widget_id, factory_config in factory_defaults.items():
        if not isinstance(factory_config, dict):
            continue
        if defaults.get(widget_id) != factory_config:
            defaults[widget_id] = deepcopy(factory_config)
            changed = True

    # Opções/widgets novos chegam aos widgets atuais sem apagar nada.
    widgets, section_changed = _ensure_dict(data, "widgets")
    changed = section_changed or changed
    changed = _sync_widget_section(widgets, factory_widgets) or changed

    # O mesmo para cada perfil salvo (perfil ativo, nomes e modos intactos).
    profiles = data.get("profiles")
    if profiles is not None and not isinstance(profiles, dict):
        data["profiles"] = {}
        profiles = data["profiles"]
        changed = True
    if isinstance(profiles, dict):
        for profile in profiles.values():
            if not isinstance(profile, dict):
                continue
            profile_widgets, section_changed = _ensure_dict(profile, "widgets")
            changed = section_changed or changed
            changed = (
                _sync_widget_section(profile_widgets, factory_widgets) or changed
            )

    # Etapa versionada, uma única vez: descarta a linha de base de tema
    # derivada dos defaults antigos e grava o marcador.
    marker = data.get(MIGRATION_MARKER)
    if not isinstance(marker, int) or isinstance(marker, bool):
        marker = 0
    if marker < CURRENT_DEFAULTS_MIGRATION_VERSION:
        if marker < 1 and "theme_baseline" in data:
            del data["theme_baseline"]
            changed = True
        if marker < 2:
            # Volta mais rapida: o padrao de fabrica antigo limitava o
            # anuncio a categoria do jogador e as demais categorias
            # nunca apareciam. Uma unica vez, o escopo salvo vira
            # todas as categorias; depois disso a escolha no editor
            # (inclusive voltar a so a do jogador) e respeitada.
            sections = [widgets]
            if isinstance(profiles, dict):
                sections.extend(
                    profile["widgets"]
                    for profile in profiles.values()
                    if isinstance(profile, dict)
                    and isinstance(profile.get("widgets"), dict)
                )
            for section in sections:
                delta = section.get("delta")
                if (
                    isinstance(delta, dict)
                    and delta.get("fastest_lap_scope") == "player_class"
                ):
                    delta["fastest_lap_scope"] = "all_classes"
                    changed = True
        data[MIGRATION_MARKER] = CURRENT_DEFAULTS_MIGRATION_VERSION
        changed = True

    return changed

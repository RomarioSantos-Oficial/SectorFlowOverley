"""Leitura/escrita defensiva e atômica da configuração (lógica pura, sem Qt).

Centraliza três regras que antes viviam duplicadas (e divergentes) no
processo principal, nos widgets isolados e no processo do driver:

- ``save_config`` grava num arquivo temporário no mesmo diretório e faz
  ``os.replace``: um processo isolado que relê o arquivo a cada 250 ms
  nunca enxerga um JSON truncado no meio da escrita, e uma queda no meio
  do salvamento não corrompe a config anterior.
- A leitura tolera raiz/``widgets`` que não sejam ``dict`` (config
  editada à mão ou corrompida) devolvendo ``None`` em vez de quebrar
  com ``AttributeError`` dentro dos processos filhos.
- "Restaurar padrão" restaura os *ajustes* do widget, mas preserva o
  estado atual dele: ``enabled`` e geometria/monitor não mudam (o
  restore não desliga nem move o widget, então a linha do menu e a
  posição arrastada continuam sincronizadas).
"""
from __future__ import annotations

import json
import math
import os
import queue
import tempfile
import time
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping

# Chaves de geometria preservadas pelo restore e pelo editor aberto
# (arraste feito com o editor aberto não pode ser desfeito).
GEOMETRY_KEYS = (
    "position",
    "size",
    "scale",
    "monitor",
    "column_width_reference_total",
)

# Chaves que, ao mudar, exigem reaplicar a geometria normalizada num
# processo isolado mesmo sem position/size/scale/monitor mudarem:
# ``lock_aspect_ratio`` (mapa quadrado ou não) e ``auto_fit_content``
# (altura do Delta acompanha o conteúdo) só são lidos dentro de
# ``apply_normalized_geometry``.
GEOMETRY_AFFECTING_KEYS = GEOMETRY_KEYS + (
    "lock_aspect_ratio",
    "auto_fit_content",
)


def atomic_write_json(path: str | Path, data: Any) -> None:
    """Grava ``data`` como JSON em ``path`` de forma atômica.

    Escreve num temporário no mesmo diretório (mesmo sistema de
    arquivos, requisito do ``os.replace`` atômico também no Windows),
    faz flush+fsync e substitui o destino de uma vez. Em caso de erro,
    o arquivo anterior permanece intacto e o temporário é removido.
    """
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    handle, temporary_name = tempfile.mkstemp(
        dir=str(destination.parent),
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            # mkstemp cria 0600; preserva o modo do arquivo substituído.
            os.chmod(temporary, destination.stat().st_mode)
        except OSError:
            pass
        # No Windows, substituir um arquivo que um processo isolado
        # acabou de abrir para leitura pode falhar com violação de
        # compartilhamento transitória; algumas tentativas curtas
        # resolvem sem perder a atomicidade.
        for attempt in range(10):
            try:
                os.replace(temporary, destination)
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.02)
    except BaseException:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise
    # Durabilidade do rename em si (best-effort; o Windows não permite
    # abrir diretório assim, e lá o replace já é suficiente aqui).
    try:
        directory_fd = os.open(str(destination.parent), os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except OSError:
        pass


def read_json_object(path: str | Path) -> dict[str, Any] | None:
    """Lê um JSON cuja raiz precisa ser um objeto; ``None`` se inválido."""
    try:
        parsed = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def widget_config_from_root(
    root: Any, widget_id: str
) -> dict[str, Any] | None:
    """Config de um widget a partir da raiz, tolerando tipos errados."""
    if not isinstance(root, Mapping):
        return None
    widgets = root.get("widgets")
    if not isinstance(widgets, Mapping):
        return None
    config = widgets.get(widget_id)
    return deepcopy(config) if isinstance(config, dict) else None


def restored_widget_config(
    default: Any, current: Any
) -> dict[str, Any] | None:
    """Config padrão com ``enabled``/geometria atuais preservados.

    Retorna ``None`` se o padrão não for um ``dict`` (nada a restaurar).
    Sem config atual válida, devolve o padrão como está.
    """
    if not isinstance(default, dict):
        return None
    restored = deepcopy(default)
    if isinstance(current, Mapping):
        if "enabled" in current:
            restored["enabled"] = deepcopy(current["enabled"])
        for key in GEOMETRY_KEYS:
            if key in current:
                restored[key] = deepcopy(current[key])
    return restored


def geometry_affecting_changed(old: Any, new: Any) -> bool:
    """True se alguma chave que afeta a geometria aplicada mudou."""
    old_map = old if isinstance(old, Mapping) else {}
    new_map = new if isinstance(new, Mapping) else {}
    return any(
        new_map.get(key) != old_map.get(key)
        for key in GEOMETRY_AFFECTING_KEYS
    )


def drain_geometry_queue(geometry_queue: Any) -> list[tuple[Any, ...]]:
    """Recolhe geometrias publicadas por widgets em processo isolado.

    O formato atual tem 7 itens ``(widget_id, x, y, largura, altura,
    profile_id, monitor)``; formatos antigos de 5/6 itens (sem perfil
    e/ou sem monitor) continuam aceitos. Filtrar só 5/6 descartava em
    silêncio toda geometria dos widgets isolados (delta, mapa, lap
    timer, pneus, radar, flags e driver panel): arrastar parecia
    funcionar na sessão, mas nada era gravado e ao reiniciar o
    programa/computador eles voltavam à posição padrão salva.
    """
    changes: list[tuple[Any, ...]] = []
    while True:
        try:
            raw = geometry_queue.get_nowait()
        except queue.Empty:
            break
        if not isinstance(raw, tuple) or len(raw) not in {5, 6, 7}:
            continue
        widget_id, x, y, width, height = raw[:5]
        profile_id = raw[5] if len(raw) >= 6 else ""
        monitor = raw[6] if len(raw) >= 7 else None
        # Item invalido nao pode abortar o lote nem derrubar o tick:
        # os demais widgets da fila continuam sendo gravados.
        if not isinstance(widget_id, str) or not widget_id:
            continue
        try:
            values = tuple(float(value) for value in (x, y, width, height))
        except (TypeError, ValueError):
            continue
        if not all(math.isfinite(value) for value in values):
            continue
        if profile_id is not None and not isinstance(profile_id, str):
            continue
        if monitor is not None:
            try:
                monitor = int(monitor)
            except (TypeError, ValueError):
                monitor = None
        changes.append((widget_id, *values, profile_id or "", monitor))
    return changes
